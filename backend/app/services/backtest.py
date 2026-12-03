from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event, Lock, Thread
import logging
from uuid import uuid4

from app.adapters.mt5 import MT5Adapter
from app.analysis.backtesting import run_backtest, risk_report, valid_point
from app.analysis.technical import completed_candles
from app.analysis.training import StrategyCalibration, calibrate_strategies
from app.schemas.market import BacktestResponse, DataStatus, WalkForwardResponse
from app.storage.database import read_completed_candles, record_backtest_run


BACKTEST_ARCHIVE_LIMIT = 6_000
WALK_FORWARD_ARCHIVE_LIMIT = 50_000


class BacktestCoordinator:
    """Runs bounded, read-only historical research using MT5 broker candles."""

    def __init__(self, adapter: MT5Adapter, database_path: Path) -> None:
        self.adapter = adapter
        self.database_path = database_path
        self._validation_lock = Lock()
        self._validation_cache_key: tuple[str, str, float, int, datetime, datetime] | None = None
        self._validation_cache_result: tuple[list[StrategyCalibration], tuple[str, ...]] | None = None
        self._archive_job_lock = Lock()
        self._archive_job_done = Event()
        self._archive_job: WalkForwardResponse | None = None

    def start_archive_validation(self, symbol: str | None) -> WalkForwardResponse:
        """One bounded, process-local read-only job; HTTP requests never wait on the full scan."""
        broker = self._active_broker(symbol)
        with self._archive_job_lock:
            if self._archive_job and self._archive_job.job_state == "RUNNING":
                if (self._archive_job.symbol, self._archive_job.broker_server) != (symbol, broker):
                    return self._source_changed(symbol, broker).model_copy(update={"job_state": "FAILED"})
                return self._archive_job.model_copy(deep=True)
            pending = WalkForwardResponse(
                observed_at_utc=datetime.now(UTC), data_status=DataStatus.NOT_CONFIGURED,
                symbol=symbol, broker_server=broker, completed_candles=0,
                job_id=uuid4().hex, job_state="RUNNING",
                job_started_at_utc=datetime.now(UTC),
                reason_codes=["ARCHIVE_VALIDATION_RUNNING", "NO_MODEL_PROMOTION", "NO_ORDER_EXECUTION"],
            )
            self._archive_job = pending
            self._archive_job_done.clear()
            # Daemon lifetime is the local service lifetime; no shutdown join can stall closing the app.
            Thread(target=self._run_archive_job, args=(pending,), name="archive-validation", daemon=True).start()
            return pending.model_copy(deep=True)

    def _run_archive_job(self, pending: WalkForwardResponse) -> None:
        try:
            result = self.validate_archive(pending.symbol)
            if (result.symbol, result.broker_server) != (pending.symbol, pending.broker_server):
                result = self._source_changed(pending.symbol, pending.broker_server)
            state = "FAILED" if "BROKER_SOURCE_CHANGED_RETRY_VALIDATION" in result.reason_codes else "COMPLETE"
            result = result.model_copy(update={"job_id": pending.job_id, "job_state": state})
        except Exception:
            logging.getLogger(__name__).exception("Archive validation failed")
            result = pending.model_copy(update={"job_state": "FAILED", "reason_codes": ["ARCHIVE_VALIDATION_FAILED", "NO_ORDER_EXECUTION"]})
        with self._archive_job_lock:
            self._archive_job = result.model_copy(update={"job_started_at_utc": pending.job_started_at_utc, "job_finished_at_utc": datetime.now(UTC)})
            self._archive_job_done.set()

    def archive_validation_status(self, symbol: str | None, job_id: str) -> WalkForwardResponse:
        broker = self._active_broker(symbol)
        with self._archive_job_lock:
            job = self._archive_job
            if job and (job.symbol, job.broker_server) != (symbol, broker):
                return self._source_changed(symbol, broker).model_copy(update={"job_state": "FAILED"})
            if not job or job.job_id != job_id:
                return WalkForwardResponse(observed_at_utc=datetime.now(UTC), data_status=DataStatus.NOT_CONFIGURED,
                    symbol=symbol, broker_server=broker, completed_candles=0, job_state="FAILED",
                    reason_codes=["ARCHIVE_JOB_NOT_FOUND_RETRY_VALIDATION", "NO_ORDER_EXECUTION"])
            return job.model_copy(deep=True)

    def _active_broker(self, symbol: str | None) -> str | None:
        if symbol:
            try:
                connection = self.adapter.connection(symbol)
                if connection.data_status.value == "LIVE":
                    return connection.broker_server
            except Exception:
                pass
        return None

    @staticmethod
    def _source_changed(symbol: str | None, broker_server: str | None) -> WalkForwardResponse:
        return WalkForwardResponse(
            observed_at_utc=datetime.now(UTC), data_status=DataStatus.DISCONNECTED,
            symbol=symbol, broker_server=broker_server, completed_candles=0,
            reason_codes=["BROKER_SOURCE_CHANGED_RETRY_VALIDATION", "NO_MODEL_PROMOTION", "NO_ORDER_EXECUTION"],
        )

    def validate_archive(self, symbol: str | None) -> WalkForwardResponse:
        """Read the active broker's completed archive for review-only chronological validation."""
        now = datetime.now(UTC)
        broker_server = self._active_broker(symbol)
        quote = self.adapter.quote(symbol)
        if self._active_broker(symbol) != broker_server:
            return self._source_changed(symbol, broker_server)
        candles = read_completed_candles(
            self.database_path, symbol=symbol, timeframe="M5", broker_server=broker_server,
            limit=WALK_FORWARD_ARCHIVE_LIMIT,
        ) if symbol and broker_server else []
        from app.storage.intelligence import training_cutoff
        cutoff = training_cutoff(self.database_path, broker=broker_server, symbol=symbol) if broker_server and symbol else None
        if cutoff:
            candles = [bar for bar in candles if bar.open_time_utc + timedelta(minutes=5) <= cutoff]
        point = quote.point if valid_point(quote.point) else None
        cache_hit = False
        if candles and point is not None and broker_server and symbol:
            # Stored completed candles are immutable for a broker/timeframe/open time.
            # Count and endpoints also change when the bounded 50k window advances.
            cache_key = (symbol, broker_server, point, len(candles), candles[0].open_time_utc, candles[-1].open_time_utc)
            with self._validation_lock:
                if cache_key == self._validation_cache_key and self._validation_cache_result is not None:
                    calibrations, calibration_reasons = self._validation_cache_result
                    cache_hit = True
                else:
                    calibrations, calibration_reasons = calibrate_strategies(candles, point)
                    self._validation_cache_key = cache_key
                    self._validation_cache_result = (calibrations, calibration_reasons)
        else:
            calibrations, calibration_reasons = calibrate_strategies(candles, point)
        if self._active_broker(symbol) != broker_server:
            return self._source_changed(symbol, broker_server)
        reasons = ["CHRONOLOGICAL_60_20_20_SPLIT", "NO_MODEL_PROMOTION", "NO_ORDER_EXECUTION"]
        if cutoff:
            reasons.append("FORWARD_RESERVATION_EXCLUDED_FROM_TRAINING")
        if not broker_server:
            reasons.append("BROKER_IDENTITY_UNAVAILABLE")
        elif not candles:
            reasons.append("NO_ACTIVE_BROKER_ARCHIVE")
        else:
            reasons.extend(["LOCAL_ARCHIVE_ACTIVE_BROKER_ONLY", f"WALK_FORWARD_ARCHIVE_LIMIT_{WALK_FORWARD_ARCHIVE_LIMIT}"])
        reasons.extend(calibration_reasons)
        return WalkForwardResponse(
            observed_at_utc=now,
            source_timestamp_utc=candles[-1].open_time_utc + timedelta(minutes=5) if candles else quote.source_timestamp_utc,
            data_status=quote.data_status,
            reason_codes=list(dict.fromkeys(reasons)),
            symbol=symbol, broker_server=broker_server,
            dataset_start_utc=candles[0].open_time_utc if candles else None,
            dataset_end_utc=candles[-1].open_time_utc + timedelta(minutes=5) if candles else None,
            completed_candles=len(candles),
            cache_hit=cache_hit,
            results=[asdict(item) for item in calibrations],
        )

    def run(self, symbol: str | None) -> BacktestResponse:
        now = datetime.now(UTC)
        starting_broker = self._active_broker(symbol)
        quote = self.adapter.quote(symbol)
        if self._active_broker(symbol) != starting_broker:
            return self._discard_backtest(symbol)
        completed = []
        candle_reasons: list[str] = []
        status = quote.data_status
        broker_server: str | None = None
        connection_reader = getattr(self.adapter, "connection", None)
        if callable(connection_reader):
            try:
                connection = connection_reader(symbol)
                if connection.data_status.value == "LIVE":
                    broker_server = connection.broker_server
            except Exception:
                candle_reasons.append("BROKER_SERVER_CHECK_FAILED")
        if symbol and broker_server is not None:
            completed = read_completed_candles(
                self.database_path, symbol=symbol, timeframe="M5",
                broker_server=broker_server, limit=BACKTEST_ARCHIVE_LIMIT,
            )
            if completed:
                status = quote.data_status
                candle_reasons.extend([
                    "LOCAL_ARCHIVE_ACTIVE_BROKER_ONLY",
                    f"BACKTEST_ARCHIVE_LIMIT_{BACKTEST_ARCHIVE_LIMIT}",
                ])
        if not completed:
            status, fetched_reasons, candles = self.adapter.candles(symbol, "M5", BACKTEST_ARCHIVE_LIMIT + 1)
            completed = completed_candles(candles)
            candle_reasons.extend([*fetched_reasons, "BACKTEST_CURRENT_MT5_HISTORY_FALLBACK"])
        if broker_server and symbol:
            from app.storage.intelligence import training_cutoff
            cutoff = training_cutoff(self.database_path, broker=broker_server, symbol=symbol)
            if cutoff:
                completed = [bar for bar in completed if bar.open_time_utc + timedelta(minutes=5) <= cutoff]
                candle_reasons.append("FORWARD_RESERVATION_EXCLUDED_FROM_TRAINING")
        point = quote.point if valid_point(quote.point) else None
        results, trials, backtest_reasons = run_backtest(completed, point)
        if self._active_broker(symbol) != starting_broker:
            return self._discard_backtest(symbol)
        source_timestamp = completed[-1].open_time_utc + timedelta(minutes=5) if completed else quote.source_timestamp_utc
        reasons = [*candle_reasons, *backtest_reasons]
        if point is None:
            reasons.append("POINT_VALUE_UNAVAILABLE")
        response = BacktestResponse(
            observed_at_utc=now,
            source_timestamp_utc=source_timestamp,
            data_status=status,
            reason_codes=list(dict.fromkeys(reasons)),
            symbol=symbol,
            dataset_start_utc=completed[0].open_time_utc if completed else None,
            dataset_end_utc=source_timestamp,
            completed_candles=len(completed),
            results=[result.__dict__ for result in results],
            risk_analysis=risk_report(completed, trials, point),
            cost_model=(
                "Recorded entry-bar MT5 spread only; values are spread-adjusted, not net P&L. Commission, slippage, swap, and fill quality are unavailable."
                if point is not None else
                "Costs unavailable because broker point metadata is unavailable."
            ),
            limitation=(
                "Research replay only. No order was sent; spread-adjusted points are not net performance without commission, slippage, swap, and fill data."
            ),
        )
        if results and symbol:
            run_id = uuid4().hex
            response = response.model_copy(update={"run_id": run_id})
            record_backtest_run(
                self.database_path, run_id=run_id, created_at_utc=now, symbol=symbol, timeframe="M5",
                dataset_start_utc=response.dataset_start_utc, dataset_end_utc=response.dataset_end_utc,
                completed_candles=len(completed), data_status=status.value,
                reason_codes=response.reason_codes, payload=response.model_dump(mode="json"),
            )
        return response

    @staticmethod
    def _discard_backtest(symbol: str | None) -> BacktestResponse:
        return BacktestResponse(
            observed_at_utc=datetime.now(UTC), data_status=DataStatus.DISCONNECTED,
            symbol=symbol, completed_candles=0,
            reason_codes=["BROKER_SOURCE_CHANGED_RETRY_VALIDATION", "NO_ORDER_EXECUTION"],
            cost_model="Unavailable: broker source changed during validation.",
            limitation="Discarded cross-source research; retry after confirming the active broker.",
        )

"""Bounded offline workbench. No native MT5 I/O or provider requests during runs."""
from datetime import UTC, datetime, timedelta
from threading import Lock

from app.analysis.shadow_research import CONFIGURATIONS, evaluate_shadow_research, evaluate_forward_forecasts, stamp
from app.storage.database import read_completed_candles
from app.storage.intelligence import read_forward_windows, record_experiment
from app.storage.shadow_research import read_shadow_sample, read_shadow_status, save_shadow_run, shadow_registry, read_forward_forecasts
from app.storage.connection import transaction
from app.services.intelligence import POLICY_VERSION
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

logger = logging.getLogger(__name__)


class ShadowValidationService:
    def __init__(self, path):
        self.path, self._lock = path, Lock()
        self._forward_due = {}
        self._jobs, self._job_lock, self._executor = {}, Lock(), None

    def start_archive_job(self, broker, symbol, *, limit, extra_cost_points):
        with self._job_lock:
            for job in self._jobs.values():
                if job["job_state"] == "RUNNING":
                    if (job["broker_server"], job["symbol"]) == (broker, symbol):
                        if (job["limit"], job["extra_cost_points"]) != (limit, extra_cost_points):
                            raise RuntimeError("ARCHIVE_REPLAY_RUNNING_WITH_DIFFERENT_PARAMETERS")
                        return dict(job)
                    raise RuntimeError("SHADOW_VALIDATION_ALREADY_RUNNING")
            if self._lock.locked():
                raise RuntimeError("SHADOW_VALIDATION_ALREADY_RUNNING")
            # Retain a small status cache; completed results remain in the append-only registry.
            if len(self._jobs) >= 8:
                self._jobs.pop(next(iter(self._jobs)))
            job_id = str(uuid4())
            job = {"job_id": job_id, "job_state": "RUNNING", "broker_server": broker, "symbol": symbol,
                   "limit": limit, "extra_cost_points": extra_cost_points,
                   "progress": {"stage": "READING_ARCHIVE", "completed": 0, "total": 0}}
            record_experiment(self.path, broker=broker, symbol=symbol, kind="ARCHIVE_REPLAY_JOB_CREATED", payload=job)
            self._jobs[job_id] = job
            try:
                if self._executor is None:
                    self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pyon-archive-replay")
                self._executor.submit(self._archive_job, job_id, broker, symbol, limit, extra_cost_points)
            except Exception as error:
                self._jobs[job_id].update(job_state="FAILED", error=type(error).__name__)
                if self._executor:
                    self._executor.shutdown(wait=False, cancel_futures=True)
                    self._executor = None
                try:
                    record_experiment(self.path, broker=broker, symbol=symbol, kind="ARCHIVE_REPLAY_JOB_FAILURE", payload={"job_id": job_id, "error_type": type(error).__name__})
                except Exception:
                    logger.exception("Unable to persist archive scheduling failure")
                raise
            return dict(job)

    def _archive_job(self, job_id, broker, symbol, limit, extra_cost_points):
        def progress(stage, completed, total):
            with self._job_lock:
                self._jobs[job_id]["progress"] = {"stage": stage, "completed": completed, "total": total}
        try:
            result = self.run_archive(broker, symbol, limit=limit, extra_cost_points=extra_cost_points, job_id=job_id, on_progress=progress)
            with self._job_lock:
                self._jobs[job_id].update(job_state="COMPLETE", result=result)
        except Exception as error:
            with self._job_lock:
                self._jobs[job_id].update(job_state="FAILED", error=type(error).__name__)
            record_experiment(self.path, broker=broker, symbol=symbol, kind="ARCHIVE_REPLAY_JOB_FAILURE", payload={"job_id": job_id, "error_type": type(error).__name__})

    def archive_job_status(self, job_id, broker, symbol):
        with self._job_lock:
            job = self._jobs.get(job_id)
            if job:
                return dict(job) if (job["broker_server"], job["symbol"]) == (broker, symbol) else None
        with transaction(self.path) as db:
            rows = db.execute("SELECT kind,payload_json FROM intelligence_experiments WHERE broker=? AND symbol=? AND policy_version=? AND json_extract(payload_json,'$.job_id')=? ORDER BY created_at_utc DESC LIMIT 2", (broker, symbol, POLICY_VERSION, job_id)).fetchall()
        for kind, payload in rows:
            if kind == "ARCHIVE_POLICY_REPLAY":
                return {"job_id": job_id, "job_state": "COMPLETE", "broker_server": broker, "symbol": symbol, "result": json.loads(payload)}
            if kind == "ARCHIVE_REPLAY_JOB_FAILURE":
                return {"job_id": job_id, "job_state": "FAILED", "broker_server": broker, "symbol": symbol, "error": json.loads(payload)["error_type"]}
        return {"job_id": job_id, "job_state": "INTERRUPTED_SERVER_RESTART", "broker_server": broker, "symbol": symbol} if rows else None

    def close(self):
        if self._executor:
            self._executor.shutdown(wait=False, cancel_futures=True)

    def snapshot(self, broker, symbol):
        registry, latest = shadow_registry(self.path, broker=broker or "", symbol=symbol or "")
        with transaction(self.path) as db:
            row = db.execute("SELECT payload_json FROM intelligence_experiments WHERE broker=? AND symbol=? AND policy_version=? AND kind='FORWARD_MODEL_MONITOR' ORDER BY created_at_utc DESC LIMIT 1",
                (broker or "", symbol or "", POLICY_VERSION)).fetchone()
            archive = db.execute("SELECT payload_json FROM intelligence_experiments WHERE broker=? AND symbol=? AND policy_version=? AND kind='ARCHIVE_POLICY_REPLAY' ORDER BY created_at_utc DESC LIMIT 1",
                (broker or "", symbol or "", POLICY_VERSION)).fetchone()
            job = db.execute("SELECT payload_json FROM intelligence_experiments WHERE broker=? AND symbol=? AND policy_version=? AND kind='ARCHIVE_REPLAY_JOB_CREATED' ORDER BY created_at_utc DESC LIMIT 1",
                (broker or "", symbol or "", POLICY_VERSION)).fetchone()
        return {"broker_server": broker, "symbol": symbol, "registry": registry, "latest_experiment": latest, "forward_monitor": json.loads(row[0]) if row else None,
                "latest_archive_replay": json.loads(archive[0]) if archive else None,
                "archive_job": self.archive_job_status(json.loads(job[0])["job_id"], broker, symbol) if job else None,
                "running": self._lock.locked(), "shadow_status": read_shadow_status(self.path, broker=broker or "", symbol=symbol or "")}

    def run(self, broker, symbol, *, sample_limit, extra_cost_points):
        if not broker or not symbol:
            raise ValueError("BROKER_SCOPE_REQUIRED")
        if not self._lock.acquire(blocking=False):
            raise RuntimeError("SHADOW_VALIDATION_ALREADY_RUNNING")
        attempt_id = None
        try:
            now = datetime.now(UTC)
            registry, _ = shadow_registry(self.path, broker=broker, symbol=symbol)
            attempt_id = record_experiment(self.path, broker=broker, symbol=symbol, kind="SHADOW_VALIDATION_ATTEMPT",
                payload={"registered_configurations_this_run": CONFIGURATIONS, "sample_limit": sample_limit, "extra_cost_points": extra_cost_points})
            rows = read_shadow_sample(self.path, broker=broker, symbol=symbol, limit=sample_limit)
            windows = read_forward_windows(self.path, broker=broker, symbol=symbol)
            m1 = read_completed_candles(self.path, broker_server=broker, symbol=symbol, timeframe="M1", limit=50000)
            m5 = read_completed_candles(self.path, broker_server=broker, symbol=symbol, timeframe="M5", limit=50000)
            result = evaluate_shadow_research(rows, m1, m5, now=now, windows=windows, extra_cost_points=extra_cost_points,
                                              registered_trials=registry["registered_trials"])
            protected_start = min((stamp(w["start_utc"]) for w in windows if now < stamp(w["end_utc"])), default=now)
            from app.storage.news_consensus import read_consensus_vintages
            from app.analysis.shadow_research import evaluate_event_studies
            result["news_studies"] = evaluate_event_studies(rows, m1, m5, now=protected_start-timedelta(microseconds=1),
                consensus_vintages=read_consensus_vintages(self.path, as_of=protected_start-timedelta(microseconds=1)))
            visible = [r for r in rows if stamp(r["observed_at_utc"]) + timedelta(hours=1) < protected_start]
            result["forward_evaluation"] = evaluate_forward_forecasts(visible, m1,
                read_forward_forecasts(self.path, broker=broker, symbol=symbol), now=now)
            result.update(attempt_id=attempt_id, sample_limit=sample_limit, sampled_decisions=len(rows), extra_cost_points=extra_cost_points,
                          archive_m1_bars=len(m1), archive_m5_bars=len(m5))
            return save_shadow_run(self.path, broker=broker, symbol=symbol, report=result, now=datetime.now(UTC))
        except Exception as error:
            if attempt_id:
                record_experiment(self.path, broker=broker, symbol=symbol, kind="SHADOW_VALIDATION_FAILURE",
                                  payload={"attempt_id": attempt_id, "error_type": type(error).__name__})
            raise
        finally:
            self._lock.release()

    def refresh_forward_if_due(self, broker, symbol, *, now=None):
        now = now or datetime.now(UTC)
        key = (broker, symbol)
        if not broker or not symbol or self._forward_due.get(key, now) > now or not self._lock.acquire(blocking=False):
            return
        try:
            self._forward_due[key] = now+timedelta(minutes=5)
            status = read_shadow_status(self.path, broker=broker, symbol=symbol)
            if not status["model_id"]:
                return
            forecasts = read_forward_forecasts(self.path, broker=broker, symbol=symbol)
            rows = read_shadow_sample(self.path, broker=broker, symbol=symbol, limit=5000)
            windows = read_forward_windows(self.path, broker=broker, symbol=symbol)
            cutoff = min((stamp(w["start_utc"]) for w in windows if now < stamp(w["end_utc"])), default=now)
            visible = [r for r in rows if stamp(r["observed_at_utc"])+timedelta(hours=1) < cutoff]
            bars = read_completed_candles(self.path, broker_server=broker, symbol=symbol, timeframe="M1", limit=50000)
            payload = {"observed_at_utc": now.isoformat(), "forecast_count": len(forecasts), "model_id": status["model_id"],
                "reports": evaluate_forward_forecasts(visible, bars, forecasts, now=now), "promotion": "NOT_APPROVED",
                "legacy_forecasts_without_actual_recording_timestamp": sum(not f.get("recorded_at_utc") for f in forecasts)}
            record_experiment(self.path, broker=broker, symbol=symbol, kind="FORWARD_MODEL_MONITOR", payload=payload)
        finally:
            self._lock.release()

    def run_archive(self, broker, symbol, *, limit, extra_cost_points, job_id=None, on_progress=None):
        from app.services.historical_replay import replay_archive, DURATIONS
        from app.storage.intelligence import read_decisions
        if not broker or not symbol:
            raise ValueError("BROKER_SCOPE_REQUIRED")
        if not self._lock.acquire(blocking=False):
            raise RuntimeError("SHADOW_VALIDATION_ALREADY_RUNNING")
        try:
            attempt = record_experiment(self.path, broker=broker, symbol=symbol, kind="ARCHIVE_REPLAY_ATTEMPT",
                                        payload={"limit": limit, "extra_cost_points": extra_cost_points})
            archive = {tf: read_completed_candles(self.path, broker_server=broker, symbol=symbol, timeframe=tf, limit=50000) for tf in DURATIONS}
            frozen = read_decisions(self.path, broker=broker, symbol=symbol, limit=100, include_inputs=True)
            result = replay_archive(archive, frozen, symbol=symbol, now=datetime.now(UTC), limit=limit,
                extra_cost_points=extra_cost_points, windows=read_forward_windows(self.path, broker=broker, symbol=symbol), on_progress=on_progress)
            result.update(broker_server=broker, symbol=symbol, attempt_id=attempt, frozen_sample_limit=100,
                          archive_counts={tf: len(bars) for tf, bars in archive.items()}, job_id=job_id)
            result["experiment_id"] = record_experiment(self.path, broker=broker, symbol=symbol, kind="ARCHIVE_POLICY_REPLAY", payload=result)
            return result
        finally:
            self._lock.release()

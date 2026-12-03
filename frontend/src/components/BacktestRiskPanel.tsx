import { useState } from "react";
import type { BacktestRiskAnalysis } from "../types/api";

const labels: Record<string, string> = {
  recorded_spread: "Recorded spread", double_spread: "2× spread",
  double_spread_plus_10_points: "2× spread + 10 points", one_bar_delay_double_spread: "One-bar delay + 2× spread",
};
const number = (value: number | null) => value === null || !Number.isFinite(value) ? "Unavailable" : value.toFixed(2);

export function BacktestRiskPanel({ report }: { report: BacktestRiskAnalysis }) {
  const [strategy, setStrategy] = useState("PRICE_STRUCTURE_BASELINE");
  const [partition, setPartition] = useState("held_out");
  const row = report.strategies.find((item) => item.strategy_id === strategy) ?? report.strategies[0];
  const sample = row?.partitions.find((item) => item.partition === partition) ?? row?.partitions[0];
  return <details className="backtest-risk"><summary>Risk stress analysis</summary>
    <section role="region" aria-label="Historical risk analysis">
      <p>Fixed historical comparisons, not a live signal filter. Not account P&amp;L. Repeated runs are not new independent evidence.</p>
      {!sample ? <p>No usable risk observations.</p> : <>
        <div className="risk-selectors"><label>Strategy<select value={row.strategy_id} onChange={(event) => setStrategy(event.target.value)}>{report.strategies.map((item) => <option key={item.strategy_id} value={item.strategy_id}>{item.strategy_id.replaceAll("_", " ")}</option>)}</select></label>
          <label>Period<select value={sample.partition} onChange={(event) => setPartition(event.target.value)}>{row.partitions.map((item) => <option key={item.partition} value={item.partition}>{item.partition.replaceAll("_", " ")}</option>)}</select></label></div>
        <p>{sample.observations} non-overlapping observations · {row.overlap_excluded} overlaps excluded · {row.boundary_excluded} split-boundary exclusions</p>
        <p>Largest adverse movement: <strong>{number(sample.max_adverse_excursion_price)}</strong> price units. {sample.tail_state === "INSUFFICIENT_TAIL_SAMPLE" ? "Not enough observations for tail estimates." : "Tail estimates are descriptive, not predictions."}</p>
        {!report.point_available && <p>Point metadata unavailable. Cost statistics are withheld, not zero.</p>}
        <div className="risk-table-scroll"><table><caption>Stress results in points; incomplete costs remain unavailable</caption><thead><tr><th>Scenario</th><th>Usable</th><th>Mean*</th><th>Drawdown*</th><th>Loss streak</th></tr></thead>
          <tbody>{sample.scenarios.map((scenario) => <tr key={scenario.scenario}><th scope="row">{labels[scenario.scenario] ?? scenario.scenario}</th><td>{scenario.usable_observations}</td><td>{number(scenario.mean_spread_adjusted_points)}</td><td>{number(scenario.max_drawdown_points)}</td><td>{scenario.longest_adverse_streak ?? "Unavailable"}</td></tr>)}</tbody></table></div>
        <small>*Recorded-spread scenarios only. Commission, slippage, swap and fills are unverified; no automatic promotion.</small>
      </>}
    </section>
  </details>;
}

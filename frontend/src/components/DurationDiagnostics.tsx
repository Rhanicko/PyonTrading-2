import type { DurationDiagnosticsData } from "../types/intelligence";

export function DurationDiagnostics({ data }: { data: DurationDiagnosticsData }) {
  return <section aria-label="Duration research diagnostics">
    <h4>Duration research</h4>
    <p>{`${data.eligible_cases} usable · ${data.excluded_cases} excluded · Duration estimate not established`}</p>
    {data.descriptive && <p>{`${data.descriptive.target_first} target first · ${data.descriptive.stop_first} stop first · ${data.descriptive.neither} neither by the observation horizon`}</p>}
    <small>Research only. Exclusions include partial publication bars, gaps, ambiguity and overlapping cases. Bar-close timing is approximate; costs and forward validation remain incomplete.</small>
  </section>;
}

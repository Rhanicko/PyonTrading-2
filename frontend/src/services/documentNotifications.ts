import type { DocumentAttention, DocumentSource } from "../types/news";

export function documentAlertTransition(sources: DocumentSource[], seen: string[] | null, nowMs: number): { alerts: DocumentAttention[]; seen: string[] } {
  const previous = new Set(seen ?? []);
  const events = new Map<string, { source: DocumentSource; event: DocumentAttention }>();
  for (const source of sources) for (const event of source.attention ?? []) events.set(event.event_id, { source, event });
  const alerts = [...events.values()].filter(({ source, event }) => {
    const observed = Date.parse(event.observed_at_utc), published = Date.parse(event.published_at_utc);
    return seen !== null && !previous.has(event.event_id) && source.state === "READY"
      && event.signal_authority === false && Number.isFinite(observed) && Number.isFinite(published)
      && published <= observed && observed <= nowMs && nowMs - observed <= 900_000;
  }).sort((a, b) => Date.parse(b.event.observed_at_utc) - Date.parse(a.event.observed_at_utc)).slice(0, 5).map(row => row.event);
  return { alerts, seen: [...new Set([...previous, ...events.keys()])].slice(-100) };
}

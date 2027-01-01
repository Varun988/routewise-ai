import type {JourneyRoute, SearchResult} from '../types/api';
const money = (paise: number) => `₹${(paise / 100).toLocaleString('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2})}`;
const when = (stamp: string) => {const d = new Date(stamp); return Number.isNaN(d.getTime()) ? stamp : d.toLocaleString('en-IN', {dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata'});};
function RouteCard({route, index}: {route: JourneyRoute; index: number}) {
  return <article className="route-card">
    <div className="route-top"><div><span className="eyebrow">Option {index + 1}</span><h3>{money(route.total_fare_paise)}</h3></div>
      <div className="route-meta"><strong>{Math.floor(route.duration_minutes / 60)}h {route.duration_minutes % 60}m</strong>
        <span>{route.transfers} connection(s)</span></div></div>
    <div className="badges"><span className="badge">{route.schedule_feasible ? 'Schedule feasible' : 'Schedule unverified'}</span>
      <span className="badge caution">Unverified itinerary</span></div>
    <ol className="legs">{route.legs.map((leg,i) => <li key={`${leg.service_id}-${i}`}>
      <div className="leg-heading"><strong>{leg.mode}</strong><span>{money(leg.fare_paise)}</span></div>
      <p>{leg.origin_stop} → {leg.destination_stop}</p>
      <p className="muted">{when(leg.departure)} → {when(leg.arrival)}</p>
      <p className="muted">{leg.provider} · {leg.service_id} · {leg.availability} · {leg.data_mode}</p>
      {route.local_transfers[i] && <p className="transfer">Local transfer to next leg: {route.local_transfers[i]?.duration_minutes} min, {money(route.local_transfers[i]!.fare_paise)} (estimate; verify independently)</p>}
    </li>)}</ol>
  </article>;
}
export default function JourneyResults({result}: {result: SearchResult | null}) {
  if (!result) return <section className="panel empty"><h2>Journey results</h2><p className="muted">Search or ask the assistant to see available journey previews.</p></section>;
  const coverage = result.search_coverage;
  return <section className="results" aria-live="polite"><div className="section-heading"><div><h2>Journey results</h2>
    <p>{result.routes.length} standard route(s) · {result.conditional_routes.length} conditional candidate(s)</p></div>
    <span className="badge caution">Not bookable</span></div>
    <div className="notice"><strong>Unverified travel previews.</strong> Prices, seats, schedules, and transfers are not booking guarantees. First/last-mile costs are excluded. The cheapest journey across all providers is not guaranteed.</div>
    {!result.complete && <p className="notice">Search coverage is incomplete. Some routes or providers may be missing.</p>}
    {result.warnings.length > 0 && <div className="notice"><strong>Search warnings</strong><ul>{result.warnings.map((w,i) => <li key={i}>{w}</li>)}</ul></div>}
    {coverage && <div className="coverage"><span>Planned queries: {coverage.planned_queries}</span><span>Attempted: {coverage.attempted_queries}</span>
      <span>Failed: {coverage.failed_queries}</span><span>Cached: {coverage.cached_provider_queries}</span></div>}
    {result.routes.length === 0 && <div className="panel empty">No standard routes returned for this request. This does not mean no journeys exist.</div>}
    {result.routes.map((route,i) => <RouteCard route={route} index={i} key={i} />)}
    {result.conditional_routes.length > 0 && <section className="panel"><h3>Conditional self-managed connections</h3>
      <p>These are not verified through-itineraries. Confirm local transfers, boarding points, timing, and additional costs yourself.</p>
      <ol>{result.conditional_routes.map((_,i) => <li key={i}>Conditional connection candidate {i + 1}: requires independent verification.</li>)}</ol>
    </section>}
  </section>;
}

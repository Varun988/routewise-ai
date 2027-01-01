/// <reference types="vite/client" />
import {useState} from 'react';
import type {JourneyRoute, SearchResult} from '../types/api';
const warningText = (code: string): string => ({
  PROVIDER_UNAVAILABLE: 'A required provider is not configured or available for this search.',
  PROVIDER_QUERY_FAILED: 'A provider query failed. This does not mean no services exist.',
  PROVIDER_FAILURE: 'One or more provider requests failed.',
  NO_FEASIBLE_ROUTES: 'No feasible itinerary could be constructed from the returned inventory.',
  CITY_ACCESS_EGRESS_NOT_PRICED: 'Travel to the first terminal and from the final terminal is not priced.',
  PROVIDER_QUERY_BUDGET_SKIPPED: 'Some provider queries were skipped to respect the execution budget.',
  PROVIDER_EXECUTION_TRUNCATED: 'Provider execution was truncated by its configured limits.',
  GRAPH_TRUNCATED: 'Graph exploration stopped at its configured limit.',
  QUERY_PLAN_TRUNCATED: 'The query plan was truncated by its configured limits.'
} as Record<string, string>)[code] ?? code;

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
function ResultsBody({result}: {result: SearchResult | null}) {
  if (!result) return <section className="panel empty"><h2>Journey results</h2><p className="muted">Search or ask the assistant to see available journey previews.</p></section>;
  const coverage = result.search_coverage;
  return <section className="results" aria-live="polite"><div className="section-heading"><div><h2>Journey results</h2>
    <p>{result.routes.length} standard route(s) · {result.conditional_routes.length} conditional candidate(s)</p></div>
    <span className="badge caution">Not bookable</span></div>
    <div className="notice"><strong>{result.data_mode === 'SYNTHETIC' ? 'Synthetic demonstration.' : 'Unverified travel previews.'}</strong> {result.data_mode === 'SYNTHETIC' ? 'These fares and schedules are invented for testing, not live travel options. ' : ''}Prices, seats, schedules, and transfers are not booking guarantees. First/last-mile costs are excluded. The cheapest journey across all providers is not guaranteed.</div>
    {!result.complete && <p className="notice">Search coverage is incomplete. Some routes or providers may be missing.</p>}
    {result.warnings.length > 0 && <div className="notice"><strong>Search warnings</strong><ul>{result.warnings.map((w,i) => <li key={i}>{warningText(w)}</li>)}</ul></div>}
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


export default function JourneyResults({result}: {result: SearchResult | null}) {
  const [demo,setDemo]=useState<SearchResult|null>(null);
  const [loading,setLoading]=useState(false);
  const [error,setError]=useState('');
  async function loadDemo() {
    setLoading(true); setError('');
    try {
      const response=await fetch('/api/v1/demo/search-v2',{
        method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({origin:'Delhi',destination:'Bengaluru',
          departure_date:'2027-01-20',priority:'CHEAPEST',
          allowed_modes:['TRAIN','BUS','FLIGHT'],max_transfers:2})
      });
      if (!response.ok) throw new Error(response.status===404
        ? 'Synthetic demo is disabled. Start FastAPI with ROUTEWISE_DEV_SYNTHETIC_DEMO=1.'
        : `Demo request failed: HTTP ${response.status}`);
      const data=await response.json() as SearchResult;
      if (data.data_mode!=='SYNTHETIC') throw new Error('Demo response was not labeled synthetic.');
      setDemo(data);
    } catch (cause) {setError(cause instanceof Error ? cause.message : 'Demo request failed.');}
    finally {setLoading(false);}
  }
  return <>
    {import.meta.env.DEV && <div className="panel">
      <button className="secondary" type="button" disabled={loading} onClick={loadDemo}>
        {loading ? 'Loading synthetic demo...' : 'Show synthetic three-mode demo'}
      </button>
      {demo && <button className="secondary" type="button" onClick={()=>setDemo(null)}>Return to search results</button>}
      {error && <p role="alert" className="error">{error}</p>}
    </div>}
    <ResultsBody result={demo ?? result}/>
  </>;
}

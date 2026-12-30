import {useState} from 'react';
type Leg={kind:'INTERCITY'|'LOCAL_TRANSFER';mode:string;origin_terminal:string;destination_terminal:string;departure:string;arrival:string;fare_inr:number;status:string;service_id?:string};
type Route={total_fare_inr:number;duration_minutes:number;intercity_legs:number;legs:Leg[]};
type Result={data_mode:string;validation_mode:string;live_verified:boolean;first_last_mile_included:boolean;routes:Route[];rejected_routes:{reasons:string[];original_fare_inr:number|null}[];provider_calls:Record<string,number>;validated_count:number;candidate_count:number;optimality_guaranteed:boolean;note:string};
const cities=[['BLR','Bengaluru'],['DEL','Delhi'],['AMD','Ahmedabad'],['NAG','Nagpur'],['JAI','Jaipur'],['BOM','Mumbai']];
const terminals:Record<string,string>={SBC:'Bengaluru railway station',ADI:'Ahmedabad railway station','AMD-BUS':'Ahmedabad bus terminal',NGP:'Nagpur railway station','JAI-BUS':'Jaipur bus terminal',JP:'Jaipur railway station',NZM:'Hazrat Nizamuddin railway station','BLR-AIR':'Bengaluru airport','BOM-AIR':'Mumbai airport','DEL-AIR':'Delhi airport'};
function dateText(s:string){return s.replace('T',' ').slice(0,16);}
export default function App(){
 const [origin,setOrigin]=useState('BLR'),[destination,setDestination]=useState('DEL');
 const [day,setDay]=useState('2027-01-05'),[rac,setRac]=useState(false);
 const [result,setResult]=useState<Result|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 async function search(e:React.FormEvent){e.preventDefault();setError('');setResult(null);setBusy(true);
  try{const response=await fetch('/api/v1/search-validated',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({origin_city:origin,destination_city:destination,departure_date:day,allow_rac:rac,max_intercity_legs:3,max_duration_hours:72})});
   if(!response.ok){const body=await response.json().catch(()=>null) as {detail?:string}|null;throw new Error(body?.detail||`Search failed: HTTP ${response.status}`);}
   setResult(await response.json() as Result);
  }catch(e){setError(e instanceof Error?e.message:'Unexpected error');}finally{setBusy(false);}}
 return <main><h1>RouteWise AI</h1><p>India-first multimodal travel optimizer</p>
 <aside><strong>Synthetic demonstration:</strong> fares, schedules and availability are invented. No tickets are bookable.</aside>
 <form onSubmit={search}><label>From city<select value={origin} onChange={e=>setOrigin(e.target.value)}>{cities.map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>
 <label>To city<select value={destination} onChange={e=>setDestination(e.target.value)}>{cities.map(([id,name])=><option key={id} value={id}>{name}</option>)}</select></label>
 <label>Departure date<input type="date" value={day} onChange={e=>setDay(e.target.value)} required/></label>
 <label className="check"><input type="checkbox" checked={rac} onChange={e=>setRac(e.target.checked)}/> Allow RAC</label>
 <button disabled={busy||origin===destination}>{busy?'Searching...':'Find routes'}</button></form>
 {origin===destination&&<p role="alert">Choose different origin and destination cities.</p>}
 {error&&<p role="alert" className="error">{error}</p>}
 {result&&<section aria-live="polite"><h2>Mock-validated candidate journeys</h2><p>{result.routes.length} eligible synthetic itineraries from {result.candidate_count} candidates</p><aside><strong>Simulation only.</strong> Train, bus and flight availability and fares were checked against mock inventory, not real providers. No tickets are bookable. Cheapest means cheapest among returned candidates, not all possible journeys.</aside><p>Mock provider lookups: train {result.provider_calls.train ?? 0}, bus {result.provider_calls.bus ?? 0}, flight {result.provider_calls.flight ?? 0}.</p>
 {!result.first_last_mile_included&&<aside>First-mile and last-mile travel costs are not included. Local transfer costs are illustrative estimates.</aside>}
 {result.routes.length===0&&<p>No eligible journeys in this small sample network.</p>}
 {result.routes.map((route,i)=><article key={i}><h3>{i===0?'Cheapest candidate · ':''}{result.routes.length>0 && route.duration_minutes===Math.min(...result.routes.map(r=>r.duration_minutes))?'Fastest candidate · ':''}Option {i+1}: ₹{route.total_fare_inr.toLocaleString('en-IN')} · {(route.duration_minutes/60).toFixed(1)} hours</h3><p>{route.intercity_legs-1} intercity transfer(s)</p>
 <ol>{route.legs.map((leg,j)=><li key={j}><strong>{leg.kind==='LOCAL_TRANSFER'?'Local transfer':leg.mode.toUpperCase()}</strong><br/>
 {terminals[leg.origin_terminal]||leg.origin_terminal} → {terminals[leg.destination_terminal]||leg.destination_terminal}<br/>
 {dateText(leg.departure)} → {dateText(leg.arrival)}<br/>₹{leg.fare_inr.toLocaleString('en-IN')} · {leg.status}{leg.kind==='LOCAL_TRANSFER'?' (estimated)':''}</li>)}</ol></article>)}
 {result.rejected_routes.length>0&&<details><summary>{result.rejected_routes.length} rejected candidate journey(s)</summary><ol>{result.rejected_routes.map((r,i)=><li key={i}>{r.reasons.join('; ')}</li>)}</ol></details>}</section>}
 <footer>AI chat, real fares and licensed provider APIs are not connected yet.</footer></main>;
}

import {useState, type FormEvent} from 'react';
import type {Mode, Priority, SearchRequest} from '../types/api';

interface Props {busy: boolean; onSearch: (request: SearchRequest) => void;}
const allModes: Mode[] = ['TRAIN', 'BUS', 'FLIGHT'];
const initialDate = new Date(Date.now() + 86400000).toLocaleDateString('en-CA');
export default function SearchForm({busy, onSearch}: Props) {
  const [origin, setOrigin] = useState('Bengaluru');
  const [destination, setDestination] = useState('Delhi');
  const [date, setDate] = useState(initialDate);
  const [priority, setPriority] = useState<Priority>('CHEAPEST');
  const [modes, setModes] = useState<Mode[]>(allModes);
  const [rac, setRac] = useState(false);
  const [unknown, setUnknown] = useState(true);
  const [transfers, setTransfers] = useState(2);
  const [budget, setBudget] = useState('');
  const [validation, setValidation] = useState('');
  function toggle(mode: Mode) {
    setModes(old => old.includes(mode) ? old.filter(m => m !== mode) : [...old, mode]);
  }
  function submit(event: FormEvent) {
    event.preventDefault();
    if (!origin.trim() || !destination.trim() || origin.trim().toLowerCase() === destination.trim().toLowerCase()) {
      setValidation('Enter different origin and destination cities.'); return;
    }
    if (!date || modes.length === 0) {setValidation('Select a departure date and at least one mode.'); return;}
    const fare = budget.trim() === '' ? undefined : Number(budget);
    if (fare !== undefined && (!Number.isSafeInteger(fare) || fare < 0 || fare > 10000000)) {
      setValidation('Enter a whole-number budget between ₹0 and ₹1,00,00,000.'); return;
    }
    setValidation('');
    onSearch({origin: origin.trim(), destination: destination.trim(), departure_date: date,
      priority, allowed_modes: modes, allow_rac: rac,
      allow_unknown_availability: unknown, max_transfers: transfers,
      max_results: 10, ...(fare === undefined ? {} : {max_fare_paise: fare * 100})});
  }
  return <form className="search-form" onSubmit={submit}>
    <div className="form-grid">
      <label>From<input value={origin} onChange={e => setOrigin(e.target.value)} maxLength={120} required placeholder="City" /></label>
      <label>To<input value={destination} onChange={e => setDestination(e.target.value)} maxLength={120} required placeholder="City" /></label>
      <label>Departure date<input type="date" value={date} onChange={e => setDate(e.target.value)} required /></label>
      <label>Optimize for<select value={priority} onChange={e => setPriority(e.target.value as Priority)}>
        <option value="CHEAPEST">Lowest fare</option><option value="FASTEST">Shortest duration</option>
      </select></label>
      <label>Maximum fare (₹)<input type="number" min="0" max="10000000" step="1" value={budget} onChange={e => setBudget(e.target.value)} placeholder="No limit" /></label>
      <label>Maximum transfers<select value={transfers} onChange={e => setTransfers(Number(e.target.value))}>
        {[0,1,2,3].map(n => <option key={n} value={n}>{n}</option>)}
      </select></label>
    </div>
    <fieldset><legend>Travel modes</legend><div className="choice-row">{allModes.map(mode =>
      <label className="check" key={mode}><input type="checkbox" checked={modes.includes(mode)} onChange={() => toggle(mode)} />{mode === 'TRAIN' ? 'Train' : mode === 'BUS' ? 'Bus' : 'Flight'}</label>
    )}</div></fieldset>
    <div className="choice-row">
      <label className="check"><input type="checkbox" checked={rac} onChange={e => setRac(e.target.checked)} />Allow RAC</label>
      <label className="check"><input type="checkbox" checked={unknown} onChange={e => setUnknown(e.target.checked)} />Include unconfirmed availability</label>
    </div>
    {validation && <p className="error" role="alert">{validation}</p>}
    <button className="primary" disabled={busy} type="submit">{busy ? 'Searching…' : 'Find journeys'}</button>
  </form>;
}

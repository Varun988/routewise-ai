import {useState} from 'react';
import AgentChat from './components/AgentChat';
import JourneyResults from './components/JourneyResults';
import SearchForm from './components/SearchForm';
import {searchJourneys} from './services/api';
import type {SearchRequest, SearchResult} from './types/api';
export default function App() {
  const [result, setResult] = useState<SearchResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function search(request: SearchRequest) {
    setBusy(true); setError(''); setResult(null);
    try {setResult(await searchJourneys(request));}
    catch (cause) {setError(cause instanceof Error ? cause.message : 'Search failed.');}
    finally {setBusy(false);}
  }
  return <main className="app-shell">
    <header className="hero"><div className="brand">✦ RouteWise <span>AI</span></div>
      <div className="hero-content"><p className="eyebrow">INDIA-FIRST JOURNEY DISCOVERY</p>
        <h1>One journey. More possibilities.</h1>
        <p>Compare train, bus, flight, and mixed-mode travel, with honest coverage and connection warnings.</p></div>
    </header>
    <div className="main-grid"><div className="left-column"><section className="panel">
      <div className="section-heading"><div><h2>Plan a journey</h2><p>Set your preferences and search the V2 route engine.</p></div></div>
      <SearchForm busy={busy} onSearch={search} /></section>
      <AgentChat onResults={value => {setResult(value); setError('');}} /></div>
      <div className="right-column">{error && <p role="alert" className="error panel">{error}</p>}
        {busy && <div className="panel" role="status">Searching the configured network…</div>}
        <JourneyResults result={result} /></div></div>
    <footer>RouteWise AI · Journey discovery only · No booking or payment services</footer>
  </main>;
}

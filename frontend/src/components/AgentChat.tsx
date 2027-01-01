import {useState, type FormEvent} from 'react';
import {chatWithAgent, ApiError} from '../services/api';
import type {SearchResult} from '../types/api';
interface Props {onResults: (result: SearchResult | null) => void;}
interface Message {role: 'user' | 'assistant'; text: string;}
const storageKey = 'routewise-agent-session-id';
function storedSession(): string | null {try {return sessionStorage.getItem(storageKey);} catch {return null;}}
export default function AgentChat({onResults}: Props) {
  const [session, setSession] = useState<string | null>(storedSession);
  const [text, setText] = useState('');
  const [messages, setMessages] = useState<Message[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function submit(event: FormEvent) {
    event.preventDefault(); const message = text.trim(); if (!message || busy) return;
    setText(''); setError(''); setBusy(true);
    setMessages(old => [...old, {role: 'user', text: message}]);
    try {
      const response = await chatWithAgent(message, session, true);
      setSession(response.session_id);
      try {sessionStorage.setItem(storageKey, response.session_id);} catch { /* browser storage optional */ }
      // ROUTEWISE_FRONTEND_F1: only a new result replaces the displayed itinerary.
      if (response.result) onResults(response.result);
      else if (response.status === 'SEARCH_FAILED') onResults(null);
      const reply = response.status === 'NEEDS_INPUT'
        ? response.explanation || `Please provide: ${(response.missing || []).join(', ')}`
        : response.status === 'SEARCH_FAILED'
          ? `Search unavailable: ${response.detail || 'V2 could not complete this request.'}`
          : response.explanation || (response.status === 'READY' ? 'Your travel preferences are ready.' : 'Search completed.');
      setMessages(old => [...old, {role: 'assistant', text: reply}]);
    } catch (cause) {
      if (cause instanceof ApiError && cause.status === 404 && session) {
        setSession(null);
        try {sessionStorage.removeItem(storageKey);} catch { /* optional */ }
        setError('Your conversation expired or is unavailable. Send your request again to start a new session.');
      } else if (cause instanceof ApiError && cause.status === 409) {
        setError('This conversation changed during your request. Please retry your message.');
      } else {
        setError(cause instanceof Error ? cause.message : 'Chat request failed.');
      }
      // Preserve the message for a retry after HTTP 404/409 or a network failure.
      setText(message);
    }
    finally {setBusy(false);}
  }
  function newConversation() {
    setSession(null); setMessages([]); setText(''); setError(''); onResults(null);
    try {sessionStorage.removeItem(storageKey);} catch { /* optional */ }
  }
  return <section className="panel chat-panel" aria-label="AI travel assistant">
    <div className="section-heading"><div><h2>AI travel assistant</h2><p>Ask for a journey, then refine it naturally.</p></div>
      <button type="button" className="secondary" onClick={newConversation}>New chat</button></div>
    <div className="chat-history" aria-live="polite">
      {messages.length === 0 && <p className="muted">Try: “Bengaluru to Delhi on 2027-01-20, cheapest, only trains and flights.”</p>}
      {messages.map((m,i) => <div key={i} className={`bubble ${m.role}`}>{m.text}</div>)}
      {busy && <p className="muted">Checking your request…</p>}
    </div>
    {error && <p role="alert" className="error">{error}</p>}
    <form className="chat-form" onSubmit={submit}>
      <label className="sr-only" htmlFor="chat-message">Your travel request</label>
      <input id="chat-message" value={text} onChange={e => setText(e.target.value)} maxLength={2000}
        placeholder="Ask RouteWise about a journey…" required />
      <button className="primary" disabled={busy || !text.trim()} type="submit">Send</button>
    </form>
    <p className="muted small">The assistant may use Groq when enabled. Results are not bookings or guarantees.</p>
  </section>;
}

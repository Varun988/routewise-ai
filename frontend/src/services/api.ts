import type {AgentResponse, SearchRequest, SearchResult} from '../types/api';

// ROUTEWISE_FRONTEND_F1: preserve status for expired-session and conflict recovery.
export class ApiError extends Error {
  constructor(message: string, public readonly status: number) {super(message); this.name = 'ApiError';}
}
async function postJson<T>(path: string, payload: unknown): Promise<T> {
  const response = await fetch(path, {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    let detail = `Request failed (HTTP ${response.status})`;
    if (body && typeof body === 'object' && 'detail' in body) {
      const value = (body as {detail: unknown}).detail;
      if (typeof value === 'string') detail = value;
      else if (Array.isArray(value)) detail = value.map(item =>
        item && typeof item === 'object' && 'msg' in item ? String(item.msg) : 'Invalid input'
      ).join('; ');
    }
    throw new ApiError(detail, response.status);
  }
  return response.json() as Promise<T>;
}
export const searchJourneys = (request: SearchRequest) =>
  postJson<SearchResult>('/api/v1/search-v2', request);
export const chatWithAgent = (message: string, sessionId: string | null, executeSearch = true) =>
  postJson<AgentResponse>('/api/v1/agent/chat', {
    message, session_id: sessionId || undefined, execute_search: executeSearch,
  });

export type Mode = 'TRAIN' | 'BUS' | 'FLIGHT';
export type Priority = 'CHEAPEST' | 'FASTEST';
export interface SearchRequest {
  origin: string; destination: string; departure_date: string;
  priority: Priority; allowed_modes: Mode[]; allow_rac: boolean;
  allow_unknown_availability: boolean; max_transfers: number;
  max_results: number; max_fare_paise?: number;
}
export interface JourneyLeg {
  mode: Mode; provider: string; service_id: string;
  origin_stop: string; destination_stop: string;
  departure: string; arrival: string; fare_paise: number;
  availability: string; data_mode: string; observed_at: string;
}
export interface LocalTransfer {
  origin_stop: string; destination_stop: string;
  duration_minutes: number; fare_paise: number;
}
export interface JourneyRoute {
  total_fare_paise: number; duration_minutes: number; transfers: number;
  schedule_feasible: boolean; verified_itinerary: boolean;
  booking_guaranteed: boolean; legs: JourneyLeg[];
  local_transfers: (LocalTransfer | null)[];
}
export interface Coverage {
  planned_queries: number; attempted_queries: number;
  skipped_queries: number; failed_queries: number;
  inventory_previews: number; cached_provider_queries: number;
  execution_truncated: boolean; optimality_guaranteed: boolean;
}
export interface SearchResult {
  data_mode: string; complete: boolean; warnings: string[];
  live_verified: boolean; booking_guaranteed: boolean;
  optimality_guaranteed: boolean; first_last_mile_included: boolean;
  priority: Priority; routes: JourneyRoute[];
  conditional_routes: unknown[]; conditional_route_count: number;
  search_coverage: Coverage;
  provider_coverage?: {planned_modes?: string[]; successful_modes?: string[]; planned_without_inventory?: string[]};
  city_connection_candidate_count?: number;
  intercity_comparison_count?: number;
}
export interface AgentResponse {
  session_id: string; status: 'NEEDS_INPUT' | 'READY' | 'RESULTS' | 'SEARCH_FAILED';
  intent: Record<string, unknown>; searched: boolean;
  intent_source?: string; missing?: string[];
  explanation?: string; detail?: string; http_status?: number;
  result?: SearchResult;
}

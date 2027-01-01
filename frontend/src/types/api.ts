// ROUTEWISE_FRONTEND_F1: agent response contract includes evidence statuses.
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
  conditional_routes: ConditionalRoute[]; conditional_route_count: number;
  search_coverage: Coverage;
  provider_coverage?: {planned_modes?: string[]; successful_modes?: string[]; planned_without_inventory?: string[]};
  city_connection_candidates?: CityConnectionCandidate[];
  city_connection_candidate_count?: number;
  intercity_comparison_count?: number;
}
export interface AgentResponse {
  session_id: string; status: 'NEEDS_INPUT' | 'READY' | 'RESULTS' | 'SEARCH_FAILED' | 'EVIDENCE_ANSWER' | 'EVIDENCE_UNAVAILABLE';
  intent: Record<string, unknown>; searched: boolean;
  intent_source?: string; missing?: string[];
  explanation?: string; detail?: string; http_status?: number;
  result?: SearchResult; evidence_persisted?: boolean;
}


// F2: Backend conditional and city-level preview contracts.
export interface ConnectionScreen {reasons?: string[];connection_gap_minutes?: number;minimum_known_buffer_minutes?: number;[key:string]:unknown;}
export interface ConditionalRoute {status:'CONDITIONAL_SELF_MANAGED';schedule_feasible:false;verified_itinerary:false;booking_guaranteed:false;total_fare_is_complete:false;known_leg_fare_paise:number;duration_minutes:number;transfers:number;local_transfer_required:true;local_transfer_time_verified:false;local_transfer_fare_included:false;connections:ConnectionScreen[];legs:JourneyLeg[];note:string;}
export interface CityLocalConnection {city:string;arrival_stop:string;departure_stop:string;local_travel_required:boolean;local_travel_time_known:boolean;local_travel_fare_included:boolean;feasibility:string;}
export interface CityConnectionCandidate {intercity_fare_paise:number;elapsed_minutes:number;fare_scope:string;schedule_feasible:false;connection_feasibility:string;verified_itinerary:false;booking_guaranteed:false;local_travel_cost_included:false;local_connections:CityLocalConnection[];legs:JourneyLeg[];}

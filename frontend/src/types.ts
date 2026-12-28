export interface MapLocation {
  latitude: number;
  longitude: number;
  source: 'map_click' | 'geocoder';
}

export interface IntersectionCandidate {
  id: number;
  name: string;
  latitude: number;
  longitude: number;
  distance_m: number;
}

export interface Provenance {
  agency: string;
  dataset: string;
  source_url: string;
  record_id?: string;
  observation_date?: string;
  retrieval_timestamp: string;
  spatial_relation?: string;
}

export interface TrafficResult {
  value?: number;
  unit: string;
  result_type: 'DIRECT_OBSERVATION' | 'NEARBY_OBSERVATION' | 'DERIVED_FROM_SOURCE_DATA' | 'UNAVAILABLE';
  provenance?: Provenance;
  message?: string;
}

export interface MapFeature {
  type: string;
  geometry: {
    type: string;
    coordinates: number[] | number[][] | number[][][];
  };
  properties: Record<string, unknown>;
}

export type ChatProvider = 'legacy' | 'snowflake_snapshot';
export interface SnapshotCandidate {
  segment_id: string;
  distance_m: number;
  source_url: string;
}
export interface SnapshotEvidence {
  snapshot_id: string;
  status: 'OBSERVED' | 'CANDIDATE_ONLY' | 'UNAVAILABLE';
  operation?: 'observation' | 'provenance' | 'candidates' | null;
  feature_id?: string | null;
  source_url?: string | null;
  payload_sha256?: string | null;
  metric?: 'ADT' | 'AADT' | null;
  year?: number | null;
  value?: number | null;
  unit?: string | null;
  source_field?: string | null;
  retrieved_at_utc?: string | null;
  candidates: SnapshotCandidate[];
  guard_status: string;
}
export interface ChatProviders {
  default: 'legacy';
  snowflake_snapshot: {
    enabled: boolean;
    auth_required: boolean;
    snapshot_id: string;
    max_question_length: number;
    limitations: string[];
  };
}

export interface ChatRequest {
  provider?: ChatProvider;
  message: string;
  location?: MapLocation;
  selected_intersection_id?: number;
  conversation_id?: string;
}

export interface ChatResponse {
  provider?: ChatProvider;
  snapshot?: SnapshotEvidence | null;
  limitations?: string[];
  status: 'answer' | 'needs_clarification' | 'no_data' | 'error';
  message: string;
  result?: TrafficResult;
  candidates?: IntersectionCandidate[];
  map_features?: MapFeature[];
  conversation_id?: string;
}

export interface GeocodeResult {
  latitude: number;
  longitude: number;
  display_name: string;
  confidence?: number;
}

export interface PlaceResult {
  latitude: number;
  longitude: number;
  name: string;
  display_name: string;
  locality: string;
}

export interface HealthStatus {
  status: string;
  database: string;
  fdot: string;
  gainesville: string;
  navigator: string;
}

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: "ADMIN" | "INVESTIGATOR" | "ANALYST";
  is_active: boolean;
}

export interface AuthToken {
  access_token: string;
  token_type: string;
  user: UserProfile;
}

export interface CaseRecord {
  id: string;
  case_number: string;
  title: string;
  description: string;
  status: string;
  entity_count: number;
  document_count: number;
}

export interface CaseInput {
  title: string;
  description: string;
  case_number?: string;
  priority?: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  tags?: string[];
}

export interface LinkedCase {
  case_id: string;
  shared_entities: {
    entity_id: string | null;
    entity_type: string;
    value: string;
    canonical_value: string | null;
    confidence: number | null;
  }[];
  link_strength: number;
  explanation: string;
}

export interface CaseLinkageResponse {
  case_id: string;
  linked_cases: LinkedCase[];
  source: string;
}

export interface CentralityMetrics {
  degree: number;
  betweenness: number;
  pagerank: number;
}

export interface InfluentialPerson {
  rank?: number;
  entity_id: string;
  name: string;
  entity_type: "PERSON" | string;
  centrality: CentralityMetrics;
  combined_score?: number;
  community_id?: number | null;
  community_label?: string | null;
  linked_cases_count?: number;
  bridge_clusters_count?: number;
  explanation: string;
  disposition?: "INVESTIGATIVE_LEAD_NOT_FACT" | string;
  is_masked?: boolean;
}

export interface NetworkCommunity {
  community_id: number;
  label: string;
  size: number;
  entity_ids: string[];
  case_ids: string[];
  summary?: string;
}

export interface CaseInfluencersResponse {
  case_id: string;
  influencers: InfluentialPerson[];
  communities: NetworkCommunity[];
  method: string;
  disclaimer: string;
}

export interface CaseCommunitiesResponse {
  case_id: string;
  communities: NetworkCommunity[];
  method: string;
  total_communities: number;
}

export interface CaseInsightPattern {
  pattern_type: string;
  case_ids: string[];
  confidence: number;
  supporting_entity_ids: string[];
  explanation: string;
  disposition: "INVESTIGATIVE_LEAD_NOT_FACT" | string;
}

export interface LinkCandidate {
  source_entity_id: string;
  target_entity_id: string;
  source_name?: string;
  target_name?: string;
  confidence: number;
  common_neighbor_ids: string[];
  explanation: string;
  method?: string;
  disposition: "INVESTIGATIVE_LEAD_NOT_FACT" | string;
}

export interface CaseInsightsResponse {
  case_id: string;
  influential_people: InfluentialPerson[];
  patterns: CaseInsightPattern[];
  /** Optional while older graph services expose candidates only as pattern cards. */
  link_candidates?: LinkCandidate[];
  communities?: NetworkCommunity[];
  status: "complete" | "partial" | "unavailable" | string;
  warnings: string[];
  disclaimer: string;
}

export interface ExtractionMention {
  entity_id: string;
  entity_type: string;
  value: string;
  normalized_value: string;
  confidence: number;
  start_offset: number;
  end_offset: number;
  source_field: string;
  page_number?: number | null;
  page_start_offset?: number | null;
  page_end_offset?: number | null;
  text_source?: "embedded" | "ocr" | null;
  ocr_confidence?: number | null;
}

export interface ExtractionPreview {
  text: string;
  model: string;
  warnings: string[];
  entities: ExtractionMention[];
  document_sha256: string | null;
}

export interface EvidenceDocument {
  id: string;
  case_id: string;
  original_filename: string;
  processing_status: "PENDING" | "PROCESSING" | "COMPLETED" | "FAILED";
  extracted_entity_count: number;
  error_message: string | null;
}

export interface ProcessResult {
  success: boolean;
  document_id: string;
  case_id: string;
  message: string;
}
export interface DashboardMetrics {
  total_cases: number;
  high_risk_cases: number;
  linked_networks: number;
  money_flow: string | null;
  active_investigations: number;
  total_entities: number;
  total_relationships: number;
  pending_reviews: number;
  currency: "INR";
}

export interface DashboardOverview {
  generated_at: string;
  data_backend: "postgres" | "memory";
  metrics: DashboardMetrics;
  statistics: {
    cases_by_status: Record<string, number>;
    cases_by_priority: Record<string, number>;
    entities_by_type: Record<string, number>;
    transaction_timeline: { date: string; amount: string; count: number }[];
  };
}

export interface ConnectionAlert {
  detector?: string;
  disposition?: string;
  evidence_refs?: string[];
  entity_ids?: string[];
  edge_ids?: string[];
  id: string;
  case_ids: string[];
  severity: "LOW" | "MEDIUM" | "HIGH";
  status: "NEW" | "ACKNOWLEDGED";
  title: string;
  explanation: string;
  created_at: string;
}

export interface ConnectionAlertPage {
  total: number;
  unread: number;
  items: ConnectionAlert[];
  available?: boolean;
}

export type StructuredEvidenceKind =
  | "cdr"
  | "transactions"
  | "criminal_history"
  | "surveillance"
  | "social_media"
  | "intelligence";

export interface IngestionReceipt {
  id: string;
  case_id: string;
  document_id: string;
  kind: StructuredEvidenceKind;
  source_sha256: string;
  record_count: number;
  inserted_records: number;
  duplicate_records: number;
  status: "PENDING" | "COMPLETED";
  graph_cursor: number;
  graph_total: number;
  created_at: string;
  completed_at: string | null;
  last_error: string | null;
}

export interface AnomalyEvidenceRef {
  record_id: string;
  source_type: string;
  timestamp: string;
  detail: string;
}

export interface AnomalyAlert {
  id: string;
  detector: string;
  category: string;
  severity: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL" | string;
  confidence: number;
  ml_outlier_score?: number | null;
  title: string;
  reason: string;
  case_ids: string[];
  entity_ids: string[];
  entity_labels?: string[];
  edge_ids: string[];
  evidence_refs: AnomalyEvidenceRef[];
  disposition: "INVESTIGATIVE_LEAD_NOT_FACT" | string;
  status: "NEW" | "ACKNOWLEDGED" | string;
  created_at: string;
}

export interface DashboardAnomaliesResponse {
  total: number;
  unread: number;
  items: AnomalyAlert[];
  available?: boolean;
}

export interface CaseAnomaliesResponse {
  case_id: string;
  total: number;
  unread: number;
  anomalies: AnomalyAlert[];
  disclaimer: string;
}

export interface BriefSourceEvidence {
  document_id?: string | null;
  source_field: string;
  row_number?: number | null;
  column?: string | null;
  start_offset?: number | null;
  end_offset?: number | null;
  source_sha256?: string | null;
  value: string;
}

export interface BriefRelationshipItem {
  id: string;
  direction: "OUTGOING" | "INCOMING" | string;
  relationship_type: string;
  peer_id: string;
  peer_name: string;
  peer_type: string;
  description?: string | null;
  confidence_score: number;
  is_masked?: boolean;
}

export interface BriefLinkedCaseItem {
  case_id: string;
  case_number: string;
  title: string;
  link_strength: number;
  explanation: string;
}

export interface BriefShortestPathItem {
  target_entity_id: string;
  target_name: string;
  target_type: string;
  path_found: boolean;
  hop_count: number;
  steps: Array<{
    source_label: string;
    relationship_type: string;
    target_label: string;
    confidence?: number;
  }>;
  summary: string;
}

export interface EntityBriefResponse {
  entity_id: string;
  case_id: string;
  name: string;
  entity_type: string;
  description?: string | null;
  confidence_score: number;
  review_status: string;
  is_masked: boolean;
  centrality?: InfluentialPerson | null;
  linked_cases: BriefLinkedCaseItem[];
  relationships: BriefRelationshipItem[];
  active_anomalies: AnomalyAlert[];
  source_evidence: BriefSourceEvidence[];
  shortest_paths: BriefShortestPathItem[];
  disposition: "INVESTIGATIVE_LEAD_NOT_FACT" | string;
  disclaimer: string;
}

from typing import Any

from pydantic import BaseModel, Field


class GraphNode(BaseModel):
    id: str
    label: str
    type: str
    properties: dict[str, Any] = Field(default_factory=dict)
    confidence_score: float = 1.0


class GraphEdge(BaseModel):
    id: str
    source: str
    target: str
    label: str
    type: str
    properties: dict[str, Any] = Field(default_factory=dict)
    confidence_score: float = 1.0


class GraphStats(BaseModel):
    total_nodes: int = 0
    total_edges: int = 0
    density: float = 0.0
    node_types_breakdown: dict[str, int] = Field(default_factory=dict)
    relationship_types_breakdown: dict[str, int] = Field(default_factory=dict)
    top_connected_entities: list[dict[str, Any]] = Field(default_factory=list)


class GraphResponse(BaseModel):
    case_id: str
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
    stats: GraphStats


class EntityConnectionsResponse(BaseModel):
    entity_id: str
    entity_name: str
    entity_type: str
    connections_count: int
    connected_nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)


class EntityNeighborsResponse(BaseModel):
    entity_id: str
    depth: int = 1
    total_neighbors: int
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)


class ShortestPathResponse(BaseModel):
    source_entity_id: str
    target_entity_id: str
    path_found: bool
    hop_count: int = 0
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
    message: str = "Path evaluation completed"


class SharedLinkEntity(BaseModel):
    entity_id: str | None = None
    entity_type: str
    value: str
    canonical_value: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    is_masked: bool = False


class LinkScoreComponents(BaseModel):
    entity_overlap: float = Field(ge=0, le=1)
    phone_overlap: float = Field(ge=0, le=1)
    transaction_overlap: float = Field(ge=0, le=1)
    location_overlap: float = Field(ge=0, le=1)
    semantic_similarity: float = Field(ge=0, le=1)


class LinkedCase(BaseModel):
    case_id: str
    shared_entities: list[SharedLinkEntity]
    link_strength: float = Field(ge=0, le=1)
    explanation: str
    score_components: LinkScoreComponents | None = None


class CaseLinkageResponse(BaseModel):
    case_id: str
    linked_cases: list[LinkedCase]
    source: str = "graph"


class CentralityMetrics(BaseModel):
    degree: float = Field(ge=0.0)
    betweenness: float = Field(ge=0.0)
    pagerank: float = Field(ge=0.0)


class CentralityResponse(BaseModel):
    entity_id: str
    centrality: CentralityMetrics
    explanation: str


class CasePattern(BaseModel):
    pattern_type: str
    case_ids: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    supporting_entity_ids: list[str] = Field(default_factory=list)
    explanation: str
    disposition: str = "INVESTIGATIVE_LEAD_NOT_FACT"


class CasePatternsResponse(BaseModel):
    case_id: str
    patterns: list[CasePattern] = Field(default_factory=list)


class LinkCandidate(BaseModel):
    source_entity_id: str
    target_entity_id: str
    source_name: str | None = None
    target_name: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    common_neighbor_ids: list[str] = Field(default_factory=list)
    explanation: str
    method: str | None = None
    disposition: str = "INVESTIGATIVE_LEAD_NOT_FACT"


class LinkPredictionsResponse(BaseModel):
    predictions: list[LinkCandidate] = Field(default_factory=list)


class InfluentialPerson(BaseModel):
    rank: int = Field(default=1, ge=1)
    entity_id: str
    name: str
    entity_type: str = "PERSON"
    centrality: CentralityMetrics
    combined_score: float = Field(default=0.0, ge=0.0, le=1.0)
    community_id: int | None = None
    community_label: str | None = None
    linked_cases_count: int = 1
    bridge_clusters_count: int = 0
    explanation: str
    disposition: str = "INVESTIGATIVE_LEAD_NOT_FACT"
    is_masked: bool = False


class NetworkCommunity(BaseModel):
    community_id: int
    label: str
    size: int
    entity_ids: list[str] = Field(default_factory=list)
    case_ids: list[str] = Field(default_factory=list)
    summary: str = ""


class CaseCommunitiesResponse(BaseModel):
    case_id: str
    communities: list[NetworkCommunity] = Field(default_factory=list)
    method: str = "greedy_modularity"
    total_communities: int = 0


class CaseInfluencersResponse(BaseModel):
    case_id: str
    influencers: list[InfluentialPerson] = Field(default_factory=list)
    communities: list[NetworkCommunity] = Field(default_factory=list)
    method: str = "greedy_modularity+weighted_centrality"
    disclaimer: str = (
        "Centrality scores rank structural connectivity in the observed graph; "
        "they are investigative leads and do not establish guilt or identity."
    )


class CaseInsightsResponse(BaseModel):
    case_id: str
    patterns: list[CasePattern] = Field(default_factory=list)
    influential_people: list[InfluentialPerson] = Field(default_factory=list)
    link_candidates: list[LinkCandidate] = Field(default_factory=list)
    communities: list[NetworkCommunity] = Field(default_factory=list)
    status: str = "complete"
    warnings: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "Network analytics are investigative leads, not findings of identity, involvement, or guilt. "
        "Review the underlying source evidence before taking action."
    )


class AnomalyEvidenceRef(BaseModel):
    record_id: str
    source_type: str
    timestamp: str = ""
    detail: str = ""


class AnomalyAlert(BaseModel):
    id: str
    detector: str
    category: str
    severity: str
    confidence: float = Field(ge=0.0, le=1.0)
    ml_outlier_score: float | None = None
    review_priority: float | None = Field(default=None, ge=0)
    title: str
    reason: str
    case_ids: list[str] = Field(default_factory=list)
    entity_ids: list[str] = Field(default_factory=list)
    entity_labels: list[str] = Field(default_factory=list)
    edge_ids: list[str] = Field(default_factory=list)
    evidence_refs: list[AnomalyEvidenceRef] = Field(default_factory=list)
    disposition: str = "INVESTIGATIVE_LEAD_NOT_FACT"
    status: str = "NEW"
    created_at: str = ""


class CaseAnomaliesResponse(BaseModel):
    case_id: str
    total: int
    unread: int
    anomalies: list[AnomalyAlert] = Field(default_factory=list)
    disclaimer: str = (
        "Detected patterns and outlier scores are investigative leads requiring source verification, "
        "not findings of guilt."
    )


class DashboardAnomaliesResponse(BaseModel):
    total: int
    unread: int
    items: list[AnomalyAlert] = Field(default_factory=list)


class BriefSourceEvidence(BaseModel):
    document_id: str | None = None
    source_field: str = ""
    row_number: int | None = None
    column: str | None = None
    start_offset: int | None = None
    end_offset: int | None = None
    source_sha256: str | None = None
    value: str = ""


class BriefRelationshipItem(BaseModel):
    id: str
    direction: str
    relationship_type: str
    peer_id: str
    peer_name: str
    peer_type: str
    description: str | None = None
    confidence_score: float = 1.0
    is_masked: bool = False


class BriefLinkedCaseItem(BaseModel):
    case_id: str
    case_number: str = ""
    title: str = ""
    link_strength: float = 0.0
    explanation: str = ""


class BriefShortestPathItem(BaseModel):
    target_entity_id: str
    target_name: str
    target_type: str
    path_found: bool
    hop_count: int = 0
    steps: list[dict[str, Any]] = Field(default_factory=list)
    summary: str = ""


class EntityBriefResponse(BaseModel):
    entity_id: str
    case_id: str
    name: str
    entity_type: str
    description: str | None = None
    confidence_score: float = 1.0
    review_status: str = "PENDING"
    is_masked: bool = False
    centrality: InfluentialPerson | None = None
    linked_cases: list[BriefLinkedCaseItem] = Field(default_factory=list)
    relationships: list[BriefRelationshipItem] = Field(default_factory=list)
    active_anomalies: list[AnomalyAlert] = Field(default_factory=list)
    source_evidence: list[BriefSourceEvidence] = Field(default_factory=list)
    shortest_paths: list[BriefShortestPathItem] = Field(default_factory=list)
    disposition: str = "INVESTIGATIVE_LEAD_NOT_FACT"
    disclaimer: str = (
        "This Intelligence Brief aggregates observed evidence and graph leads for investigator review. "
        "It is not a finding of guilt or identity."
    )

"""Case API adapter for graph persistence and read-side network views."""

from __future__ import annotations

import logging
import uuid
from abc import ABC, abstractmethod
from collections import deque
from itertools import pairwise
from typing import Any

import httpx

from app.core.config import settings
from app.core.entity_identity import normalized_entity_value
from app.repositories.entity_repo import EntityRepositoryInterface
from app.repositories.registry import entity_repository, relationship_repository
from app.repositories.relationship_repo import (
    RelationshipRepositoryInterface,
)
from app.schemas.graph import (
    CaseCommunitiesResponse,
    CaseInfluencersResponse,
    CasePatternsResponse,
    CentralityMetrics,
    CentralityResponse,
    EntityConnectionsResponse,
    EntityNeighborsResponse,
    GraphEdge,
    GraphNode,
    GraphResponse,
    GraphStats,
    InfluentialPerson,
    LinkCandidate,
    LinkPredictionsResponse,
    NetworkCommunity,
    ShortestPathResponse,
)

logger = logging.getLogger(__name__)

GRAPH_ENTITY_TYPES = {
    "PHONE_NUMBER": "PHONE",
    "ORGANIZATION": "ORG",
    "BANK_ACCOUNT": "BANK_ACCOUNT",
}
GRAPH_RELATIONSHIP_TYPES = {
    "COMMUNICATED_WITH": "CALLED",
    "TRANSFERRED_FUNDS": "TRANSFERRED_TO",
    "OWNER_OF": "OWNS",
}


class GraphServiceInterface(ABC):
    @abstractmethod
    async def sync_entity(self, case_id: str, entity: Any) -> None: ...

    @abstractmethod
    async def sync_relationship(self, case_id: str, relationship: Any) -> None: ...

    @abstractmethod
    async def get_case_graph(self, case_id: str) -> GraphResponse: ...

    @abstractmethod
    async def get_entity_connections(
        self, entity_id: str,
    ) -> EntityConnectionsResponse | None: ...

    @abstractmethod
    async def get_entity_neighbors(
        self, entity_id: str, depth: int = 1,
    ) -> EntityNeighborsResponse | None: ...

    @abstractmethod
    async def get_graph_stats(self, case_id: str) -> GraphStats: ...

    @abstractmethod
    async def get_case_linkage(self, case_id: str) -> dict[str, Any]: ...

    @abstractmethod
    async def get_case_patterns(self, case_id: str) -> CasePatternsResponse | None: ...

    @abstractmethod
    async def get_entity_centrality(self, entity_id: str) -> CentralityResponse | None: ...

    @abstractmethod
    async def get_case_link_predictions(self, case_id: str) -> list[LinkCandidate] | None: ...

    @abstractmethod
    async def get_case_influencers(self, case_id: str, limit: int = 10) -> CaseInfluencersResponse: ...

    @abstractmethod
    async def get_case_communities(self, case_id: str) -> CaseCommunitiesResponse: ...

    @abstractmethod
    async def get_shortest_path(
        self, source_entity_id: str, target_entity_id: str,
    ) -> ShortestPathResponse: ...


class IntegratedGraphService(GraphServiceInterface):
    """Keep local API reads responsive while mirroring writes to Neo4j."""

    def __init__(
        self,
        ent_repo: EntityRepositoryInterface = entity_repository,
        rel_repo: RelationshipRepositoryInterface = relationship_repository,
        base_url: str | None = None,
    ) -> None:
        self._ent_repo = ent_repo
        self._rel_repo = rel_repo
        configured = base_url or settings.GRAPH_SERVICE_URL
        self._base_url = configured.rstrip("/") + "/api/v1"
        self._timeout = 75.0 if httpx.URL(configured).host.endswith(".onrender.com") else 8.0

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.request(
                    method,
                    f"{self._base_url}{path}",
                    json=json,
                    params=params,
                    headers={"X-Service-Token": settings.SERVICE_AUTH_TOKEN},
                )
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as exc:
            logger.warning("Graph service request failed: %s %s (%s)", method, path, type(exc).__name__)
            if method != "GET" and settings.DATA_BACKEND == "postgres":
                raise
            return None

    @staticmethod
    def _graph_entity_id(entity: Any) -> str:
        kind = GRAPH_ENTITY_TYPES.get(entity.entity_type.value, entity.entity_type.value)
        value = entity.name
        canonical = normalized_entity_value(kind, value)
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"crimelens:entity:{kind}:{canonical}"))

    async def sync_entity(self, case_id: str, entity: Any) -> None:
        entity_type = GRAPH_ENTITY_TYPES.get(entity.entity_type.value, entity.entity_type.value)
        for occurrence in entity.properties.get("occurrences") or [{}]:
            await self._request(
                "POST", "/entities",
                json={
                    "case_id": case_id,
                    "entity_id": self._graph_entity_id(entity),
                    "entity_type": entity_type,
                    "value": occurrence.get("value", entity.name),
                    "normalized_value": normalized_entity_value(entity_type, entity.name),
                    "confidence": entity.confidence_score,
                    "source_field": occurrence.get("document_id", "case_api"),
                    "start_offset": occurrence.get("start_offset"),
                    "end_offset": occurrence.get("end_offset"),
                },
            )

    async def sync_relationship(self, case_id: str, relationship: Any) -> None:
        relation_type = GRAPH_RELATIONSHIP_TYPES.get(
            relationship.relationship_type.value,
            relationship.relationship_type.value,
        )
        source = await self._ent_repo.get_by_id(relationship.source_entity_id)
        target = await self._ent_repo.get_by_id(relationship.target_entity_id)
        if not source or not target or source.case_id != case_id or target.case_id != case_id:
            raise ValueError("Relationship endpoints must belong to the case")
        await self.sync_entity(case_id, source)
        await self.sync_entity(case_id, target)
        await self._request(
            "POST",
            "/relationships",
            json={
                "source_entity_id": self._graph_entity_id(source),
                "target_entity_id": self._graph_entity_id(target),
                "relationship_type": relation_type,
                "source_case_id": case_id,
                "confidence": relationship.confidence_score,
                "why_linked": relationship.description
                or f"Observed in case {case_id}",
                "evidence_record_id": relationship.properties.get("transaction_id")
                or relationship.properties.get("cdr_id") or relationship.id,
            },
        )

    @staticmethod
    def _node(entity: Any) -> GraphNode:
        return GraphNode(
            id=entity.id,
            label=entity.name,
            type=entity.entity_type.value,
            properties=entity.properties,
            confidence_score=entity.confidence_score,
        )

    @staticmethod
    def _edge(relationship: Any) -> GraphEdge:
        return GraphEdge(
            id=relationship.id,
            source=relationship.source_entity_id,
            target=relationship.target_entity_id,
            label=relationship.relationship_type.value,
            type=relationship.relationship_type.value,
            properties=relationship.properties,
            confidence_score=relationship.confidence_score,
        )

    async def get_case_graph(self, case_id: str) -> GraphResponse:
        entities, _ = await self._ent_repo.list_by_case(case_id, limit=500)
        relationships, _ = await self._rel_repo.list_by_case(case_id, limit=500)
        stats = await self.get_graph_stats(case_id)
        return GraphResponse(
            case_id=case_id,
            nodes=[self._node(entity) for entity in entities],
            edges=[self._edge(relationship) for relationship in relationships],
            stats=stats,
        )

    async def get_entity_connections(
        self, entity_id: str,
    ) -> EntityConnectionsResponse | None:
        target = await self._ent_repo.get_by_id(entity_id)
        if not target:
            return None
        relationships = await self._rel_repo.list_by_entity(entity_id)
        neighbor_ids = {
            relationship.target_entity_id
            if relationship.source_entity_id == entity_id
            else relationship.source_entity_id
            for relationship in relationships
        }
        neighbors = []
        for neighbor_id in sorted(neighbor_ids):
            entity = await self._ent_repo.get_by_id(neighbor_id)
            if entity:
                neighbors.append(self._node(entity))
        return EntityConnectionsResponse(
            entity_id=target.id,
            entity_name=target.name,
            entity_type=target.entity_type.value,
            connections_count=len(neighbors),
            connected_nodes=neighbors,
            edges=[self._edge(relationship) for relationship in relationships],
        )

    async def get_entity_neighbors(
        self, entity_id: str, depth: int = 1,
    ) -> EntityNeighborsResponse | None:
        if not await self._ent_repo.get_by_id(entity_id):
            return None
        visited = {entity_id}
        relationships: dict[str, Any] = {}
        queue = deque([(entity_id, 0)])
        while queue:
            current, current_depth = queue.popleft()
            if current_depth >= depth:
                continue
            for relationship in await self._rel_repo.list_by_entity(current):
                relationships[relationship.id] = relationship
                neighbor = (
                    relationship.target_entity_id
                    if relationship.source_entity_id == current
                    else relationship.source_entity_id
                )
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, current_depth + 1))
        nodes = []
        for node_id in sorted(visited):
            entity = await self._ent_repo.get_by_id(node_id)
            if entity:
                nodes.append(self._node(entity))
        return EntityNeighborsResponse(
            entity_id=entity_id,
            depth=depth,
            total_neighbors=max(0, len(nodes) - 1),
            nodes=nodes,
            edges=[self._edge(item) for item in relationships.values()],
        )

    async def get_graph_stats(self, case_id: str) -> GraphStats:
        entities, _ = await self._ent_repo.list_by_case(case_id, limit=500)
        relationships, _ = await self._rel_repo.list_by_case(case_id, limit=500)
        node_types: dict[str, int] = {}
        degree: dict[str, int] = {}
        relationship_types: dict[str, int] = {}
        for entity in entities:
            key = entity.entity_type.value
            node_types[key] = node_types.get(key, 0) + 1
        for relationship in relationships:
            key = relationship.relationship_type.value
            relationship_types[key] = relationship_types.get(key, 0) + 1
            degree[relationship.source_entity_id] = degree.get(relationship.source_entity_id, 0) + 1
            degree[relationship.target_entity_id] = degree.get(relationship.target_entity_id, 0) + 1
        from app.services.privacy import masked_entity

        top_connected = []
        for entity_id, count in sorted(degree.items(), key=lambda item: (-item[1], item[0]))[:5]:
            entity = await self._ent_repo.get_by_id(entity_id)
            if entity:
                top_connected.append(
                    {"id": entity.id, "name": masked_entity(entity).name, "type": entity.entity_type.value, "degree": count}
                )
        node_count = len(entities)
        edge_count = len(relationships)
        density = (
            (2 * edge_count) / (node_count * (node_count - 1))
            if node_count > 1
            else 0.0
        )
        return GraphStats(
            total_nodes=node_count,
            total_edges=edge_count,
            density=round(density, 4),
            node_types_breakdown=node_types,
            relationship_types_breakdown=relationship_types,
            top_connected_entities=top_connected,
        )

    async def get_case_linkage(self, case_id: str) -> dict[str, Any]:
        remote = await self._request("GET", f"/linkage/{case_id}")
        if remote is not None:
            return remote
        if not hasattr(self._ent_repo, "_entities"):
            from fastapi import HTTPException

            raise HTTPException(status_code=503, detail="Case linkage unavailable; graph service could not be reached.")
        records = list(self._ent_repo._entities.values())
        own = {
            (item["entity_type"].value, item["name"].strip().casefold())
            for item in records
            if item["case_id"] == case_id
        }
        grouped: dict[str, list[dict[str, str]]] = {}
        for item in records:
            other_case = item["case_id"]
            key = (item["entity_type"].value, item["name"].strip().casefold())
            if other_case != case_id and key in own:
                grouped.setdefault(other_case, []).append(
                    {"entity_type": key[0], "value": item["name"]}
                )
        return {
            "case_id": case_id,
            "linked_cases": [
                {
                    "case_id": linked_case,
                    "shared_entities": shared,
                    "link_strength": round(min(0.99, 0.45 + 0.2 * len(shared)), 2),
                    "explanation": (
                        f"Cases share {len(shared)} normalized entity signal(s): "
                        + ", ".join(f"{item['entity_type']} {item['value']}" for item in shared)
                    ),
                }
                for linked_case, shared in sorted(grouped.items())
            ],
            "source": "case_api_fallback",
        }

    async def get_case_patterns(self, case_id: str) -> CasePatternsResponse | None:
        payload = await self._request("GET", f"/patterns/{case_id}")
        if payload is None:
            return None
        patterns = CasePatternsResponse.model_validate(payload)
        entities, _ = await self._ent_repo.list_by_case(case_id, limit=500)
        local_ids = {entity.id for entity in entities}
        graph_to_local = {self._graph_entity_id(entity): entity.id for entity in entities}
        return patterns.model_copy(update={
            "patterns": [
                pattern.model_copy(update={
                    "supporting_entity_ids": [
                        graph_to_local.get(entity_id, entity_id)
                        for entity_id in pattern.supporting_entity_ids
                        if entity_id in graph_to_local or entity_id in local_ids
                    ],
                })
                for pattern in patterns.patterns
            ],
        })

    async def get_entity_centrality(self, entity_id: str) -> CentralityResponse | None:
        entity = await self._ent_repo.get_by_id(entity_id)
        if not entity:
            return None
        payload = await self._request("GET", f"/centrality/{self._graph_entity_id(entity)}")
        if payload is None:
            return None
        centrality = CentralityResponse.model_validate(payload)
        # Keep graph-service identifiers behind the authenticated Case API boundary.
        return centrality.model_copy(update={"entity_id": entity.id})

    async def get_case_link_predictions(self, case_id: str) -> list[LinkCandidate] | None:
        """Return only predictions whose endpoints are local to the requested case."""
        payload = await self._request("GET", "/link-predictions", params={"limit": 100})
        if payload is None:
            return None
        predictions = LinkPredictionsResponse.model_validate(payload)
        entities, _ = await self._ent_repo.list_by_case(case_id, limit=500)
        local_by_id = {entity.id: entity for entity in entities}
        graph_to_local = {self._graph_entity_id(entity): entity.id for entity in entities}

        def local_id(graph_id: str) -> str | None:
            return graph_to_local.get(graph_id) or (graph_id if graph_id in local_by_id else None)

        candidates = []
        for prediction in predictions.predictions:
            source_id = local_id(prediction.source_entity_id)
            target_id = local_id(prediction.target_entity_id)
            if not source_id or not target_id or source_id == target_id:
                continue
            common_ids = [
                mapped_id
                for entity_id in prediction.common_neighbor_ids
                if (mapped_id := local_id(entity_id)) is not None
            ]
            source = local_by_id[source_id]
            target = local_by_id[target_id]
            candidates.append(prediction.model_copy(update={
                "source_entity_id": source_id,
                "target_entity_id": target_id,
                "source_name": source.name,
                "target_name": target.name,
                "common_neighbor_ids": common_ids,
            }))
        return candidates

    async def _sync_case_to_graph(self, case_id: str, entities: list[Any]) -> None:
        """Lazily mirror Postgres-seeded entities and relationships into graph-service."""
        try:
            relationships, _ = await self._rel_repo.list_by_case(case_id, limit=500)
            by_id = {entity.id: entity for entity in entities}
            for entity in entities:
                await self.sync_entity(case_id, entity)
            for relationship in relationships:
                source = by_id.get(relationship.source_entity_id)
                target = by_id.get(relationship.target_entity_id)
                if not source or not target:
                    continue
                relation_type = GRAPH_RELATIONSHIP_TYPES.get(
                    relationship.relationship_type.value,
                    relationship.relationship_type.value,
                )
                await self._request(
                    "POST",
                    "/relationships",
                    json={
                        "source_entity_id": self._graph_entity_id(source),
                        "target_entity_id": self._graph_entity_id(target),
                        "relationship_type": relation_type,
                        "source_case_id": case_id,
                        "confidence": relationship.confidence_score,
                        "why_linked": relationship.description or f"Observed in case {case_id}",
                        "evidence_record_id": relationship.properties.get("transaction_id")
                        or relationship.properties.get("cdr_id") or relationship.id,
                    },
                )
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Lazy case sync to graph-service failed for %s: %s", case_id, exc)

    async def get_case_communities(self, case_id: str) -> CaseCommunitiesResponse:
        remote = await self._request("GET", "/communities", params={"case_id": case_id})
        entities, _ = await self._ent_repo.list_by_case(case_id, limit=500)
        if remote is not None and not remote.get("communities") and entities and settings.DATA_BACKEND == "postgres":
            await self._sync_case_to_graph(case_id, entities)
            remote = await self._request("GET", "/communities", params={"case_id": case_id})
        local_by_id = {entity.id: entity for entity in entities}
        graph_to_local = {self._graph_entity_id(entity): entity.id for entity in entities}

        if remote is not None:
            communities = []
            for item in remote.get("communities", []):
                local_members = []
                for member in item.get("members", []):
                    gid = member.get("entity_id")
                    mapped = graph_to_local.get(gid) or (gid if gid in local_by_id else None)
                    if mapped:
                        local_members.append(mapped)
                if local_members:
                    cid = item["community_id"]
                    communities.append(NetworkCommunity(
                        community_id=cid,
                        label=f"Cluster {cid}",
                        size=len(local_members),
                        entity_ids=local_members,
                        case_ids=item.get("case_ids", [case_id]),
                        summary=item.get("summary", ""),
                    ))
            if communities or not entities:
                return CaseCommunitiesResponse(
                    case_id=case_id,
                    communities=communities,
                    method=remote.get("method", "greedy_modularity"),
                    total_communities=len(communities),
                )

        return (await self._local_network_analytics(case_id, limit=50))[1]

    async def get_case_influencers(self, case_id: str, limit: int = 10) -> CaseInfluencersResponse:
        remote = await self._request("GET", f"/influencers/{case_id}", params={"limit": limit})
        entities, _ = await self._ent_repo.list_by_case(case_id, limit=500)
        if remote is not None and not remote.get("influencers") and entities and settings.DATA_BACKEND == "postgres":
            await self._sync_case_to_graph(case_id, entities)
            remote = await self._request("GET", f"/influencers/{case_id}", params={"limit": limit})
        local_by_id = {entity.id: entity for entity in entities}
        graph_to_local = {self._graph_entity_id(entity): entity.id for entity in entities}

        if remote is not None:
            influencers = []
            for item in remote.get("influencers", []):
                gid = item.get("entity_id")
                mapped = graph_to_local.get(gid) or (gid if gid in local_by_id else None)
                if not mapped:
                    continue
                ent = local_by_id[mapped]
                influencers.append(InfluentialPerson(
                    rank=len(influencers) + 1,
                    entity_id=ent.id,
                    name=ent.name,
                    entity_type=ent.entity_type.value,
                    centrality=CentralityMetrics(**item["centrality"]),
                    combined_score=float(item.get("combined_score", 0.0)),
                    community_id=item.get("community_id"),
                    community_label=item.get("community_label"),
                    linked_cases_count=int(item.get("linked_cases_count", 1)),
                    bridge_clusters_count=int(item.get("bridge_clusters_count", 0)),
                    explanation=item.get("explanation", ""),
                    disposition="INVESTIGATIVE_LEAD_NOT_FACT",
                ))
            if influencers or not entities:
                comm_resp = await self.get_case_communities(case_id)
                return CaseInfluencersResponse(
                    case_id=case_id,
                    influencers=influencers[:limit],
                    communities=comm_resp.communities,
                    method=remote.get("method", "greedy_modularity+weighted_centrality"),
                )

        influencers_resp, _ = await self._local_network_analytics(case_id, limit=limit)
        return influencers_resp

    async def _local_network_analytics(
        self, case_id: str, limit: int = 10,
    ) -> tuple[CaseInfluencersResponse, CaseCommunitiesResponse]:
        """Deterministic in-process fallback when graph-service is offline."""
        entities, _ = await self._ent_repo.list_by_case(case_id, limit=500)
        relationships, _ = await self._rel_repo.list_by_case(case_id, limit=500)
        if not entities:
            return (
                CaseInfluencersResponse(case_id=case_id),
                CaseCommunitiesResponse(case_id=case_id),
            )

        adj: dict[str, set[str]] = {e.id: set() for e in entities}
        for rel in relationships:
            if rel.source_entity_id in adj and rel.target_entity_id in adj and rel.source_entity_id != rel.target_entity_id:
                adj[rel.source_entity_id].add(rel.target_entity_id)
                adj[rel.target_entity_id].add(rel.source_entity_id)

        nodes = sorted(adj.keys())
        n = len(nodes)
        deg = {u: len(adj[u]) / max(1, n - 1) for u in nodes}

        # Brandes betweenness centrality (unweighted undirected)
        btw = {u: 0.0 for u in nodes}
        for s in nodes:
            stack: list[str] = []
            pred: dict[str, list[str]] = {w: [] for w in nodes}
            sigma = {w: 0.0 for w in nodes}
            sigma[s] = 1.0
            dist = {w: -1 for w in nodes}
            dist[s] = 0
            queue = deque([s])
            while queue:
                v = queue.popleft()
                stack.append(v)
                for w in sorted(adj[v]):
                    if dist[w] < 0:
                        queue.append(w)
                        dist[w] = dist[v] + 1
                    if dist[w] == dist[v] + 1:
                        sigma[w] += sigma[v]
                        pred[w].append(v)
            delta = {w: 0.0 for w in nodes}
            while stack:
                w = stack.pop()
                for v in pred[w]:
                    if sigma[w]:
                        delta[v] += (sigma[v] / sigma[w]) * (1.0 + delta[w])
                if w != s:
                    btw[w] += delta[w]
        norm_factor = 1.0 / ((n - 1) * (n - 2)) if n > 2 else 1.0
        btw = {u: round(val * norm_factor, 6) for u, val in btw.items()}

        # Deterministic PageRank
        pr = {u: 1.0 / n for u in nodes}
        damping = 0.85
        for _ in range(50):
            nxt = {u: (1.0 - damping) / n for u in nodes}
            dangling = sum(pr[u] for u in nodes if not adj[u])
            for u in nodes:
                nxt[u] += damping * dangling / n
            for u in nodes:
                if adj[u]:
                    share = damping * pr[u] / len(adj[u])
                    for v in adj[u]:
                        nxt[v] += share
            pr = nxt

        # Deterministic community grouping (connected components + hub split if single dense component)
        seen: set[str] = set()
        raw_groups: list[list[str]] = []
        for u in nodes:
            if u in seen:
                continue
            comp: list[str] = []
            q = deque([u])
            seen.add(u)
            while q:
                cur = q.popleft()
                comp.append(cur)
                for v in sorted(adj[cur]):
                    if v not in seen:
                        seen.add(v)
                        q.append(v)
            raw_groups.append(sorted(comp))
        raw_groups.sort(key=lambda g: (-len(g), g[0]))

        communities: list[NetworkCommunity] = []
        node_to_comm: dict[str, int] = {}
        for idx, members in enumerate(raw_groups, start=1):
            for m in members:
                node_to_comm[m] = idx
            communities.append(NetworkCommunity(
                community_id=idx,
                label=f"Cluster {idx}",
                size=len(members),
                entity_ids=members,
                case_ids=[case_id],
                summary=f"Cluster {idx} with {len(members)} connected entity node(s).",
            ))

        # Cross-case counts if in-memory entity repo is available
        linked_cases_by_id: dict[str, int] = {}
        if hasattr(self._ent_repo, "_entities"):
            by_key: dict[tuple[str, str], set[str]] = {}
            for item in self._ent_repo._entities.values():
                k = (
                    item["entity_type"].value if hasattr(item["entity_type"], "value") else str(item["entity_type"]),
                    normalized_entity_value(
                        item["entity_type"].value if hasattr(item["entity_type"], "value") else str(item["entity_type"]),
                        item["name"],
                    ),
                )
                by_key.setdefault(k, set()).add(item["case_id"])
            for ent in entities:
                k = (ent.entity_type.value, normalized_entity_value(ent.entity_type.value, ent.name))
                linked_cases_by_id[ent.id] = len(by_key.get(k, {case_id}))

        max_deg = max(deg.values(), default=0.0) or 1.0
        max_btw = max(btw.values(), default=0.0) or 1.0
        max_pr = max(pr.values(), default=0.0) or 1.0

        ent_map = {e.id: e for e in entities}
        scored = []
        for eid in nodes:
            ent = ent_map[eid]
            d_val = round(deg[eid], 6)
            b_val = round(btw[eid], 6)
            p_val = round(pr[eid], 6)
            combined = round(
                0.35 * (d_val / max_deg if max_deg else 0.0)
                + 0.40 * (b_val / max_btw if max_btw else 0.0)
                + 0.25 * (p_val / max_pr if max_pr else 0.0),
                4,
            )
            linked_cnt = linked_cases_by_id.get(eid, 1)
            nbr_comms = {node_to_comm[v] for v in adj[eid]} | {node_to_comm[eid]}
            scored.append((combined, b_val, p_val, d_val, eid, ent, linked_cnt, len(nbr_comms)))

        scored.sort(key=lambda row: (-row[0], -row[1], -row[2], -row[3], row[4]))
        influencers: list[InfluentialPerson] = []
        for rank, (combined, b_val, p_val, d_val, eid, ent, linked_cnt, bridge_cnt) in enumerate(scored[:limit], start=1):
            reasons = []
            if bridge_cnt >= 2:
                reasons.append(f"bridges {bridge_cnt} clusters")
            if linked_cnt >= 2:
                reasons.append(f"links to {linked_cnt} cases")
            reasons.append(f"connects {len(adj[eid])} node(s)")
            comm_id = node_to_comm.get(eid)
            influencers.append(InfluentialPerson(
                rank=rank,
                entity_id=eid,
                name=ent.name,
                entity_type=ent.entity_type.value,
                centrality=CentralityMetrics(degree=d_val, betweenness=b_val, pagerank=p_val),
                combined_score=combined,
                community_id=comm_id,
                community_label=f"Cluster {comm_id}" if comm_id else None,
                linked_cases_count=linked_cnt,
                bridge_clusters_count=bridge_cnt,
                explanation=(
                    f"Ranks #{rank} in network influence: {', '.join(reasons)} "
                    f"(degree {d_val:.2f}, betweenness {b_val:.2f}, PageRank {p_val * 100:.1f}%). "
                    "Centrality measures network position, not involvement or guilt."
                ),
                disposition="INVESTIGATIVE_LEAD_NOT_FACT",
            ))
        return (
            CaseInfluencersResponse(
                case_id=case_id,
                influencers=influencers,
                communities=communities,
                method="local_network_fallback",
            ),
            CaseCommunitiesResponse(
                case_id=case_id,
                communities=communities,
                method="local_network_fallback",
                total_communities=len(communities),
            ),
        )

    async def get_shortest_path(
        self, source_entity_id: str, target_entity_id: str,
    ) -> ShortestPathResponse:
        source = await self._ent_repo.get_by_id(source_entity_id)
        target = await self._ent_repo.get_by_id(target_entity_id)
        if not source or not target:
            return ShortestPathResponse(
                source_entity_id=source_entity_id,
                target_entity_id=target_entity_id,
                path_found=False,
                message="Source or target entity not found.",
            )
        queue = deque([[source_entity_id]])
        visited = {source_entity_id}
        path: list[str] | None = None
        while queue:
            candidate = queue.popleft()
            current = candidate[-1]
            if current == target_entity_id:
                path = candidate
                break
            for relationship in await self._rel_repo.list_by_entity(current):
                neighbor = (
                    relationship.target_entity_id
                    if relationship.source_entity_id == current
                    else relationship.source_entity_id
                )
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append([*candidate, neighbor])
        if path is None:
            return ShortestPathResponse(
                source_entity_id=source_entity_id,
                target_entity_id=target_entity_id,
                path_found=False,
                message="No path exists between the selected entities.",
            )
        nodes = []
        edges = []
        for node_id in path:
            entity = await self._ent_repo.get_by_id(node_id)
            if entity:
                nodes.append(self._node(entity))
        for left, right in pairwise(path):
            for relationship in await self._rel_repo.list_by_entity(left):
                if {relationship.source_entity_id, relationship.target_entity_id} == {left, right}:
                    edges.append(self._edge(relationship))
                    break
        return ShortestPathResponse(
            source_entity_id=source_entity_id,
            target_entity_id=target_entity_id,
            path_found=True,
            hop_count=len(path) - 1,
            nodes=nodes,
            edges=edges,
            message=f"Shortest evidence path contains {len(path) - 1} hop(s).",
        )


graph_service_integration = IntegratedGraphService()

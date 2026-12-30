/**
 * CrimeLensAI — Network Analysis Page
 *
 * Dedicated interactive criminal network visualization & intelligence workspace.
 */

import { useState, useEffect, useRef, useCallback, useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";
import type { ConnectionAlert } from "../lib/contracts";
import { api, isPublicDemoSite } from "../lib/api";
import { demoGraphWaitNotice } from "../lib/demo-graph-wait";
import ForceGraph2D from "react-force-graph-2d";
import { useTheme } from "../contexts/ThemeContext";
import { InterfaceIcon } from "../components/InterfaceIcon";
import type {
  AnomalyAlert,
  CaseInsightsResponse,
  CaseRecord,
  InfluentialPerson,
  LinkCandidate,
  NetworkCommunity,
} from "../lib/contracts";

interface GraphNode {
  id: string;
  name: string;
  type: string;
  val: number;
  color: string;
  confidence?: number;
  status?: string;
  properties?: Record<string, any>;
  linkedCaseNames?: string[];
  centrality?: { degree: number; betweenness: number; pagerank: number };
  combinedScore?: number;
  communityId?: number | null;
  communityLabel?: string | null;
  x?: number;
  y?: number;
}

interface GraphLink {
  id?: string;
  source: string | any;
  target: string | any;
  label?: string;
  type?: string;
  confidence?: number;
}

interface GraphStatsData {
  total_nodes: number;
  total_edges: number;
  density: number;
  node_types_breakdown: Record<string, number>;
  relationship_types_breakdown: Record<string, number>;
  top_connected_entities: Array<{
    id?: string;
    entity_id?: string;
    name?: string;
    entity_name?: string;
    degree: number;
    type?: string;
    entity_type?: string;
  }>;
}

const TYPE_COLORS: Record<string, string> = {
  CASE: "#6366f1",
  PERSON: "#3b82f6",
  PHONE: "#10b981",
  PHONE_NUMBER: "#10b981",
  VEHICLE: "#f59e0b",
  UPI_ID: "#8b5cf6",
  LOCATION: "#ef4444",
  ORG: "#06b6d4",
  ORGANIZATION: "#06b6d4",
  BANK_ACCOUNT: "#14b8a6",
  IP_ADDRESS: "#f97316",
  EMAIL: "#ec4899",
  CRYPTO_WALLET: "#e11d48",
  SOCIAL_HANDLE: "#0ea5e9",
  CRIMINAL_RECORD: "#b45309",
  INTELLIGENCE_REPORT: "#7c3aed",
  OTHER: "#64748b",
};

const CLUSTER_COLORS = [
  "#2563eb",
  "#059669",
  "#d97706",
  "#7c3aed",
  "#dc2626",
  "#0891b2",
  "#db2777",
  "#4f46e5",
];

function clusterColor(communityId?: number | null): string {
  if (!communityId || communityId < 1) return "#64748b";
  return CLUSTER_COLORS[(communityId - 1) % CLUSTER_COLORS.length];
}

function formatEntityType(type: string): string {
  if (type === "PHONE_NUMBER") return "PHONE";
  if (type === "ORGANIZATION") return "ORG";
  return type.replace(/_/g, " ");
}

export function NetworkAnalysis() {
  const { theme } = useTheme();
  const [searchParams, setSearchParams] = useSearchParams();
  const requestedCaseId = searchParams.get("caseId") || "";
  const requestedHighlightId = searchParams.get("highlight") || "";

  const alertId = searchParams.get("alertId");
  const [focus, setFocus] = useState<ConnectionAlert | null>(null);
  const [focusError, setFocusError] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    setFocus(null);
    setFocusError(false);
    if (alertId) api.dashboard.anomalyFocus(alertId, controller.signal)
      .then(alert => { if (!controller.signal.aborted && alert.case_ids.includes(requestedCaseId)) setFocus(alert); })
      .catch(() => { if (!controller.signal.aborted) setFocusError(true); });
    return () => controller.abort();
  }, [alertId, requestedCaseId]);
  const focusedNodes = useMemo(() => new Set(focus?.entity_ids), [focus]);
  const focusedEdges = useMemo(() => new Set(focus?.edge_ids), [focus]);
  const [cases, setCases] = useState<CaseRecord[]>([]);
  const [selectedCaseId, setSelectedCaseId] = useState<string>(requestedCaseId);
  const [graphStatus, setGraphStatus] = useState<"loading" | "success" | "error" | "empty">("loading");
  const [graphData, setGraphData] = useState<{ nodes: GraphNode[]; links: GraphLink[] }>({ nodes: [], links: [] });
  const [graphStats, setGraphStats] = useState<GraphStatsData | null>(null);
  const [insights, setInsights] = useState<CaseInsightsResponse | null>(null);
  const [insightsStatus, setInsightsStatus] = useState<"loading" | "success" | "unavailable">("loading");
  const [keyPlayers, setKeyPlayers] = useState<InfluentialPerson[]>([]);
  const [communities, setCommunities] = useState<NetworkCommunity[]>([]);
  const [caseAnomalies, setCaseAnomalies] = useState<AnomalyAlert[]>([]);
  const [colorByCommunity, setColorByCommunity] = useState(false);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [typeFilter, setTypeFilter] = useState<string>("ALL");
  const [actionProcessing, setActionProcessing] = useState(false);
  const [actionFeedback, setActionFeedback] = useState<{ type: "success" | "error"; message: string } | null>(null);

  const containerRef = useRef<HTMLDivElement>(null);
  const graphRef = useRef<any>(null);
  const [dimensions, setDimensions] = useState({ width: 0, height: 600 });

  useEffect(() => {
    let active = true;
    const loadCases = async () => {
      try {
        const casesRes = await api.cases.metadata(0, 100);
        if (!active) return;
        const items = [...(casesRes?.items || [])];
        if (requestedCaseId && !items.some(c => c.id === requestedCaseId)) {
          const requested = await api.cases.get(encodeURIComponent(requestedCaseId));
          if (!active) return;
          items.push(requested);
        }
        setCases(items);

        if (items.length > 0) {
          if (requestedCaseId && items.some(c => c.id === requestedCaseId)) {
            setSelectedCaseId(requestedCaseId);
          } else if (items.some(c => c.id === "DEMO-FIR-001")) {
            setSelectedCaseId("DEMO-FIR-001");
          } else {
            setSelectedCaseId(items[0].id);
          }
        }
      } catch (err) {
        if (!active) return;
        console.error("Failed to load cases list:", err);
      }
    };
    loadCases();
    return () => { active = false; };
  }, [requestedCaseId]);

  const fetchGraphData = useCallback(async (caseIdToLoad?: string) => {
    const caseId = caseIdToLoad || selectedCaseId;
    if (!caseId) return;

    setGraphStatus("loading");
    setInsightsStatus("loading");
    setSelectedNode(null);
    setActionFeedback(null);

    try {
      const [graphRes, linkageRes, insightsRes, influencersRes, anomaliesRes] = await Promise.allSettled([
        api.graph.getCaseGraph(caseId),
        api.graph.getCaseLinkage(caseId),
        api.graph.getCaseInsights(caseId),
        api.graph.getCaseInfluencers(caseId, 10),
        api.graph.getCaseAnomalies(caseId),
      ]);

      if (graphRes.status === "rejected") {
        throw graphRes.reason;
      }

      const rawGraph: any = graphRes.value;
      const linkage: any = linkageRes.status === "fulfilled" ? linkageRes.value : null;
      const caseInsights = insightsRes.status === "fulfilled" ? insightsRes.value : null;
      const influencersData = influencersRes.status === "fulfilled" ? influencersRes.value : null;
      const anomaliesData = anomaliesRes.status === "fulfilled" ? anomaliesRes.value : null;
      setCaseAnomalies(anomaliesData?.anomalies || []);

      setInsights(caseInsights);
      setInsightsStatus(caseInsights || influencersData ? "success" : "unavailable");

      const rankedPlayers: InfluentialPerson[] =
        influencersData?.influencers?.length
          ? influencersData.influencers
          : (caseInsights?.influential_people || []);
      setKeyPlayers(rankedPlayers);

      const caseCommunities: NetworkCommunity[] =
        influencersData?.communities?.length
          ? influencersData.communities
          : (caseInsights?.communities || []);
      setCommunities(caseCommunities);

      const communityByEntityId = new Map<string, { id: number; label: string }>();
      caseCommunities.forEach(comm => {
        comm.entity_ids.forEach(eid => {
          communityByEntityId.set(eid, { id: comm.community_id, label: comm.label });
        });
      });

      const influenceByEntityId = new Map<string, InfluentialPerson>();
      rankedPlayers.forEach(person => {
        influenceByEntityId.set(person.entity_id, person);
        if (person.community_id && !communityByEntityId.has(person.entity_id)) {
          communityByEntityId.set(person.entity_id, {
            id: person.community_id,
            label: person.community_label || `Cluster ${person.community_id}`,
          });
        }
      });

      const entityLinkedCasesMap: Record<string, string[]> = {};
      if (linkage?.linked_cases) {
        linkage.linked_cases.forEach((lc: any) => {
          const matchedCase = cases.find(c => c.id === lc.case_id);
          const caseLabel = matchedCase?.case_number
            ? `[${matchedCase.case_number}] ${matchedCase.title}`
            : (matchedCase?.title || lc.case_id);
          (lc.shared_entities || []).forEach((se: any) => {
            const val = String(se.value || "").trim().toLowerCase();
            if (val) {
              if (!entityLinkedCasesMap[val]) entityLinkedCasesMap[val] = [];
              entityLinkedCasesMap[val].push(`${caseLabel} (${Math.round((lc.link_strength || 0) * 100)}% match)`);
            }
          });
        });
      }

      const rawNodes = rawGraph.nodes || [];
      const rawEdges = rawGraph.edges || [];

      if (rawNodes.length === 0) {
        setGraphStatus("empty");
        setGraphData({ nodes: [], links: [] });
        setGraphStats(null);
        return;
      }

      const nodes: GraphNode[] = rawNodes.map((n: any) => {
        const valStr = String(n.label || "").trim().toLowerCase();
        const linkedCases = entityLinkedCasesMap[valStr] || [];
        const player = influenceByEntityId.get(n.id);
        const centrality = player?.centrality;
        const centralityScore = player?.combined_score !== undefined && player.combined_score > 0
          ? player.combined_score
          : centrality
            ? Math.max(centrality.degree, centrality.betweenness, centrality.pagerank)
            : null;
        const comm = communityByEntityId.get(n.id);
        return {
          id: n.id,
          name: n.label,
          type: n.type,
          val: n.type === "CASE"
            ? 8
            : centralityScore !== null
              ? 5 + Math.min(1, Math.max(0, centralityScore)) * 9
              : (linkedCases.length > 0 ? 6 : 4),
          color: TYPE_COLORS[n.type] || TYPE_COLORS["OTHER"] || "#94a3b8",
          confidence: n.confidence_score,
          status: n.properties?.status || n.properties?.review_status || "PENDING",
          properties: n.properties || {},
          linkedCaseNames: linkedCases,
          centrality,
          combinedScore: player?.combined_score,
          communityId: comm?.id ?? null,
          communityLabel: comm?.label ?? null,
        };
      });

      const links: GraphLink[] = rawEdges.map((e: any) => ({
        id: e.id,
        source: e.source,
        target: e.target,
        label: e.label || e.type || "",
        type: e.type || "",
        confidence: e.confidence_score,
      }));

      if (links.length === 0 && nodes.length > 0) {
        const currCase = cases.find(c => c.id === caseId);
        const caseNodeId = `hub-${caseId}`;
        const caseNode: GraphNode = {
          id: caseNodeId,
          name: currCase?.case_number ? `[${currCase.case_number}] ${currCase.title}` : (currCase?.title || caseId),
          type: "CASE",
          val: 8,
          color: TYPE_COLORS["CASE"],
          confidence: 1.0,
          status: "CONFIRMED",
          properties: { case_id: caseId },
          linkedCaseNames: ["Self"],
        };
        nodes.unshift(caseNode);
        nodes.forEach(n => {
          if (n.id !== caseNodeId) {
            links.push({
              id: `edge-hub-${n.id}`,
              source: caseNodeId,
              target: n.id,
              label: "BELONGS_TO",
              type: "BELONGS_TO",
              confidence: 1.0,
            });
          }
        });
      }

      setGraphData({ nodes, links });
      setGraphStats(rawGraph.stats || null);
      setGraphStatus("success");

      if (requestedHighlightId) {
        const match = nodes.find(node => node.id === requestedHighlightId);
        if (match) setSelectedNode(match);
      }

      setTimeout(() => {
        if (graphRef.current) {
          graphRef.current.zoomToFit(400, 50);
        }
      }, 500);
    } catch (error) {
      console.error("Failed to fetch graph data:", error);
      setInsights(null);
      setKeyPlayers([]);
      setCommunities([]);
      setInsightsStatus("unavailable");
      setGraphStatus("error");
    }
  }, [selectedCaseId, cases, requestedHighlightId]);

  useEffect(() => {
    if (selectedCaseId) {
      fetchGraphData(selectedCaseId);
    }
  }, [selectedCaseId, fetchGraphData]);

  useEffect(() => {
    if (!containerRef.current) return;
    const observer = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const { width, height } = entry.contentRect;
        if (width > 0 && height > 0) {
          setDimensions({
            width: Math.floor(width),
            height: Math.max(Math.floor(height), 550),
          });
        }
      }
    });
    observer.observe(containerRef.current);
    return () => observer.disconnect();
  }, []);

  const focusNode = useCallback((node: GraphNode) => {
    setSelectedNode(node);
    setActionFeedback(null);
    if (graphRef.current && typeof node.x === "number" && typeof node.y === "number") {
      graphRef.current.centerAt(node.x, node.y, 400);
    }
  }, []);

  const handleEntityAction = async (action: "confirm" | "reject") => {
    if (!selectedNode || selectedNode.type === "CASE") return;
    setActionProcessing(true);
    setActionFeedback(null);
    try {
      if (action === "confirm") {
        await api.entities.confirm(selectedNode.id);
        const newStatus = "CONFIRMED";
        setSelectedNode(prev => prev ? { ...prev, status: newStatus } : null);
        setGraphData(prev => ({
          ...prev,
          nodes: prev.nodes.map(n => n.id === selectedNode.id ? { ...n, status: newStatus } : n)
        }));
        setActionFeedback({ type: "success", message: "Entity confirmed as verified investigative evidence." });
      } else {
        await api.entities.reject(selectedNode.id);
        const newStatus = "REJECTED";
        setSelectedNode(prev => prev ? { ...prev, status: newStatus } : null);
        setGraphData(prev => ({
          ...prev,
          nodes: prev.nodes.map(n => n.id === selectedNode.id ? { ...n, status: newStatus } : n)
        }));
        setActionFeedback({ type: "success", message: "Entity rejected and marked as false positive." });
      }
    } catch (error: any) {
      console.error(error);
      const msg = error?.message || `Unable to ${action} entity.`;
      setActionFeedback({ type: "error", message: msg });
    } finally {
      setActionProcessing(false);
    }
  };

  const displayedGraphData = useMemo(() => {
    if (typeFilter === "ALL") return graphData;
    const filteredNodes = graphData.nodes.filter(n => n.type === typeFilter || n.type === "CASE");
    const allowedNodeIds = new Set(filteredNodes.map(n => n.id));
    const filteredLinks = graphData.links.filter(l => {
      const srcId = typeof l.source === "object" ? l.source.id : l.source;
      const tgtId = typeof l.target === "object" ? l.target.id : l.target;
      return allowedNodeIds.has(srcId) && allowedNodeIds.has(tgtId);
    });
    return { nodes: filteredNodes, links: filteredLinks };
  }, [graphData, typeFilter]);

  const availableTypes = useMemo(() => {
    const counts: Record<string, number> = {};
    graphData.nodes.forEach(n => {
      if (n.type !== "CASE") {
        counts[n.type] = (counts[n.type] || 0) + 1;
      }
    });
    return counts;
  }, [graphData.nodes]);

  const selectedNeighbors = useMemo(() => {
    if (!selectedNode) return [];
    const neighbors: Array<{ node: GraphNode; edgeLabel: string }> = [];
    const nodeId = selectedNode.id;

    graphData.links.forEach(link => {
      const srcId = typeof link.source === "object" ? link.source.id : link.source;
      const tgtId = typeof link.target === "object" ? link.target.id : link.target;

      if (srcId === nodeId) {
        const targetNode = graphData.nodes.find(n => n.id === tgtId);
        if (targetNode) neighbors.push({ node: targetNode, edgeLabel: link.label || "CONNECTED" });
      } else if (tgtId === nodeId) {
        const sourceNode = graphData.nodes.find(n => n.id === srcId);
        if (sourceNode) neighbors.push({ node: sourceNode, edgeLabel: link.label || "CONNECTED" });
      }
    });
    return neighbors;
  }, [selectedNode, graphData]);

  const insightCards = useMemo(() => {
    if (!insights) return [];
    const patterns = insights.patterns.map(pattern => ({
      key: `pattern-${pattern.pattern_type}-${pattern.case_ids.join("-")}-${pattern.supporting_entity_ids.join("-")}`,
      title: formatEntityType(pattern.pattern_type),
      explanation: pattern.explanation,
      confidence: pattern.confidence,
      disposition: pattern.disposition,
      kind: "Suspicious pattern",
    }));
    const candidates = (insights.link_candidates || []).map((candidate: LinkCandidate) => ({
      key: `candidate-${candidate.source_entity_id}-${candidate.target_entity_id}`,
      title: `${candidate.source_name || candidate.source_entity_id} · ${candidate.target_name || candidate.target_entity_id}`,
      explanation: candidate.explanation,
      confidence: candidate.confidence,
      disposition: candidate.disposition,
      kind: "Link candidate",
    }));
    return [...patterns, ...candidates];
  }, [insights]);

  const handleZoomIn = () => {
    if (graphRef.current) graphRef.current.zoom(graphRef.current.zoom() * 1.4, 400);
  };
  const handleZoomOut = () => {
    if (graphRef.current) graphRef.current.zoom(graphRef.current.zoom() / 1.4, 400);
  };
  const handleResetView = () => {
    if (graphRef.current) graphRef.current.zoomToFit(400, 50);
  };

  const anomalousNodeIds = useMemo(() => {
    const ids = new Set<string>();
    caseAnomalies.forEach(a => a.entity_ids.forEach(id => ids.add(id)));
    return ids;
  }, [caseAnomalies]);

  const anomalousEdgeIds = useMemo(() => {
    const ids = new Set<string>();
    caseAnomalies.forEach(a => a.edge_ids.forEach(id => ids.add(id)));
    return ids;
  }, [caseAnomalies]);

  const resolveNodeColor = useCallback((node: GraphNode) => {
    if (colorByCommunity && node.communityId) {
      return clusterColor(node.communityId);
    }
    return node.color || "#94a3b8";
  }, [colorByCommunity]);

  const drawNode = useCallback((node: any, ctx: CanvasRenderingContext2D, globalScale: number) => {
    const label = node.name || node.id || "Entity";
    const radius = Math.max((node.val || 4) * 0.9, 3);
    const isSelected = selectedNode?.id === node.id || focusedNodes.has(node.id);
    const isAnomalous = anomalousNodeIds.has(node.id);
    const isDark = theme === "dark";
    const fillColor = resolveNodeColor(node);

    ctx.beginPath();
    ctx.arc(node.x, node.y, radius, 0, 2 * Math.PI, false);
    ctx.fillStyle = fillColor;
    ctx.fill();

    if (isAnomalous) {
      ctx.beginPath();
      ctx.arc(node.x, node.y, radius + (3 / globalScale), 0, 2 * Math.PI, false);
      ctx.strokeStyle = "#f59e0b";
      ctx.lineWidth = 2.5 / globalScale;
      ctx.stroke();
    }

    if (isSelected) {
      ctx.lineWidth = 3 / globalScale;
      ctx.strokeStyle = "#ffffff";
      ctx.stroke();

      ctx.beginPath();
      ctx.arc(node.x, node.y, radius + (4 / globalScale), 0, 2 * Math.PI, false);
      ctx.strokeStyle = focusedNodes.has(node.id) ? "#f59e0b" : fillColor;
      ctx.lineWidth = 2 / globalScale;
      ctx.stroke();
    } else if (!isAnomalous) {
      ctx.lineWidth = 1.5 / globalScale;
      ctx.strokeStyle = isDark ? "#0f172a" : "#ffffff";
      ctx.stroke();
    }

    const fontSize = Math.max(10 / globalScale, 2.5);
    ctx.font = `500 ${fontSize}px system-ui, -apple-system, sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "top";

    const textWidth = ctx.measureText(label).width;
    const paddingX = 4 / globalScale;
    const paddingY = 2 / globalScale;
    const pillHeight = fontSize + (paddingY * 2);
    const pillWidth = textWidth + (paddingX * 2);
    const pillY = node.y + radius + (3 / globalScale);

    ctx.fillStyle = isDark ? "rgba(15, 23, 42, 0.88)" : "rgba(255, 255, 255, 0.94)";
    ctx.strokeStyle = isDark ? "rgba(51, 65, 85, 0.8)" : "rgba(203, 213, 225, 0.8)";
    ctx.lineWidth = 0.8 / globalScale;
    ctx.beginPath();
    ctx.roundRect(node.x - pillWidth / 2, pillY, pillWidth, pillHeight, 3 / globalScale);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = isDark ? "#f8fafc" : "#0f172a";
    ctx.fillText(label, node.x, pillY + paddingY);
  }, [selectedNode, theme, resolveNodeColor, anomalousNodeIds, focusedNodes]);

  const paintPointerArea = useCallback((node: any, color: string, ctx: CanvasRenderingContext2D) => {
    const radius = Math.max((node.val || 4) * 0.9, 3) + 4;
    ctx.beginPath();
    ctx.arc(node.x, node.y, radius, 0, 2 * Math.PI, false);
    ctx.fillStyle = color;
    ctx.fill();
  }, []);

  const drawLink = useCallback((link: any, ctx: CanvasRenderingContext2D, globalScale: number) => {
    if (globalScale < 1.1 || !link.label) return;
    const start = link.source;
    const end = link.target;
    if (!start || !end || typeof start.x !== "number" || typeof end.x !== "number") return;

    const textPos = {
      x: start.x + (end.x - start.x) * 0.5,
      y: start.y + (end.y - start.y) * 0.5,
    };
    const fontSize = Math.max(8 / globalScale, 2);
    ctx.font = `${fontSize}px system-ui, -apple-system, sans-serif`;
    ctx.fillStyle = theme === "dark" ? "#94a3b8" : "#64748b";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(String(link.label).replace(/_/g, " "), textPos.x, textPos.y);
  }, [theme]);

  const selectedCase = cases.find(c => c.id === selectedCaseId);

  return (
    <div className="flex flex-col min-h-[calc(100vh-130px)] lg:h-[calc(100vh-130px)] space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-4 z-10 shrink-0">
        <div>
          <div className="flex items-center gap-2">
            <span className="text-primary-600 dark:text-primary-400">
              <InterfaceIcon name="network" size={24} />
            </span>
            <h1 className="text-2xl font-bold text-surface-900 dark:text-white">
              Network Analysis
            </h1>
            {focusError && <p role="alert">Alert evidence could not be loaded.</p>}
            {focus && <p role="status" className="text-sm text-amber-600">{focus.title} · INVESTIGATIVE_LEAD_NOT_FACT · Linked nodes: {graphData.nodes.filter(node => focusedNodes.has(node.id)).length} · Evidence edges: {graphData.links.filter(link => link.id && focusedEdges.has(link.id)).length}. Human verification required.</p>}
          </div>
          <p className="text-xs text-surface-600 dark:text-surface-300 mt-0.5">
            {selectedCase
              ? `Investigation: ${selectedCase.case_number ? `[${selectedCase.case_number}] ` : ""}${selectedCase.title}`
              : "Criminal network graph, entity relationships & cross-case linkage intelligence"}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-4 bg-white dark:bg-surface-900 border border-surface-200 dark:border-surface-800 rounded-lg px-3 py-1.5 text-xs shadow-sm">
            <div>
              <span className="text-surface-500 block text-[10px] uppercase font-semibold">Nodes</span>
              <span className="font-bold text-surface-900 dark:text-white">{graphData.nodes.length}</span>
            </div>
            <div className="border-l border-surface-200 dark:border-surface-700 pl-3">
              <span className="text-surface-500 block text-[10px] uppercase font-semibold">Edges</span>
              <span className="font-bold text-surface-900 dark:text-white">{graphData.links.length}</span>
            </div>
            <div className="border-l border-surface-200 dark:border-surface-700 pl-3">
              <span className="text-surface-500 block text-[10px] uppercase font-semibold">Density</span>
              <span className="font-bold text-surface-900 dark:text-white">
                {graphStats ? `${(graphStats.density * 100).toFixed(1)}%` : "—"}
              </span>
            </div>
            {keyPlayers[0] ? (
              <div className="border-l border-surface-200 dark:border-surface-700 pl-3 max-w-[160px] truncate">
                <span className="text-surface-500 block text-[10px] uppercase font-semibold">Top Influencer</span>
                <span className="font-bold text-primary-600 dark:text-primary-400 truncate block" title={keyPlayers[0].name}>
                  {keyPlayers[0].name}
                </span>
              </div>
            ) : graphStats?.top_connected_entities?.[0] && (
              <div className="border-l border-surface-200 dark:border-surface-700 pl-3 max-w-[140px] truncate">
                <span className="text-surface-500 block text-[10px] uppercase font-semibold">Top Hub</span>
                <span className="font-bold text-primary-600 dark:text-primary-400 truncate block">
                  {graphStats.top_connected_entities[0].name || graphStats.top_connected_entities[0].entity_name || "Top connected entity"}
                </span>
              </div>
            )}
          </div>

          <Link
            to="/dashboard"
            className="px-3.5 py-1.5 bg-white dark:bg-surface-800 border border-surface-200 dark:border-surface-700 text-surface-700 dark:text-surface-200 hover:bg-surface-50 dark:hover:bg-surface-700 rounded-lg text-xs font-medium transition-colors shadow-sm"
          >
            ← Dashboard
          </Link>
        </div>
      </header>

      <div className="flex-1 grid grid-cols-1 lg:grid-cols-4 gap-4 min-h-0 z-10 pb-2">
        <div className="lg:col-span-3 bg-white dark:bg-surface-900 border border-surface-200 dark:border-surface-800 rounded-xl p-4 shadow-sm flex flex-col lg:h-full relative min-h-[620px] lg:min-h-0">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-3 shrink-0">
            <div className="flex items-center gap-2">
              <label htmlFor="case-select" className="text-xs font-semibold text-surface-500 uppercase tracking-wider">
                Case:
              </label>
              <select
                id="case-select"
                value={selectedCaseId}
                onChange={(e) => {
                  const newId = e.target.value;
                  setSelectedCaseId(newId);
                  setSearchParams({ caseId: newId });
                }}
                className="px-3 py-1.5 bg-surface-50 dark:bg-surface-800 border border-surface-200 dark:border-surface-700 rounded-lg text-xs font-medium text-surface-900 dark:text-white max-w-[280px] sm:max-w-[360px] truncate focus:outline-none focus:ring-1 focus:ring-primary-500"
              >
                <option value="" disabled>Select an Investigation Case</option>
                {cases.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.case_number ? `[${c.case_number}] ${c.title}` : c.title || c.id}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              <button
                type="button"
                onClick={() => setTypeFilter("ALL")}
                className={`px-2 py-0.5 rounded text-[11px] font-medium transition-colors ${
                  typeFilter === "ALL"
                    ? "bg-surface-900 text-white dark:bg-white dark:text-surface-900"
                    : "bg-surface-100 dark:bg-surface-800 text-surface-600 dark:text-surface-300 hover:bg-surface-200"
                }`}
              >
                All ({graphData.nodes.length})
              </button>
              {Object.entries(availableTypes).map(([type, count]) => {
                const color = TYPE_COLORS[type] || "#64748b";
                const isSelected = typeFilter === type;
                return (
                  <button
                    key={type}
                    type="button"
                    onClick={() => setTypeFilter(type)}
                    className={`flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-medium border transition-colors ${
                      isSelected
                        ? "border-primary-500 bg-primary-50 dark:bg-primary-950/50 text-primary-700 dark:text-primary-300"
                        : "border-transparent bg-surface-100 dark:bg-surface-800 text-surface-600 dark:text-surface-300 hover:bg-surface-200"
                    }`}
                  >
                    <span className="w-2 h-2 rounded-full shrink-0" style={{ backgroundColor: color }} />
                    <span>{formatEntityType(type)}</span>
                    <span className="text-[9px] opacity-70">({count})</span>
                  </button>
                );
              })}
            </div>

            <div className="flex flex-wrap items-center gap-1.5 ml-auto">
              <button
                type="button"
                aria-pressed={colorByCommunity}
                onClick={() => setColorByCommunity(prev => !prev)}
                className={`px-2.5 py-1 rounded text-xs font-medium border transition-colors ${
                  colorByCommunity
                    ? "border-primary-600 bg-primary-600 text-white"
                    : "border-surface-200 dark:border-surface-700 bg-surface-100 dark:bg-surface-800 text-surface-700 dark:text-surface-200 hover:bg-surface-200"
                }`}
              >
                {colorByCommunity ? "Community colours: ON" : "Color by community"}
              </button>
              <button onClick={handleZoomIn} className="p-1.5 bg-surface-100 dark:bg-surface-800 text-surface-700 dark:text-surface-200 rounded hover:bg-surface-200 dark:hover:bg-surface-700 transition-colors text-xs font-bold" title="Zoom In">＋</button>
              <button onClick={handleZoomOut} className="p-1.5 bg-surface-100 dark:bg-surface-800 text-surface-700 dark:text-surface-200 rounded hover:bg-surface-200 dark:hover:bg-surface-700 transition-colors text-xs font-bold" title="Zoom Out">－</button>
              <button onClick={handleResetView} className="px-2 py-1 bg-surface-100 dark:bg-surface-800 text-surface-700 dark:text-surface-200 rounded hover:bg-surface-200 dark:hover:bg-surface-700 transition-colors text-xs font-medium" title="Center Network">Fit</button>
              <button
                onClick={() => fetchGraphData(selectedCaseId)}
                className="px-2.5 py-1 bg-primary-50 hover:bg-primary-100 text-primary-700 dark:bg-primary-950/40 dark:hover:bg-primary-900/60 dark:text-primary-300 rounded text-xs font-medium transition-colors"
                title="Refresh Graph"
              >
                Refresh
              </button>
            </div>
          </div>

          {colorByCommunity && communities.length > 0 && (
            <div className="mb-2 flex flex-wrap items-center gap-2 rounded-lg border border-surface-200 dark:border-surface-700 bg-surface-50 dark:bg-surface-800/50 px-3 py-1.5 text-[11px]" aria-label="Community clusters">
              <span className="font-semibold uppercase tracking-wider text-surface-500 text-[10px]">
                Greedy modularity clusters:
              </span>
              {communities.map(comm => (
                <span key={comm.community_id} className="inline-flex items-center gap-1.5 rounded bg-white dark:bg-surface-900 border border-surface-200 dark:border-surface-700 px-2 py-0.5 font-medium">
                  <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: clusterColor(comm.community_id) }} />
                  <span>{comm.label} ({comm.size})</span>
                </span>
              ))}
            </div>
          )}

          <div
            ref={containerRef}
            className="flex-1 min-h-[550px] lg:min-h-0 border border-surface-200 dark:border-surface-800 rounded-lg overflow-hidden bg-surface-50/50 dark:bg-surface-950 relative transition-colors h-full w-full shadow-inner"
          >
            {graphStatus === "loading" && (
              <div role="status" className="absolute inset-0 z-20 flex flex-col items-center justify-center bg-white/85 px-4 text-center text-surface-600 backdrop-blur-xs dark:bg-surface-950/85 dark:text-surface-300">
                <span aria-hidden="true" className="mb-3 h-8 w-8 rounded-full border-3 border-primary-500 border-t-transparent motion-safe:animate-spin" />
                <p className="text-sm font-semibold">Building Knowledge Graph…</p>
                <p className="mt-2 max-w-sm text-sm">
                  {isPublicDemoSite(window.location.hostname)
                    ? demoGraphWaitNotice
                    : "Resolving entities, cross-case links, and associations."}
                </p>
              </div>
            )}

            {graphStatus === "error" && (
              <div className="absolute inset-0 flex flex-col items-center justify-center text-danger-600 dark:text-danger-400 z-20 bg-white dark:bg-surface-950 p-6 text-center">
                <p className="font-semibold text-sm">Unable to load case network topology.</p>
                <p className="text-xs text-surface-500 mt-1 mb-4">The graph query could not be completed for this case.</p>
                <button
                  onClick={() => fetchGraphData(selectedCaseId)}
                  className="px-4 py-2 bg-primary-600 text-white rounded-lg text-xs font-medium hover:bg-primary-700 transition-colors"
                >
                  Retry Analysis
                </button>
              </div>
            )}

            {graphStatus === "empty" && (
              <div className="absolute inset-0 flex flex-col items-center justify-center text-surface-500 dark:text-surface-400 z-20 bg-white dark:bg-surface-950 p-6 text-center">
                <p className="font-semibold text-sm text-surface-800 dark:text-surface-200">No entities extracted for this case.</p>
                <p className="text-xs text-surface-500 mt-1 max-w-sm">Upload FIR documents or CDR/transaction CSVs in Case Intake to populate the graph.</p>
              </div>
            )}

            {graphStatus === "success" && dimensions.width > 0 && dimensions.height > 0 && (
              <ForceGraph2D
                ref={graphRef}
                width={dimensions.width}
                height={dimensions.height}
                graphData={displayedGraphData}
                nodeCanvasObject={drawNode}
                nodePointerAreaPaint={paintPointerArea}
                onNodeClick={(node: any) => focusNode(node)}
                linkCanvasObjectMode={() => "after"}
                linkCanvasObject={drawLink}
                linkDirectionalArrowLength={6}
                linkDirectionalArrowRelPos={0.8}
                linkDirectionalArrowColor={() => theme === "dark" ? "#94a3b8" : "#64748b"}
                linkColor={(link: any) =>
                  focusedEdges.has(link.id) || anomalousEdgeIds.has(link.id)
                    ? "#f59e0b"
                    : theme === "dark" ? "#334155" : "#cbd5e1"
                }
                linkWidth={(link: any) => focusedEdges.has(link.id) ? 4 : anomalousEdgeIds.has(link.id) ? 3 : 1.5}
                backgroundColor={theme === "dark" ? "#020617" : "#f8fafc"}
                cooldownTicks={100}
              />
            )}
          </div>
        </div>

        <aside className="bg-white dark:bg-surface-900 border border-surface-200 dark:border-surface-800 rounded-xl p-5 shadow-sm flex flex-col h-full overflow-y-auto transition-colors min-h-0">
          <section aria-labelledby="key-players-heading" className="shrink-0 mb-5 pb-5 border-b border-surface-200 dark:border-surface-800 space-y-3">
            <div>
              <div className="flex items-center justify-between gap-2">
                <h2 id="key-players-heading" className="text-base font-bold text-surface-900 dark:text-white">
                  Key Players
                </h2>
                <span className="text-[9px] font-bold uppercase tracking-wide rounded-full bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300 px-2 py-0.5">
                  Leads, not facts
                </span>
              </div>
              <p className="text-[11px] leading-normal text-surface-500 dark:text-surface-400 mt-1">
                Ranked by combined degree, betweenness, and PageRank. Click a row to highlight the node.
              </p>
            </div>

            {insightsStatus === "loading" && (
              <div role="status" className="rounded-lg border border-surface-200 dark:border-surface-700 bg-surface-50 dark:bg-surface-800/50 p-3 text-xs text-surface-500">
                Loading key network players…
              </div>
            )}

            {insightsStatus === "unavailable" && (
              <div className="rounded-lg border border-surface-200 dark:border-surface-700 bg-surface-50 dark:bg-surface-800/50 p-3">
                <p className="text-xs font-semibold text-surface-700 dark:text-surface-200">Advanced analytics unavailable</p>
                <p className="text-[11px] leading-normal text-surface-500 dark:text-surface-400 mt-1">
                  The network graph remains available. Retry after the analytics service is connected.
                </p>
              </div>
            )}

            {insightsStatus === "success" && (
              <>
                {keyPlayers.length === 0 ? (
                  <p className="text-[11px] italic text-surface-500">No influential entities ranked for this case yet.</p>
                ) : (
                  <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                    {keyPlayers.map((person, index) => {
                      const matchingNode = graphData.nodes.find(node => node.id === person.entity_id);
                      const isActive = selectedNode?.id === person.entity_id;
                      const scorePct = Math.round((person.combined_score ?? person.centrality.pagerank) * 100);
                      return (
                        <button
                          key={person.entity_id}
                          type="button"
                          disabled={!matchingNode}
                          onClick={() => matchingNode && focusNode(matchingNode)}
                          className={`w-full text-left rounded-lg border p-2.5 transition-colors disabled:cursor-default ${
                            isActive
                              ? "border-primary-600 bg-primary-100/70 dark:bg-primary-950/50"
                              : "border-primary-200 dark:border-primary-900 bg-primary-50/60 dark:bg-primary-950/20 enabled:hover:border-primary-400"
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="min-w-0">
                              <div className="flex items-center gap-1.5 flex-wrap">
                                <span className="text-[9px] font-bold uppercase tracking-wider text-primary-700 dark:text-primary-300">
                                  #{person.rank ?? index + 1}
                                </span>
                                <span className="text-[9px] font-semibold uppercase px-1.5 py-0.2 rounded bg-surface-200 dark:bg-surface-700 text-surface-700 dark:text-surface-200">
                                  {formatEntityType(person.entity_type)}
                                </span>
                                {person.community_label && (
                                  <span
                                    className="text-[9px] font-semibold px-1.5 py-0.2 rounded text-white"
                                    style={{ backgroundColor: clusterColor(person.community_id) }}
                                  >
                                    {person.community_label}
                                  </span>
                                )}
                              </div>
                              <p className="text-xs font-semibold text-surface-900 dark:text-white truncate mt-1">{person.name}</p>
                            </div>
                            <span className="text-[10px] font-bold text-primary-700 dark:text-primary-300 shrink-0">
                              {scorePct}%
                            </span>
                          </div>
                          <p className="text-[10px] leading-normal text-surface-600 dark:text-surface-300 mt-1">{person.explanation}</p>
                        </button>
                      );
                    })}
                  </div>
                )}

                {caseAnomalies.length > 0 && (
                  <div className="space-y-2 pt-2">
                    <h3 className="text-[10px] font-bold uppercase tracking-wider text-surface-500">
                      Detected Anomalies ({caseAnomalies.length})
                    </h3>
                    {caseAnomalies.slice(0, 8).map(anom => {
                      const targetNode = graphData.nodes.find(n => anom.entity_ids.includes(n.id));
                      return (
                        <button
                          key={anom.id}
                          type="button"
                          onClick={() => targetNode && focusNode(targetNode)}
                          className="w-full text-left rounded-lg border border-red-200 dark:border-red-900 bg-red-50/50 dark:bg-red-950/20 p-2.5 hover:border-red-400 transition-colors"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-[9px] font-bold uppercase tracking-wider text-red-700 dark:text-red-300">
                              {anom.severity} · {anom.category}
                            </span>
                            {typeof anom.ml_outlier_score === "number" && (
                              <span className="text-[9px] text-surface-500">IF {anom.ml_outlier_score.toFixed(2)}</span>
                            )}
                          </div>
                          <p className="text-xs font-semibold text-surface-900 dark:text-white mt-0.5">{anom.title}</p>
                          <p className="text-[10px] text-surface-700 dark:text-surface-300 mt-1">{anom.reason}</p>
                        </button>
                      );
                    })}
                  </div>
                )}

                {insights && (
                  <div className="space-y-2 pt-2">
                    <h3 className="text-[10px] font-bold uppercase tracking-wider text-surface-500">
                      Patterns & link candidates ({insightCards.length})
                    </h3>
                    {insightCards.length === 0 ? (
                      <p className="text-[11px] italic text-surface-500">No suspicious patterns or link candidates currently meet review thresholds.</p>
                    ) : (
                      insightCards.map(card => (
                        <article key={card.key} className="rounded-lg border border-amber-200 dark:border-amber-900 bg-amber-50/60 dark:bg-amber-950/20 p-2.5">
                          <div className="flex items-start justify-between gap-2">
                            <div>
                              <span className="text-[9px] font-bold uppercase tracking-wider text-amber-700 dark:text-amber-400">{card.kind}</span>
                              <h4 className="text-xs font-semibold text-surface-900 dark:text-white">{card.title}</h4>
                            </div>
                            <span className="text-[10px] font-semibold text-amber-800 dark:text-amber-300">{Math.round(card.confidence * 100)} score</span>
                          </div>
                          <p className="text-[10px] leading-normal text-surface-700 dark:text-surface-300 mt-1.5">{card.explanation}</p>
                          <p className="text-[9px] font-bold uppercase tracking-wide text-amber-800 dark:text-amber-300 mt-2">
                            {card.disposition.replace(/_/g, " ")}
                          </p>
                        </article>
                      ))
                    )}
                  </div>
                )}
              </>
            )}
          </section>

          <div className="flex items-center justify-between mb-3 shrink-0">
            <h2 className="text-base font-bold text-surface-900 dark:text-white">
              Entity Dossier
            </h2>
            {selectedNode && (
              <button
                onClick={() => setSelectedNode(null)}
                className="text-xs text-surface-500 hover:text-surface-700 dark:hover:text-surface-300"
              >
                Clear
              </button>
            )}
          </div>

          {!selectedNode ? (
            <div className="flex-1 flex flex-col items-center justify-center text-surface-500 dark:text-surface-400 border border-dashed border-surface-300 dark:border-surface-700 rounded-lg p-6 text-center">
              <p className="text-xs font-medium text-surface-700 dark:text-surface-300">No Entity Selected</p>
              <p className="text-[11px] text-surface-500 mt-1 max-w-[200px]">
                Click any node on the graph canvas or a Key Player row to inspect attributes and cross-case links.
              </p>
            </div>
          ) : (
            <div className="space-y-4 flex-1 flex flex-col min-h-0">
              <div className="bg-surface-50 dark:bg-surface-800/60 border border-surface-200 dark:border-surface-700 rounded-lg p-3.5 space-y-2 shrink-0">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-1.5">
                    <span
                      className="px-2 py-0.5 rounded text-[10px] font-bold tracking-wide uppercase text-white shadow-xs"
                      style={{ backgroundColor: selectedNode.color || "#3b82f6" }}
                    >
                      {formatEntityType(selectedNode.type)}
                    </span>
                    {selectedNode.communityLabel && (
                      <span
                        className="px-2 py-0.5 rounded text-[10px] font-semibold text-white"
                        style={{ backgroundColor: clusterColor(selectedNode.communityId) }}
                      >
                        {selectedNode.communityLabel}
                      </span>
                    )}
                  </div>
                  {selectedNode.type !== "CASE" && (
                    <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full border ${
                      selectedNode.status === "CONFIRMED"
                        ? "bg-success-50 text-success-700 border-success-200 dark:bg-success-950/40 dark:text-success-400 dark:border-success-800"
                        : selectedNode.status === "REJECTED"
                        ? "bg-danger-50 text-danger-700 border-danger-200 dark:bg-danger-950/40 dark:text-danger-400 dark:border-danger-800"
                        : "bg-warning-50 text-warning-700 border-warning-200 dark:bg-warning-950/40 dark:text-warning-400 dark:border-warning-800"
                    }`}>
                      {selectedNode.status === "CONFIRMED" ? "Confirmed" : selectedNode.status === "REJECTED" ? "Rejected" : "Pending"}
                    </span>
                  )}
                </div>

                <div className="flex items-baseline justify-between gap-2 pt-1">
                  <p className="text-sm font-bold text-surface-900 dark:text-white break-all leading-tight">
                    {selectedNode.name}
                  </p>
                  <button
                    onClick={() => navigator.clipboard?.writeText(selectedNode.name)}
                    className="text-[10px] text-primary-600 hover:text-primary-700 dark:text-primary-400 shrink-0 underline"
                    title="Copy identifier"
                  >
                    Copy
                  </button>
                </div>

                {selectedNode.confidence !== undefined && (
                  <div className="pt-1">
                    <div className="flex justify-between text-[11px] text-surface-500 mb-1">
                      <span>Extraction Confidence</span>
                      <span className="font-semibold text-surface-800 dark:text-surface-200">
                        {Math.round(selectedNode.confidence * 100)}%
                      </span>
                    </div>
                    <div className="w-full bg-surface-200 dark:bg-surface-700 h-1.5 rounded-full overflow-hidden">
                      <div
                        className="bg-primary-500 h-full rounded-full transition-all"
                        style={{ width: `${Math.round(selectedNode.confidence * 100)}%` }}
                      />
                    </div>
                  </div>
                )}

                {selectedNode.centrality && (
                  <div className="grid grid-cols-4 gap-2 pt-2 border-t border-surface-200 dark:border-surface-700">
                    {([
                      ["Score", selectedNode.combinedScore ?? 0],
                      ["Degree", selectedNode.centrality.degree],
                      ["Bridge", selectedNode.centrality.betweenness],
                      ["PageRank", selectedNode.centrality.pagerank],
                    ] as const).map(([label, value]) => (
                      <div key={label}>
                        <span className="block text-[9px] uppercase font-semibold text-surface-500">{label}</span>
                        <span className="text-[11px] font-bold text-primary-700 dark:text-primary-300">{value.toFixed(3)}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {selectedNode.linkedCaseNames && selectedNode.linkedCaseNames.length > 0 && selectedNode.type !== "CASE" && (
                <div className="bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800/60 rounded-lg p-3 space-y-1.5 shrink-0">
                  <div className="flex items-center gap-1.5 text-amber-800 dark:text-amber-300 font-semibold text-xs">
                    <span>Cross-Case Link Detected</span>
                  </div>
                  <p className="text-[11px] text-amber-900 dark:text-amber-200 leading-normal">
                    This identifier is also linked to other investigations:
                  </p>
                  <ul className="text-[11px] space-y-1 text-amber-800 dark:text-amber-300 pl-3 list-disc">
                    {selectedNode.linkedCaseNames.map((linkStr, idx) => (
                      <li key={idx} className="font-medium break-words">{linkStr}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="flex-1 space-y-2 min-h-0 overflow-y-auto">
                <p className="text-xs font-semibold text-surface-700 dark:text-surface-300 uppercase tracking-wider">
                  Direct Connections ({selectedNeighbors.length})
                </p>

                {selectedNeighbors.length === 0 ? (
                  <p className="text-xs text-surface-500 italic">No direct neighbors found in this subgraph.</p>
                ) : (
                  <div className="space-y-1.5">
                    {selectedNeighbors.map(({ node, edgeLabel }, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => focusNode(node)}
                        className="w-full text-left p-2 rounded-lg border border-surface-200 dark:border-surface-800 bg-surface-50/70 dark:bg-surface-800/40 hover:bg-primary-50 dark:hover:bg-primary-950/40 hover:border-primary-300 transition-colors flex items-center justify-between gap-2"
                      >
                        <div className="min-w-0">
                          <span className="text-[9px] uppercase font-bold tracking-wider text-surface-500 block">
                            {formatEntityType(edgeLabel)}
                          </span>
                          <span className="text-xs font-semibold text-surface-900 dark:text-white truncate block">
                            {node.name}
                          </span>
                        </div>
                        <span
                          className="w-2.5 h-2.5 rounded-full shrink-0"
                          style={{ backgroundColor: resolveNodeColor(node) }}
                          title={node.type}
                        />
                      </button>
                    ))}
                  </div>
                )}
              </div>

              {selectedNode.type !== "CASE" && (
                <div className="pt-2 border-t border-surface-200 dark:border-surface-800 shrink-0 space-y-2">
                  <Link
                    to={`/entities/${encodeURIComponent(selectedNode.id)}/brief?caseId=${encodeURIComponent(selectedCaseId)}`}
                    className="block w-full py-1.5 px-3 text-center bg-primary-600 hover:bg-primary-700 text-white rounded-lg text-xs font-semibold shadow-xs transition-colors"
                  >
                    Open Intelligence Brief
                  </Link>
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={actionProcessing || selectedNode.status === "CONFIRMED"}
                      onClick={() => handleEntityAction("confirm")}
                      className="flex-1 py-1.5 px-3 bg-success-600 hover:bg-success-700 disabled:opacity-40 text-white rounded-lg text-xs font-semibold shadow-xs transition-colors"
                    >
                      {actionProcessing ? "Saving..." : "Confirm"}
                    </button>
                    <button
                      type="button"
                      disabled={actionProcessing || selectedNode.status === "REJECTED"}
                      onClick={() => handleEntityAction("reject")}
                      className="flex-1 py-1.5 px-3 bg-danger-600 hover:bg-danger-700 disabled:opacity-40 text-white rounded-lg text-xs font-semibold shadow-xs transition-colors"
                    >
                      {actionProcessing ? "Saving..." : "Reject"}
                    </button>
                  </div>

                  {actionFeedback && (
                    <div className={`p-2 rounded-md text-[11px] leading-tight border ${
                      actionFeedback.type === "success"
                        ? "bg-success-50 text-success-800 border-success-200 dark:bg-success-950/50 dark:text-success-300 dark:border-success-800"
                        : "bg-danger-50 text-danger-800 border-danger-200 dark:bg-danger-950/50 dark:text-danger-300 dark:border-danger-800"
                    }`}>
                      {actionFeedback.message}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}

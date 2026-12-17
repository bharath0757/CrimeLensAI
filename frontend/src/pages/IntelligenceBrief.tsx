import { useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, errorMessage } from "../lib/api";
import type { CaseRecord, EntityBriefResponse } from "../lib/contracts";

const panel = "rounded-xl border border-surface-200 bg-white p-5 shadow-sm dark:border-surface-800 dark:bg-surface-900";
const control = "w-full rounded-lg border border-surface-300 bg-white px-3 py-2 text-sm dark:border-surface-700 dark:bg-surface-950";

export function IntelligenceBrief() {
  const { entityId: paramEntityId } = useParams<{ entityId: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const [cases, setCases] = useState<CaseRecord[]>([]);
  const [selectedCaseId, setSelectedCaseId] = useState<string>(searchParams.get("caseId") || "");
  const [caseEntities, setCaseEntities] = useState<Array<{ id: string; name: string; entity_type: string }>>([]);
  const [selectedEntityId, setSelectedEntityId] = useState<string>(paramEntityId || "");

  const [brief, setBrief] = useState<EntityBriefResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const [pathTargetId, setPathTargetId] = useState("");
  const [customPath, setCustomPath] = useState<{ path_found: boolean; hop_count: number; message: string; nodes: Array<{ label: string }> } | null>(null);
  const [pathLoading, setPathLoading] = useState(false);

  useEffect(() => {
    let active = true;
    api.cases.metadata(0, 100).then(res => {
      if (!active) return;
      const items = res?.items || [];
      setCases(items);
      if (!selectedCaseId && items.length > 0) {
        const preferred = items.find(c => c.id === "DEMO-FIR-001") || items[0];
        setSelectedCaseId(preferred.id);
      }
    }).catch(() => {
      // Case picker remains optional when viewing via direct entityId URL
    });
    return () => { active = false; };
  }, [selectedCaseId]);

  useEffect(() => {
    if (paramEntityId) setSelectedEntityId(paramEntityId);
  }, [paramEntityId]);

  useEffect(() => {
    if (!selectedCaseId) return;
    let active = true;
    api.entities.listByCase(selectedCaseId, 100).then(res => {
      if (!active) return;
      const items = res.items || [];
      setCaseEntities(items);
      if (!paramEntityId && items.length > 0 && !items.some(e => e.id === selectedEntityId)) {
        const person = items.find(e => e.entity_type === "PERSON") || items[0];
        setSelectedEntityId(person.id);
      }
    }).catch(() => {});
    return () => { active = false; };
  }, [selectedCaseId, paramEntityId, selectedEntityId]);

  useEffect(() => {
    const targetId = paramEntityId || selectedEntityId;
    if (!targetId) return;
    let active = true;
    setLoading(true);
    setError("");
    setCustomPath(null);
    api.entities.getBrief(targetId).then(data => {
      if (!active) return;
      setBrief(data);
      if (!selectedCaseId) setSelectedCaseId(data.case_id);
    }).catch(err => {
      if (!active) return;
      setError(errorMessage(err));
      setBrief(null);
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [paramEntityId, selectedEntityId, selectedCaseId]);

  const computePath = async () => {
    if (!brief || !pathTargetId) return;
    setPathLoading(true);
    try {
      const res: any = await api.graph.getShortestPath(brief.case_id, brief.entity_id, pathTargetId);
      setCustomPath(res);
    } catch (err) {
      setCustomPath({ path_found: false, hop_count: 0, message: errorMessage(err), nodes: [] });
    } finally {
      setPathLoading(false);
    }
  };

  return (
    <div className="space-y-6 text-surface-900 dark:text-surface-100">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">Suspect &amp; Entity Intelligence Brief</h1>
          <p className="mt-1 text-sm text-surface-600 dark:text-surface-300">
            Consolidated investigative dossier: linked cases, centrality rank, active anomalies, source offsets, and shortest-path explanations.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {brief && (
            <Link
              to={`/network?caseId=${encodeURIComponent(brief.case_id)}&highlight=${encodeURIComponent(brief.entity_id)}`}
              className="rounded-lg border border-primary-600 bg-primary-600 px-3 py-2 text-xs font-medium text-white hover:bg-primary-700"
            >
              View in Network Graph
            </Link>
          )}
          <Link
            to="/network"
            className="rounded-lg border border-surface-300 px-3 py-2 text-xs font-medium hover:bg-surface-100 dark:border-surface-700 dark:hover:bg-surface-800"
          >
            ← Network Analysis
          </Link>
        </div>
      </header>

      <section className={`${panel} grid gap-4 md:grid-cols-2`} aria-label="Select brief target">
        <label className="block text-xs font-semibold uppercase tracking-wider text-surface-500">
          Investigation Case
          <select
            className={`${control} mt-1.5`}
            value={selectedCaseId}
            onChange={(e) => {
              setSelectedCaseId(e.target.value);
              setSelectedEntityId("");
              if (paramEntityId) navigate(`/intelligence-brief?caseId=${encodeURIComponent(e.target.value)}`);
            }}
          >
            <option value="">Select case…</option>
            {cases.map(c => (
              <option key={c.id} value={c.id}>{c.case_number} — {c.title}</option>
            ))}
          </select>
        </label>
        <label className="block text-xs font-semibold uppercase tracking-wider text-surface-500">
          Suspect / Entity
          <select
            className={`${control} mt-1.5`}
            value={paramEntityId || selectedEntityId}
            onChange={(e) => {
              setSelectedEntityId(e.target.value);
              navigate(`/entities/${encodeURIComponent(e.target.value)}/brief?caseId=${encodeURIComponent(selectedCaseId)}`);
            }}
          >
            <option value="">Select entity…</option>
            {caseEntities.map(ent => (
              <option key={ent.id} value={ent.id}>[{ent.entity_type}] {ent.name}</option>
            ))}
          </select>
        </label>
      </section>

      {loading && <div role="status" className={panel}>Compiling entity intelligence brief…</div>}
      {error && <p role="alert" className="rounded-lg border border-red-300 bg-red-50 p-4 text-sm text-red-800 dark:border-red-800 dark:bg-red-950/30 dark:text-red-200">{error}</p>}

      {brief && !loading && (
        <>
          <section className={panel} aria-label="Entity summary">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded bg-primary-100 px-2 py-0.5 text-xs font-bold uppercase text-primary-800 dark:bg-primary-950 dark:text-primary-200">
                    {brief.entity_type.replace(/_/g, " ")}
                  </span>
                  <span className="rounded bg-amber-100 px-2 py-0.5 text-xs font-bold uppercase text-amber-900 dark:bg-amber-950 dark:text-amber-200">
                    {brief.disposition.replace(/_/g, " ")}
                  </span>
                  {brief.is_masked && (
                    <span className="rounded bg-red-100 px-2 py-0.5 text-xs font-semibold text-red-800 dark:bg-red-950 dark:text-red-200">
                      Victim PII Masked
                    </span>
                  )}
                </div>
                <h2 className="mt-2 text-xl font-bold">{brief.name}</h2>
                {brief.description && <p className="mt-1 text-sm text-surface-600 dark:text-surface-300">{brief.description}</p>}
              </div>
              <div className="text-right text-xs text-surface-500">
                <div>Review Status: <strong className="text-surface-900 dark:text-white">{brief.review_status}</strong></div>
                <div>Confidence: <strong className="text-surface-900 dark:text-white">{Math.round(brief.confidence_score * 100)}%</strong></div>
                <div>Case: <strong className="text-surface-900 dark:text-white">{brief.case_id}</strong></div>
              </div>
            </div>
            <p className="mt-3 text-xs text-surface-500 dark:text-surface-400">{brief.disclaimer}</p>
          </section>

          <div className="grid gap-6 lg:grid-cols-2">
            <section className={panel} aria-label="Centrality rank">
              <h3 className="font-semibold text-base mb-3">Network Influence &amp; Centrality Rank</h3>
              {brief.centrality ? (
                <div className="space-y-3">
                  <div className="grid grid-cols-4 gap-2 rounded-lg bg-surface-50 p-3 dark:bg-surface-800/60">
                    <div>
                      <span className="block text-[10px] uppercase text-surface-500">Rank</span>
                      <span className="text-lg font-bold text-primary-700 dark:text-primary-300">#{brief.centrality.rank ?? "—"}</span>
                    </div>
                    <div>
                      <span className="block text-[10px] uppercase text-surface-500">Combined</span>
                      <span className="text-lg font-bold">{Math.round((brief.centrality.combined_score ?? 0) * 100)}%</span>
                    </div>
                    <div>
                      <span className="block text-[10px] uppercase text-surface-500">Betweenness</span>
                      <span className="text-lg font-bold">{brief.centrality.centrality.betweenness.toFixed(3)}</span>
                    </div>
                    <div>
                      <span className="block text-[10px] uppercase text-surface-500">PageRank</span>
                      <span className="text-lg font-bold">{(brief.centrality.centrality.pagerank * 100).toFixed(1)}%</span>
                    </div>
                  </div>
                  {brief.centrality.community_label && (
                    <p className="text-xs font-medium text-primary-700 dark:text-primary-300">
                      Assigned Community: {brief.centrality.community_label} · Linked Cases: {brief.centrality.linked_cases_count ?? 1}
                    </p>
                  )}
                  <p className="text-sm text-surface-700 dark:text-surface-300">{brief.centrality.explanation}</p>
                </div>
              ) : (
                <p className="text-sm text-surface-500">Centrality metrics unavailable for this isolated node.</p>
              )}
            </section>

            <section className={panel} aria-label="Linked cases">
              <h3 className="font-semibold text-base mb-3">Linked Cases ({brief.linked_cases.length})</h3>
              {brief.linked_cases.length === 0 ? (
                <p className="text-sm text-surface-500">No cross-case overlaps recorded for this entity.</p>
              ) : (
                <ul className="space-y-2">
                  {brief.linked_cases.map(lc => (
                    <li key={lc.case_id} className="rounded-lg border border-surface-200 p-3 dark:border-surface-700">
                      <div className="flex items-center justify-between gap-2">
                        <Link to={`/case-linkage?caseId=${encodeURIComponent(lc.case_id)}`} className="font-semibold text-sm text-primary-600 underline dark:text-primary-300">
                          {lc.case_number || lc.case_id} — {lc.title}
                        </Link>
                        <span className="text-xs font-semibold">{Math.round(lc.link_strength * 100)}% link</span>
                      </div>
                      <p className="mt-1 text-xs text-surface-600 dark:text-surface-300">{lc.explanation}</p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <section className={panel} aria-label="Key relationships">
              <h3 className="font-semibold text-base mb-3">Key Relationships ({brief.relationships.length})</h3>
              {brief.relationships.length === 0 ? (
                <p className="text-sm text-surface-500">No direct edges recorded.</p>
              ) : (
                <ul className="space-y-2 max-h-80 overflow-y-auto pr-1">
                  {brief.relationships.map(rel => (
                    <li key={rel.id} className="rounded-lg border border-surface-200 p-3 dark:border-surface-700">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold uppercase text-primary-700 dark:text-primary-300">
                          {rel.direction} · {rel.relationship_type.replace(/_/g, " ")}
                        </span>
                        <span className="text-xs text-surface-500">{Math.round(rel.confidence_score * 100)}%</span>
                      </div>
                      <Link
                        to={`/entities/${encodeURIComponent(rel.peer_id)}/brief?caseId=${encodeURIComponent(brief.case_id)}`}
                        className="mt-1 block text-sm font-semibold text-primary-600 underline dark:text-primary-300"
                      >
                        [{rel.peer_type.replace(/_/g, " ")}] {rel.peer_name}
                      </Link>
                      {rel.description && <p className="mt-1 text-xs text-surface-600 dark:text-surface-300">{rel.description}</p>}
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className={panel} aria-label="Active anomalies">
              <h3 className="font-semibold text-base mb-3">Active Anomalies ({brief.active_anomalies.length})</h3>
              {brief.active_anomalies.length === 0 ? (
                <p className="text-sm text-surface-500">No rule-based or ML anomalies currently flagged for this entity.</p>
              ) : (
                <ul className="space-y-2 max-h-80 overflow-y-auto pr-1">
                  {brief.active_anomalies.map(anom => (
                    <li key={anom.id} className="rounded-lg border border-amber-200 bg-amber-50/50 p-3 dark:border-amber-900 dark:bg-amber-950/20">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold uppercase text-amber-800 dark:text-amber-300">
                          {anom.severity} · {anom.detector}
                        </span>
                        <span className="text-xs">{anom.status}</span>
                      </div>
                      <p className="mt-1 text-sm font-semibold">{anom.title}</p>
                      <p className="mt-1 text-xs text-surface-700 dark:text-surface-300">{anom.reason}</p>
                      {typeof anom.ml_outlier_score === "number" && (
                        <p className="mt-1 text-[11px] text-surface-500">Secondary Isolation Forest score: {anom.ml_outlier_score.toFixed(2)}</p>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>

          <section className={panel} aria-label="Source evidence with offsets">
            <h3 className="font-semibold text-base mb-3">Source Evidence &amp; Offsets ({brief.source_evidence.length})</h3>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr>
                    <th className="py-2 pr-3">Document / Source</th>
                    <th className="py-2 pr-3">Field / Column</th>
                    <th className="py-2 pr-3">Offsets / Row</th>
                    <th className="py-2 pr-3">Observed Value</th>
                    <th className="py-2">SHA-256</th>
                  </tr>
                </thead>
                <tbody>
                  {brief.source_evidence.map((ev, idx) => (
                    <tr key={idx} className="border-t border-surface-200 dark:border-surface-800">
                      <td className="py-2 pr-3 font-mono">{ev.document_id || "case_record"}</td>
                      <td className="py-2 pr-3">{ev.column || ev.source_field || "—"}</td>
                      <td className="py-2 pr-3 font-mono">
                        {ev.start_offset !== null && ev.start_offset !== undefined
                          ? `${ev.start_offset}–${ev.end_offset}`
                          : ev.row_number
                            ? `row ${ev.row_number}`
                            : "—"}
                      </td>
                      <td className="py-2 pr-3 font-semibold">{ev.value}</td>
                      <td className="py-2 font-mono">{ev.source_sha256 ? `${ev.source_sha256.slice(0, 12)}…` : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className={panel} aria-label="Shortest path explanations">
            <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
              <h3 className="font-semibold text-base">Shortest-Path Explanations to Other Suspects &amp; Entities</h3>
              <div className="flex items-center gap-2">
                <select
                  aria-label="Compare path to target entity"
                  className="rounded-lg border border-surface-300 bg-white px-2.5 py-1.5 text-xs dark:border-surface-700 dark:bg-surface-950"
                  value={pathTargetId}
                  onChange={e => setPathTargetId(e.target.value)}
                >
                  <option value="">Select peer entity…</option>
                  {caseEntities.filter(e => e.id !== brief.entity_id).map(e => (
                    <option key={e.id} value={e.id}>[{e.entity_type}] {e.name}</option>
                  ))}
                </select>
                <button
                  type="button"
                  disabled={!pathTargetId || pathLoading}
                  onClick={() => void computePath()}
                  className="rounded-lg bg-primary-600 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                >
                  {pathLoading ? "Tracing…" : "Explain Path"}
                </button>
              </div>
            </div>

            {customPath && (
              <div className="mb-4 rounded-lg border border-primary-300 bg-primary-50/50 p-3 text-xs dark:border-primary-800 dark:bg-primary-950/30">
                <strong>Custom Path Result ({customPath.hop_count} hop(s)):</strong>{" "}
                {customPath.path_found
                  ? customPath.nodes.map(n => n.label).join(" -> ")
                  : customPath.message}
              </div>
            )}

            {brief.shortest_paths.length === 0 ? (
              <p className="text-sm text-surface-500">No peer entities available in this case to trace paths.</p>
            ) : (
              <ul className="space-y-2">
                {brief.shortest_paths.map(sp => (
                  <li key={sp.target_entity_id} className="rounded-lg border border-surface-200 p-3 text-xs dark:border-surface-700">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold">
                        To [{sp.target_type.replace(/_/g, " ")}] {sp.target_name}
                      </span>
                      <span className="text-surface-500">{sp.path_found ? `${sp.hop_count} hop(s)` : "No path"}</span>
                    </div>
                    <p className="mt-1 font-mono text-surface-700 dark:text-surface-300">{sp.summary}</p>
                    {sp.steps.length > 0 && (
                      <p className="mt-1 text-surface-500">
                        Edges: {sp.steps.map(s => `${s.source_label} --[${s.relationship_type}]--> ${s.target_label}`).join(" ; ")}
                      </p>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </div>
  );
}

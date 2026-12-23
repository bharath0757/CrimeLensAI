"""Scripted 6-requirement judge demo walkthrough against a live CrimeLensAI Case API."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request


def request(base_url: str, path: str, *, method: str = "GET", token: str | None = None, body: dict | None = None) -> dict:
    headers = {"Accept": "application/json"}
    data = None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(f"{base_url.rstrip('/')}{path}", data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify all 6 SIH26189 PS requirements against live CrimeLensAI API.")
    parser.add_argument("--api-url", default="http://127.0.0.1:8000", help="Case API base URL")
    parser.add_argument("--email", default="investigator@crimelens.ai", help="Login email")
    parser.add_argument("--password", default="Investigator123!", help="Login password")
    args = parser.parse_args()

    health = request(args.api_url, "/health")
    print("[0] Health:", health.get("status"))

    auth = request(args.api_url, "/api/v1/auth/login", method="POST", body={"email": args.email, "password": args.password})
    token = auth["access_token"]
    print("[1] Authenticated as:", auth["user"]["email"], auth["user"]["role"])

    # PS 2: Entity extraction preview
    preview = request(
        args.api_url,
        "/api/v1/extraction/preview",
        method="POST",
        token=token,
        body={"text": "Suspect Suresh Sharma used phone 9000990189 and vehicle UP 32 AB 2618 near Lucknow."},
    )
    print(f"[2] Extraction preview: {len(preview['entities'])} entities extracted with offsets")

    # PS 1 & 3: Multi-source graph on DEMO-FIR-001
    graph = request(args.api_url, "/api/v1/cases/DEMO-FIR-001/graph", token=token)
    print(f"[3] DEMO-FIR-001 graph: {len(graph['nodes'])} nodes, {len(graph['edges'])} edges")

    # PS 4: Key influencers & communities
    influencers = request(args.api_url, "/api/v1/cases/DEMO-FIR-001/influencers?limit=5", token=token)
    top_name = influencers["influencers"][0]["name"] if influencers["influencers"] else "none"
    print(f"[4] Key Players: {len(influencers['influencers'])} ranked (top: {top_name}), {len(influencers['communities'])} communities")

    # PS 5: Anomaly alerts
    anomalies = request(args.api_url, "/api/v1/dashboard/anomalies", token=token)
    print(f"[5] Anomaly alerts: {anomalies['total']} total ({anomalies['unread']} unread)")

    # PS 6: Per-suspect Intelligence Brief + Audit Ledger
    brief = request(args.api_url, "/api/v1/entities/ent-DEMO-FIR-001-suresh_sharma/brief", token=token)
    ledger = request(args.api_url, "/api/v1/ledger/chain?limit=5", token=token)
    print(
        f"[6] Intelligence Brief for {brief['name']}: {len(brief['relationships'])} rels, "
        f"{len(brief['source_evidence'])} offsets, {len(brief['shortest_paths'])} shortest paths; "
        f"Ledger entries returned: {len(ledger.get('entries', ledger.get('items', [])))}"
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except urllib.error.HTTPError as exc:
        print(f"HTTP error {exc.code}: {exc.read().decode('utf-8', errors='replace')}", file=sys.stderr)
        raise SystemExit(1) from exc

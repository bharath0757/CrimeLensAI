"""Load the synthetic presentation FIRs through the same API used by the frontend."""

import argparse
import hashlib
import json
import time
from pathlib import Path

import httpx
from verify_fir_workflow import scanned_pdf

FIR_DIR = Path(__file__).resolve().parents[1] / "data/demo/firs"
INVESTIGATOR = {"email": "investigator@crimelens.ai", "password": "Investigator123!"}
ANALYST_ID = "user-analyst-003"


def wait_for(client, method, path, acceptable, **kwargs):
    deadline = time.monotonic() + 150
    while True:
        try:
            response = client.request(method, path, **kwargs)
            if response.status_code in acceptable:
                return response
            transient = response.status_code in {502, 503, 504} or (
                response.is_success and "text/html" in response.headers.get("Content-Type", "")
            )
            if not transient or time.monotonic() >= deadline:
                response.raise_for_status()
                raise RuntimeError(f"{method} {path} did not return the expected response")
        except httpx.TransportError:
            if time.monotonic() >= deadline:
                raise
        time.sleep(3)


def load_firs(client):
    case_ids = []
    for file in sorted(FIR_DIR.glob("*.txt")):
        number = int(file.name.split("-", 1)[0])
        case_number = f"LIVE-DEMO-FIR-{number:03d}"
        narrative = file.read_text(encoding="utf-8")
        case_list = client.get("/api/v1/cases", params={"search": case_number})
        case_list.raise_for_status()
        case = next((row for row in case_list.json()["items"] if row["case_number"] == case_number), None)
        if case is None:
            response = client.post("/api/v1/cases", json={
                "case_number": case_number,
                "title": file.stem[3:].replace("-", " ").title(),
                "description": narrative[:2000],
                "priority": "HIGH" if number < 5 else "MEDIUM",
                "assigned_investigator_ids": [ANALYST_ID],
                "tags": ["synthetic-live-demo"],
            })
            response.raise_for_status()
            case = response.json()
        case_id = case["id"]
        case_ids.append(case_id)

        is_scan = number == 2
        filename = file.with_suffix(".pdf").name if is_scan else file.name
        raw = scanned_pdf(narrative) if is_scan else narrative.encode()
        preview = wait_for(client, "POST", "/api/v1/extraction/preview-file", {200}, files={"file": (filename, raw)}).json()
        assert preview["document_sha256"] == hashlib.sha256(raw).hexdigest()
        if is_scan:
            assert preview["pages"][0]["text_source"] == "ocr"
            assert any(item["text_source"] == "ocr" and item["page_number"] == 1 for item in preview["entities"])
        else:
            assert preview["text"].strip() == narrative.strip()

        documents = client.get(f"/api/v1/cases/{case_id}/documents")
        documents.raise_for_status()
        document = next((row for row in documents.json()["items"] if row["original_filename"] == filename), None)
        if document is None:
            response = client.post(f"/api/v1/cases/{case_id}/documents", files={"file": (filename, raw)})
            response.raise_for_status()
            document = response.json()
        document_path = f"/api/v1/documents/{document['id']}"
        if document["processing_status"] != "COMPLETED":
            wait_for(client, "POST", document_path + "/process", {200}).raise_for_status()
        integrity = client.get(document_path + "/integrity")
        integrity.raise_for_status()
        assert integrity.json()["status"] == "verified"
        print(f"Verified {'scanned PDF OCR' if is_scan else 'text FIR'} for {case_number}", flush=True)
    return case_ids


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-url", required=True, help="Gateway origin for the synthetic demo")
    parser.add_argument("--report", type=Path, help="Optional path for the verified synthetic report PDF")
    args = parser.parse_args()
    with httpx.Client(base_url=args.api_url, timeout=120) as client:
        health = wait_for(client, "GET", "/health", {200})
        assert health.json()["data_backend"] == "postgres"
        auth = wait_for(client, "POST", "/api/v1/auth/login", {200}, json=INVESTIGATOR).json()
        assert auth["user"]["role"] == "INVESTIGATOR"
        client.headers["Authorization"] = f"Bearer {auth['access_token']}"
        case_ids = load_firs(client)
        first_case = f"/api/v1/cases/{case_ids[0]}"
        graph = wait_for(client, "GET", first_case + "/graph", {200}).json()
        assert graph["nodes"]
        linkage = wait_for(client, "GET", first_case + "/linkage", {200}).json()
        links = {case["case_id"] for case in linkage["linked_cases"]}
        assert case_ids[1] in links
        assert case_ids[4] not in links

        # Report export waits for the asynchronous audit outbox.
        deadline = time.monotonic() + 150
        while True:
            report = wait_for(client, "GET", first_case + "/evidence-report.pdf", {200, 409})
            if report.status_code == 200:
                break
            if time.monotonic() >= deadline:
                report.raise_for_status()
            time.sleep(3)
        assert report.content.startswith(b"%PDF")
        assert report.headers["X-Report-SHA256"] == hashlib.sha256(report.content).hexdigest()
        assert report.headers["X-Audit-Event-ID"]
        if args.report:
            args.report.write_bytes(report.content)
        print(json.dumps({"case_ids": case_ids, "graph_nodes": len(graph["nodes"]), "linked_cases": sorted(links),
                          "report_sha256": report.headers["X-Report-SHA256"]}, indent=2))


if __name__ == "__main__":
    main()

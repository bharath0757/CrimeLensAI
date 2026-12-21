import io
from pathlib import Path


def test_upload_document_success(client, admin_auth_headers):
    # Get a valid case_id
    cases_resp = client.get("/api/v1/cases", headers=admin_auth_headers)
    case_id = cases_resp.json()["items"][0]["id"]

    file_content = b"Confidential Suspect Financial Logs\nAccount Transfer $500,000"
    file_obj = io.BytesIO(file_content)

    response = client.post(
        f"/api/v1/cases/{case_id}/documents",
        files={"file": ("evidence_log.txt", file_obj, "text/plain")},
        headers=admin_auth_headers,
    )
    assert response.status_code == 201
    data = response.json()
    assert data["original_filename"] == "evidence_log.txt"
    assert data["file_type"] == "txt"
    assert data["processing_status"] == "PENDING"
    assert data["case_id"] == case_id


def test_upload_document_invalid_extension(client, admin_auth_headers):
    cases_resp = client.get("/api/v1/cases", headers=admin_auth_headers)
    case_id = cases_resp.json()["items"][0]["id"]

    file_content = b"Malicious executable"
    file_obj = io.BytesIO(file_content)

    response = client.post(
        f"/api/v1/cases/{case_id}/documents",
        files={"file": ("virus.exe", file_obj, "application/octet-stream")},
        headers=admin_auth_headers,
    )
    assert response.status_code == 400
    assert "Unsupported file format" in response.json()["detail"]


def test_processing_rejects_fake_pdf(client, admin_auth_headers):
    cases_resp = client.get("/api/v1/cases", headers=admin_auth_headers)
    case_id = cases_resp.json()["items"][0]["id"]

    upload_resp = client.post(
        f"/api/v1/cases/{case_id}/documents",
        files={"file": ("transcript.pdf", io.BytesIO(b"Intercepted Call Transcript"), "application/pdf")},
        headers=admin_auth_headers,
    )
    doc_id = upload_resp.json()["id"]

    proc_resp = client.post(
        f"/api/v1/documents/{doc_id}/process",
        headers=admin_auth_headers,
    )
    assert proc_resp.status_code == 422
    assert "PDF could not be read" in proc_resp.json()["detail"]

    status_resp = client.get(
        f"/api/v1/documents/{doc_id}/processing-status",
        headers=admin_auth_headers,
    )
    assert status_resp.status_code == 200
    assert status_resp.json()["document_id"] == doc_id
    assert status_resp.json()["processing_status"] == "FAILED"


def test_upload_digest_detects_modified_evidence_before_processing(client, admin_auth_headers, monkeypatch, tmp_path):
    from app.core.config import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    case_id = client.get("/api/v1/cases", headers=admin_auth_headers).json()["items"][0]["id"]
    upload = client.post(
        f"/api/v1/cases/{case_id}/documents", headers=admin_auth_headers,
        files={"file": ("fir.txt", b"Original evidence")},
    )
    assert upload.status_code == 201
    document_id = upload.json()["id"]
    url = f"/api/v1/documents/{document_id}/integrity"
    assert client.get(url).status_code == 401
    assert client.get(url, headers=admin_auth_headers).json()["status"] == "verified"
    Path(upload.json()["file_path"]).write_bytes(b"Altered evidence")
    assert client.get(url, headers=admin_auth_headers).json()["status"] == "mismatch"
    response = client.post(f"/api/v1/documents/{document_id}/process", headers=admin_auth_headers)
    assert response.status_code == 422
    assert "differs from the original" in response.json()["detail"]

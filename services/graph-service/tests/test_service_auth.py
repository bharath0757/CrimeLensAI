import re

from fastapi.testclient import TestClient

from app.main import app


def test_only_health_routes_allow_anonymous_requests(monkeypatch):
    token = "auth-test-token-" + "a" * 32
    monkeypatch.setenv("SERVICE_AUTH_TOKEN", token)
    health_paths = {"/health"}
    schema_path = "/openapi.json"
    with TestClient(app) as client:
        for path in health_paths:
            assert client.get(path).status_code == 200
        schema = client.get(schema_path, headers={"X-Service-Token": token})
        assert schema.status_code == 200
        protected = [("GET", path) for path in ("/docs", "/redoc", schema_path, "/docs/oauth2-redirect")]
        for path, operations in schema.json()["paths"].items():
            if path in health_paths:
                continue
            url = re.sub(r"{[^}]+}", "test-id", path)
            protected.extend((method.upper(), url) for method in operations if method != "parameters")
        for method, url in protected:
            assert client.request(method, url).status_code == 401, (method, url)
            assert client.request(method, url, headers={"X-Service-Token": "incorrect"}).status_code == 401, (method, url)

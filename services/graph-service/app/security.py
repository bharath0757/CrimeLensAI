"""Service-to-service authentication for every graph operation."""

import os
import secrets

from fastapi import HTTPException


def require_service_token(x_service_token: str | None) -> None:
    expected = os.getenv("SERVICE_AUTH_TOKEN", "")
    if len(expected.encode()) < 32:
        raise HTTPException(503, "Graph service authentication is not configured")
    if not x_service_token or not secrets.compare_digest(x_service_token.encode(), expected.encode()):
        raise HTTPException(401, "Invalid service credentials")

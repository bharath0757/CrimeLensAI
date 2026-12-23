import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.security import require_service_token


@asynccontextmanager
async def lifespan(_application: FastAPI):
    if os.getenv("ENVIRONMENT", "development").lower() == "production" and len(
        os.getenv("SERVICE_AUTH_TOKEN", "").encode()
    ) < 32:
        raise RuntimeError("Production ingestion service requires a 32-byte service token")
    yield


app = FastAPI(
    title="CrimeLensAI - Ingestion Service",
    version="0.1.0",
    lifespan=lifespan,
)

@app.middleware("http")
async def authenticate_service(request: Request, call_next):
    if request.url.path != "/health":
        try:
            require_service_token(request.headers.get("X-Service-Token"))
        except HTTPException as exc:
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
    return await call_next(request)


app.include_router(router)

@app.get("/health", tags=["Health"])
async def health_check():
    return {"status": "healthy", "service": "ingestion", "version": "0.1.0"}

"""DocuMeet backend: a JSON API (and one WebSocket) for the Electron app.

Run from the repo root:  uvicorn src.backend.main:app --port 8000
Layers: api (HTTP) -> services (use cases) -> domain (rules) and ai (LLM tasks); infra implements
the ports. container.py wires them. See docs/architecture.md.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api.routers import agenda, extractions, live, meetings, minutes, settings, workspaces
from .container import Container
from .core.config import Config
from .core.errors import AppError

API_PREFIX = "/api/v1"


def _error(status: int, code: str, message: str, details: dict | None = None) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": {"code": code, "message": message, "details": details or {}}})


def create_app(config: Config | None = None) -> FastAPI:
    container = Container(config or Config.from_env())

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        container.start()
        yield

    app = FastAPI(title="DocuMeet", lifespan=lifespan)
    app.state.container = container
    # The renderer is not served by this backend, so its origin must be allowed explicitly.
    app.add_middleware(
        CORSMiddleware, allow_origins=list(container.config.cors_origins), allow_methods=["*"], allow_headers=["*"]
    )

    for module in (meetings, agenda, extractions, minutes, workspaces, settings):
        app.include_router(module.router, prefix=API_PREFIX)
    app.include_router(live.router)

    @app.exception_handler(AppError)
    def handle_app_error(_request: Request, exc: AppError):
        return _error(exc.status, exc.code, exc.message)

    @app.exception_handler(RequestValidationError)
    def handle_validation_error(_request: Request, exc: RequestValidationError):
        return _error(422, "VALIDATION_ERROR", "The request is not valid.", {"errors": exc.errors()})

    @app.get(f"{API_PREFIX}/health")
    def health():
        return {"status": "ok"}

    return app


app = create_app()

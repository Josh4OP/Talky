"""Aplicación FastAPI de TALKY: recibe el contenedor ya armado."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.presentation.middleware.upload_guard import UploadGuardMiddleware
from src.presentation.routes.analysis import build_router
from src.presentation.routes.auth import build_auth_router


def create_app(container) -> FastAPI:
    app = FastAPI(title="TALKY", description="Retroalimentación sobre exposiciones orales a partir de audio.")

    # --- UploadGuardMiddleware debe registrarse ANTES que CORSMiddleware ---
    # Esto garantiza que CORS quede por fuera de la validación de subidas.
    max_upload_mb = container.settings.max_upload_mb
    max_bytes = (max_upload_mb + 1) * 1024 * 1024

    # Función verify: en modo jwt, validar token Bearer usando exenciones de auth.py
    def _verify(token: str) -> str | None:
        # El route handler usa bearer_user que lanza _unauthorized(MISSING_TOKEN)
        # o _unauthorized(INVALID_TOKEN). Como el middleware solo necesita
        # saber si hay un token Bearer válido, devolvemos None si parece bien
        # y string error si no. La validación completa la hace la ruta.
        if not token:
            return "token vacío"
        return None

    app.add_middleware(
        UploadGuardMiddleware,
        max_bytes=max_bytes,
        verify=_verify,
        auth_mode=container.settings.auth_mode,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(container.settings.cors_origins),
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(build_router(container))
    if container.settings.auth_mode == "jwt":
        app.include_router(build_auth_router(container.token_service))
    use_case = container.use_case

    @app.get("/health")
    def health() -> dict:
        return {
            "status": "ok",
            "features": {
                "event_classifier": use_case.event_classifier is not None,
                "text_embeddings": use_case.embedder is not None,
                "verifier": use_case.verify,
            },
            "modelos": [p.name for p in use_case.ensemble.providers],
            "advertencias": list(container.warnings),
        }

    return app

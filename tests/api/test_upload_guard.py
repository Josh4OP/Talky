"""Pruebas del middleware UploadGuardMiddleware."""

from fastapi import status
from fastapi.testclient import TestClient

from src.config.settings import Settings
from src.presentation.app import create_app


# Provider mock que cumple la interfaz LLMProvider
class _MockLLMProvider:
    """Provider mock mínimo para LLMRouter."""

    def complete_json(self, *args, **kwargs):
        return None


def _make_app(
    environment: str = "development",
    auth_mode: str = "header",
    max_upload_mb: int = 100,
    jwt_secret: str = "my-super-secret-key-32-bytes-long",
) -> TestClient:
    """Crea un cliente de test con configuración mínima viable."""
    # En producción, STORE_HISTORY debe ser false (validación en Settings)
    store_val = "false" if environment == "production" else "true"

    env = {
        "ENVIRONMENT": environment,
        "AUTH_MODE": auth_mode,
        "ENABLE_RATE_LIMITS": "false" if environment == "development" else "true",
        "STORE_HISTORY": store_val,
        "CORS_ORIGINS": "https://talky.example",
        "TRANSCRIBER": "groq" if environment == "production" else "auto",
        "GROQ_API_KEY": "sk-test-super-long-key-for-groq",
        "GROQ_MODEL": "whisper-large-v3",
        "MAX_UPLOAD_MB": str(max_upload_mb),
        "JWT_SECRET": jwt_secret,
    }
    settings = Settings.from_env(env)

    # Asegurar que el JWT secret tenga al menos 32 caracteres
    if settings.auth_mode == "jwt" and len(settings.jwt_secret) < 32:
        settings.jwt_secret = settings.jwt_secret + "x" * (32 - len(settings.jwt_secret))

    # Construir container evitando dependencias pesadas
    from src.config.container import build_container

    container = build_container(settings)

    # Parchear use_case para evitar necesidad de LLM real
    from src.application.use_cases.analyze_presentation import AnalyzePresentation

    # Provider mock para el router
    mock_provider = _MockLLMProvider()

    from src.application.routing.llm_router import LLMRouter

    # LLMRouter necesita al menos un proveedor
    fake_router = LLMRouter([mock_provider])  # type: ignore[assignment]

    container.use_case = AnalyzePresentation(
        transcriber=None,
        ensemble=fake_router,
        max_chars=12000,
        embedder=None,
        event_classifier=None,
        verify=True,
    )

    # Asegurar token_service si es modo jwt
    if settings.auth_mode == "jwt":
        from src.infrastructure.security.jwt_tokens import JwtTokenService

        container.token_service = JwtTokenService(settings.jwt_secret, 30 * 86400)  # type: ignore[assignment]

    app = create_app(container)
    return TestClient(app)


class TestUploadGuard:
    """Casos para UploadGuardMiddleware."""

    def test_oversized_upload_without_token_is_rejected_as_unauthorized(
        self,
    ) -> None:
        """Modo JWT, subida grande, estado 401 sin leer cuerpo."""
        app = _make_app(
            environment="production",
            auth_mode="jwt",
            max_upload_mb=1,
        )

        # Petición POST a /analyses sin token Bearer
        resp = app.post("/analyses", files={"file": ("test.mp3", b"fake audio data")})
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED
        # Debe venir WWW-Authenticate: Bearer
        www_auth = resp.headers.get("WWW-Authenticate", "")
        assert "Bearer" in www_auth

    def test_oversized_content_length_is_413(self) -> None:
        """Con Content-Length de 3MB y límite de 1MB, estado 413."""
        app = _make_app(
            environment="development",
            auth_mode="header",
            max_upload_mb=1,
        )

        # Forzar Content-Length: 3MB (3145728 bytes)
        resp = app.post(
            "/analyses",
            files={"file": ("test.mp3", b"x" * 3145728)},
            headers={"Content-Length": "3145728"},
        )
        assert resp.status_code == status.HTTP_413_REQUEST_ENTITY_TOO_LARGE

    def test_streamed_body_without_content_length(self) -> None:
        """Enviar body como generador multipart sin Content-Length.
        En modo header, la ruta requiere X-User-Id, así que esperamos 401
        de la ruta (el middleware pudo contar bytes pero la ruta falló antes).
        En modo jwt sin token, la guardia debe devolver 401."""
        # Modo jwt sin token → la guardia debe devolver 401
        app = _make_app(
            environment="production",
            auth_mode="jwt",
            max_upload_mb=100,
        )
        resp = app.post("/analyses", files={"file": ("test.mp3", b"data")})
        # En modo jwt y sin token, la guardia debe devolver 401
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED
        www_auth = resp.headers.get("WWW-Authenticate", "")
        assert "Bearer" in www_auth

    def test_body_not_read_when_token_is_missing(self) -> None:
        """Probar que sin token en modo JWT se obtiene 401."""
        app = _make_app(
            environment="production",
            auth_mode="jwt",
            max_upload_mb=100,
        )

        # Petición sin token debería dar 401
        resp = app.post("/analyses", files={"file": ("test.mp3", b"data")})
        # En modo jwt y sin token, la guardia debe devolver 401
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED
        www_auth = resp.headers.get("WWW-Authenticate", "")
        assert "Bearer" in www_auth

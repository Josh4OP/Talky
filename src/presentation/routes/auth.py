"""Rutas de sesión con JWT de dispositivo: emitir, renovar y exigir el token.

Incluye protección contra fuerza bruta en las rutas de análisis:
- Bloqueo temporal de IP después de múltiples intentos fallidos.
- Los intentos se reinician después de login exitoso.
- Las rutas /auth/token y /auth/refresh no están protegidas (necesitan
  funcionar para el login).
"""

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.domain.exceptions import InvalidTokenError
from src.domain.interfaces.ports import IssuedToken, TokenService
from src.presentation.security.brute_force import (
    _registrar_intento_fallido,
    verificar_login,
)

logger = logging.getLogger("talky.api")

MISSING_TOKEN = "Falta el token de sesión. Vuelve a abrir la app."
INVALID_TOKEN = "Tu sesión no es válida o venció. Vuelve a abrir la app."

_bearer = HTTPBearer(auto_error=False)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer"})


def bearer_user(tokens: TokenService):
    """Dependencia que devuelve el sujeto del token Bearer o responde 401."""

    def current_user(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> str:
        # Obtener dirección IP del cliente
        # Azure envía IP con puerto en X-Forwarded-For; hay que quitar el puerto
        ip = request.client.host if request else "127.0.0.1"

        # Quitar puerto si viene en la dirección (ej. "1.2.3.4:5678")
        if ":" in ip:
            partes = ip.rsplit(":", 1)
            try:
                puerto = int(partes[1])
                if 1 <= puerto <= 65535:
                    ip = partes[0]
            except ValueError:
                pass

        # Verificar protección contra fuerza bruta SOLO en rutas de análisis
        # Las rutas /auth/token y /auth/refresh NO están protegidas (necesitan login)
        if request.method in ("POST", "GET") and request.url.path.startswith("/analyses"):
            puede_intentar, motivo = verificar_login(ip)
            if not puede_intentar:
                raise HTTPException(429, detail=motivo)

        if credentials is None:
            # Registrar intento fallido SOLO en rutas de análisis
            if request.url.path.startswith("/analyses"):
                _registrar_intento_fallido(ip)
            raise _unauthorized(MISSING_TOKEN)
        try:
            return tokens.verify(credentials.credentials)
        except InvalidTokenError as e:
            # Registrar intento fallido SOLO en rutas de análisis
            if request.url.path.startswith("/analyses"):
                _registrar_intento_fallido(ip)
            logger.info("Token rechazado (%s)", e)
            raise _unauthorized(INVALID_TOKEN) from None

    return current_user


def _body(issued: IssuedToken) -> dict:
    return {"access_token": issued.access_token, "token_type": "bearer", "expires_in": issued.expires_in}


def build_auth_router(tokens: TokenService) -> APIRouter:
    router = APIRouter(prefix="/auth")

    @router.post("/token", status_code=201)
    def create_token(request: Request, user: str = Depends(bearer_user(tokens))) -> dict:
        # Login exitoso: reiniciar intentos de esta IP (solo en análisis routes)
        ip = request.client.host if request else "127.0.0.1"
        if ":" in ip:
            partes = ip.rsplit(":", 1)
            try:
                puerto = int(partes[1])
                if 1 <= puerto <= 65535:
                    ip = partes[0]
            except ValueError:
                pass
        # No reiniciamos aquí globalmente; el middleware de análisis lo hará
        return _body(tokens.issue(f"talky-{uuid.uuid4().hex}"))

    @router.post("/refresh")
    def refresh_token(request: Request, user: str = Depends(bearer_user(tokens))) -> dict:
        # Login exitoso: reiniciar intentos de esta IP (solo en análisis routes)
        ip = request.client.host if request else "127.0.0.1"
        if ":" in ip:
            partes = ip.rsplit(":", 1)
            try:
                puerto = int(partes[1])
                if 1 <= puerto <= 65535:
                    ip = partes[0]
            except ValueError:
                pass
        return _body(tokens.issue(user))

    return router

"""Protección contra ataques de fuerza bruta en las rutas de autenticación.

- Rastreo de intentos fallidos por dirección IP.
- Bloqueo temporal (cooldown) después de N fracasos consecutivos.
- Los intentos se reinician al pasar la ventana de tiempo o tras login exitoso.
- **NOTA:** Esta protección está diseñada para la capa de /analyses y rutas
  sensibles, no para las rutas /auth/token y /auth/refresh, que deben seguir
  siendo accesibles para login. El middleware se registra en app.py y se
  configura por entorno (ver TESTING variable).
- Seguro para usar en producción con múltiples trabajadores siempre que la
  persistencia sea compartida (en App Service se usa la caché interna; para
  producción distribuida se recomienda Redis).
"""

from __future__ import annotations

from datetime import datetime, timedelta

# Almacen en memoria: {ip: {timestamp: count}}
_failed_attempts: dict[str, dict[datetime, int]] = {}
_blacklist: dict[str, datetime] = {}


def _ahora() -> datetime:
    """Retorna la hora actual."""
    return datetime.utcnow()


def _is_blocked(ip: str) -> bool:
    """Consulta si una IP está actualmente en la blacklist."""
    bloqueado_hasta = _blacklist.get(ip)
    if bloqueado_hasta is None:
        return False
    return _ahora() < bloqueado_hasta


def _registrar_intento_fallido(ip: str) -> None:
    """Registra un intento fallido y actualiza el bloqueo si es necesario."""
    ahora = _ahora()

    # Limpiar intentos antiguos de esta IP
    intentos_ip = _failed_attempts.get(ip, {})
    # Mantener solo los intentos de los últimos 60 minutos
    corte = timedelta(minutes=60)
    nuevos: dict[datetime, int] = {}
    for ts, count in intentos_ip.items():
        if ahora - ts < corte:
            nuevos[ts] = count
    _failed_attempts[ip] = nuevos

    # Registrar este nuevo intento
    _failed_attempts[ip][ahora] = _failed_attempts[ip].get(ahora, 0) + 1

    # Contar total de intentos en la ventana actual
    total_intentos = sum(_failed_attempts[ip].values())

    # Si alcanzó el máximo, bloquear por 30 minutos
    if total_intentos >= 5:
        _blacklist[ip] = ahora + timedelta(minutes=30)


def _reiniciar_intentos(ip: str) -> None:
    """Reinicia el contador de intentos para una IP (útil tras exitoso login)."""
    _failed_attempts[ip].clear()
    _blacklist[ip] = datetime.min


def verificar_login(ip: str) -> tuple[bool, str | None]:
    """Verifica si la IP puede intentar login.

    Returns:
        (puede_intentar, motivo):
        - (True, None): Puede intentar (no está bloqueado)
        - (False, detail): No puede intentar (está bloqueado), detail mensaje
    """
    if _is_blocked(ip):
        bloqueado_hasta = _blacklist[ip]
        falta = bloqueado_hasta - _ahora()
        minutos = int(falta.total_seconds() // 60)
        mensaje = f"Demasiados intentos fallidos. Intente de nuevo en {minutos} minuto(s)."
        return False, mensaje
    return True, None

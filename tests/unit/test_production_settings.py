"""Pruebas de configuración de producción para TALKY."""

import pytest

from src.config.settings import Settings

SAFE = {
    "ENVIRONMENT": "production",
    "AUTH_MODE": "jwt",
    "CORS_ORIGINS": "https://talky.example",
    "ENABLE_RATE_LIMITS": "true",
    "TRANSCRIBER": "groq",
    "STORE_HISTORY": "false",
}


def test_safe_production_settings_load():
    assert Settings.from_env(SAFE).environment == "production"


@pytest.mark.parametrize(
    "var,value",
    [
        ("AUTH_MODE", "header"),
        ("CORS_ORIGINS", "*"),
        ("ENABLE_RATE_LIMITS", "false"),
        ("TRANSCRIBER", "auto"),
        ("STORE_HISTORY", "true"),
    ],
)
def test_unsafe_production_settings_are_rejected(var, value):
    with pytest.raises(ValueError, match=var):
        Settings.from_env({**SAFE, var: value})


def test_development_keeps_permissive_defaults():
    settings = Settings.from_env({})
    assert (settings.auth_mode, settings.enable_rate_limits) == ("header", False)


def test_proxy_hops_accepts_zero_and_rejects_negative():
    assert Settings.from_env({"TRUSTED_PROXY_HOPS": "0"}).trusted_proxy_hops == 0
    with pytest.raises(ValueError, match="TRUSTED_PROXY_HOPS"):
        Settings.from_env({"TRUSTED_PROXY_HOPS": "-1"})

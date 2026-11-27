"""Settings from .env + YAML config files. Loaded once at startup (see main.py)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "config"
VERSION = "0.1.0-m0"


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def _env_bool(name: str, default: bool = False) -> bool:
    raw = _env(name, "1" if default else "0").lower()
    return raw in {"1", "true", "yes", "on"}


def _load_yaml(name: str) -> dict[str, Any]:
    path = CONFIG_DIR / name
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _resolve(path_str: str) -> Path:
    p = Path(path_str)
    return p if p.is_absolute() else (ROOT / p)


@dataclass
class Settings:
    port: int
    db_path: Path
    capture_mode: bool
    capture_dir: Path
    hook_secret: str
    admin_token: str
    model_path: Path
    dry_run_sms: bool
    ussd_short_code: str
    ledger_mode: str
    glance_mode: str
    glance_seed: bool
    thresholds: dict[str, Any] = field(default_factory=dict)
    messages: dict[str, Any] = field(default_factory=dict)
    prefixes: dict[str, Any] = field(default_factory=dict)
    version: str = VERSION

    @property
    def request_timeout_s(self) -> float:
        return float(self.thresholds.get("request_timeout_ms", 1500)) / 1000.0


def load_settings() -> Settings:
    # Real environment variables win over .env (override=False), so tests can set them.
    load_dotenv(ROOT / ".env", override=False)
    return Settings(
        port=int(_env("PORT", "8000") or 8000),
        db_path=_resolve(_env("DB_PATH", "./payguard.db") or "./payguard.db"),
        capture_mode=_env_bool("CAPTURE_MODE", True),
        capture_dir=_resolve(_env("CAPTURE_DIR", "./captures") or "./captures"),
        hook_secret=_env("PAYGUARD_HOOK_SECRET"),
        admin_token=_env("ADMIN_TOKEN", "change-me"),
        model_path=_resolve(_env("MODEL_PATH", "./models/payguard_gbt.joblib") or "./models/payguard_gbt.joblib"),
        dry_run_sms=_env_bool("DRY_RUN_SMS", True),
        ussd_short_code=_env("USSD_SHORT_CODE", "*789#"),
        ledger_mode=_env("LEDGER_MODE", "local") or "local",
        glance_mode=_env("GLANCE_MODE", "mock") or "mock",
        glance_seed=_env_bool("GLANCE_SEED", False),
        thresholds=_load_yaml("thresholds.yaml"),
        messages=_load_yaml("messages.yaml"),
        prefixes=_load_yaml("prefixes.yaml"),
    )

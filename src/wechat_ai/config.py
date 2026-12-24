"""Paths and settings. Private values live in STATE/config.toml, never in the repo."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

STATE = Path(os.environ.get("WECHAT_AI_STATE", Path.home() / "Library/Application Support/wechat_ai"))
DESKTOP = Path.home() / "Desktop"
# Private cache dirs that must never be read into prompts or git.
EXCLUDE = ("node_modules", ".venv", "third_party", "local-records", ".git", "offer letter")


@lru_cache
def _conf() -> dict:
    p = STATE / "config.toml"
    return tomllib.loads(p.read_text()) if p.exists() else {}


@dataclass(frozen=True)
class Contact:
    role: str          # stable id, e.g. "dad"
    name: str          # WeChat remark/nickname to resolve
    relation: str      # how the assistant addresses them, e.g. "爸爸"
    style: str         # a key in brain.STYLE, e.g. "persuasive"


def contacts() -> list[Contact]:
    return [Contact(**c) for c in _conf().get("contacts", [])]


def sources() -> tuple[str, ...]:
    """Desktop folder names to index as the owner's knowledge base."""
    return tuple(_conf().get("knowledge", {}).get("sources", []))


def report_hour() -> int | None:
    """Local hour of the daily report. None (the default) means no reports."""
    h = _conf().get("daily_report", {}).get("hour")
    return h if isinstance(h, int) and 0 <= h <= 23 else None


MODEL = os.environ.get("WECHAT_AI_MODEL") or _conf().get("model", "gpt-6.2-sol")
TRANSCRIBE_MODEL = os.environ.get("WECHAT_AI_STT") or _conf().get("stt_model", "gpt-4o-transcribe")


def openai_key() -> str:
    env = os.environ.get("OPENAI_API_KEY")
    return env.strip() if env else (STATE / "openai_key").read_text().strip()

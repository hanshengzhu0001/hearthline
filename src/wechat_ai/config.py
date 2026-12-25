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


def briefing(role: str) -> str:
    """What the owner wrote in STATE/briefing/ROLE.md for this person to hear: plans, people, news."""
    p = STATE / "briefing" / f"{role}.md"
    return p.read_text(encoding="utf-8")[:6000] if p.exists() else ""


def report_hour() -> int | None:
    """Local hour of the daily report. None (the default) means no reports."""
    h = _conf().get("daily_report", {}).get("hour")
    return h if isinstance(h, int) and 0 <= h <= 23 else None


def calls() -> tuple[tuple[str, ...], int]:
    """Roles whose voice calls may be answered, and how long to let it ring for the owner first."""
    c = _conf().get("calls", {})
    return tuple(c.get("roles", [])), max(5, int(c.get("ring_seconds", 15)))


def voice_replies() -> tuple[str, ...]:
    """Roles who get voice messages instead of text."""
    return tuple(_conf().get("voice_replies", {}).get("roles", []))


def call_voice() -> dict:
    """voice_sample (a WAV in STATE/voice) and voice_text (its words) select the owner's own voice, made on
    this Mac. Otherwise `voice` names a stock voice."""
    return {k: v for k, v in _conf().get("calls", {}).items() if k in ("voice", "voice_sample", "voice_text")}


MODEL = os.environ.get("WECHAT_AI_MODEL") or _conf().get("model", "gpt-6.2-sol")
TRANSCRIBE_MODEL = os.environ.get("WECHAT_AI_STT") or _conf().get("stt_model", "gpt-4o-transcribe")

TTS_MODEL = os.environ.get("WECHAT_AI_TTS") or _conf().get("tts_model", "gpt-4o-mini-tts")  # retires 2027-01-06


def openai_key() -> str:
    env = os.environ.get("OPENAI_API_KEY")
    return env.strip() if env else (STATE / "openai_key").read_text().strip()

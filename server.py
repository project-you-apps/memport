#!/usr/bin/env python3
"""Proto-Memport v0.2: Live Local-Pilot Air Traffic Control & Managing Editor Deck.

Zero external dependencies (Python 3 stdlib + optional numpy for direct read-only
.cart.npz inspection).

Port: http://127.0.0.1:8350 (default)
Connects to:
  - Membot testbed MCP server: http://127.0.0.1:8250/mcp
  - Local Ollama server:       http://127.0.0.1:11434

v0.2 capabilities:
  - Live Local Ollama Pilots (defaults to gemma4:latest, per-bay selectable model,
    single-GPU queue lock with HOLDING_GPU status + breather cooldown so concurrent
    takeoffs never thrash VRAM or trip the UPS)
  - Full Bay Lifecycle: [+ Dock Agent], [Take Off], [Land], [Clear Bay], per-bay
    model selector, capabilities, and optional Auto-Claim toggle
  - Atomic Job Tickets (OPEN -> CLAIMED -> DONE) so agents or humans can post tasks
    and idle matching/generalist bays can self-claim and fulfill them
  - Intra-Agent Comms & Steering Bus ([Encourage], [Elaborate], [Order], [Question],
    [Reply], [Handoff]) with red/yellow/green/blue priority + Ack/Resolve
  - Real Newsroom flight tools: live HN Algolia AI headlines for Researcher, upstream
    Membox context reads for Analyst/Journalist, attributed Membox imprints, and
    automatic .md + .email.html draft export for Journalist
  - Per-bay live Flight Log + Antigravity transcript tailer + Cart/Hot-Stack inspector
"""

from __future__ import annotations

import argparse
import base64
from contextlib import contextmanager
import html
from html.parser import HTMLParser
import hmac
import http.client
from http.cookies import SimpleCookie
import io
import json
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse

# Fail-closed security invariant: Memport refuses to start if secret_guard cannot load.
try:
    import secret_guard as _SECRET_GUARD
except Exception as _sg_exc:
    raise SystemExit(
        f"FATAL: secret_guard.py failed to load ({_sg_exc}). "
        "Memport refuses to start without fail-closed credential protection."
    ) from _sg_exc


def _guard_redact(text: str) -> tuple[str, str]:
    if not text:
        return text, ""
    res = _SECRET_GUARD.guard_text(text, mode="redact")
    return res.clean_text, res.summary


def _has_secret_credential(text: str) -> bool:
    if not text:
        return False
    return bool(_SECRET_GUARD.has_secrets(text))
import urllib.request
from datetime import datetime, timezone
from email.utils import format_datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET

try:
    import numpy as np  # type: ignore
except ImportError:
    np = None


HERE = Path(__file__).resolve().parent


def load_local_env(override: bool = False) -> dict[str, Any]:
    """Safely load local .env / .env.local files without ever logging or exposing secret values."""
    loaded_files: list[str] = []
    loaded_keys: list[str] = []
    for fname in (".env", ".env.local"):
        ep = HERE / fname
        if not ep.exists() or not ep.is_file():
            continue
        try:
            raw = ep.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        loaded_files.append(fname)
        for line in raw.splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            if s.startswith("export "):
                s = s[7:].strip()
            k, v = s.split("=", 1)
            k = k.strip()
            v = v.strip()
            if not k or not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", k):
                continue
            if len(v) >= 2 and ((v[0] == v[-1] == '"') or (v[0] == v[-1] == "'")):
                v = v[1:-1]
            if override or not os.environ.get(k):
                os.environ[k] = v
                loaded_keys.append(k)
    return {"files": loaded_files, "keys_count": len(set(loaded_keys))}


load_local_env(override=False)
_HAS_PARENT_CARTS = (HERE.parent / "cartridges").exists()
TESTBED_DIR = Path(os.environ["MEMPORT_WORKSPACE_DIR"]).resolve() if os.environ.get("MEMPORT_WORKSPACE_DIR") else (HERE.parent if _HAS_PARENT_CARTS else HERE)
CARTRIDGES_DIR = Path(os.environ["MEMPORT_CARTRIDGES_DIR"]).resolve() if os.environ.get("MEMPORT_CARTRIDGES_DIR") else (HERE.parent / "cartridges" if _HAS_PARENT_CARTS else HERE / "cartridges")
DRAFTS_DIR = Path(os.environ["MEMPORT_DRAFTS_DIR"]).resolve() if os.environ.get("MEMPORT_DRAFTS_DIR") else (HERE / "drafts")
DB_PATH = Path(os.environ["MEMPORT_DB_PATH"]).resolve() if os.environ.get("MEMPORT_DB_PATH") else (HERE / "memport_bus.db")
BRAIN_DIR = Path(os.environ["MEMPORT_BRAIN_DIR"]).resolve() if os.environ.get("MEMPORT_BRAIN_DIR") else (Path.home() / ".gemini" / "antigravity" / "brain")
MD_TO_EMAIL = Path(os.environ["MEMPORT_MD_TO_EMAIL"]).resolve() if os.environ.get("MEMPORT_MD_TO_EMAIL") else None

DEFAULT_PORT = int(os.environ.get("MEMPORT_PORT", "8350"))
DEFAULT_MEMBOT_URL = os.environ.get("MEMPORT_MEMBOT_URL", "http://127.0.0.1:8250/mcp")
DEFAULT_MEMBOT_API_KEY = os.environ.get("MEMBOT_API_KEY", "").strip()
DEFAULT_MEMBRAINE_URL = os.environ.get("MEMPORT_MEMBRAINE_URL", "http://127.0.0.1:8300/sse")
DEFAULT_OLLAMA_URL = os.environ.get("MEMPORT_OLLAMA_URL", "http://127.0.0.1:11434")
DEFAULT_MODEL = os.environ.get("MEMPORT_DEFAULT_MODEL", "gemma4:latest")

# Dual-token RBAC auth (v0.9.10):
#   - Operator token (human / Controller's Chair): full ATC authority (clear gates, toggle hold_gate/local_only/HOLD ALL,
#     edit hangar/bays/blueprints/resources/editor settings, delete resources, open browser UI session).
#   - Agent token (MCP / automated agents): read state/drafts, post/claim tickets, send cues, launch ungated bays;
#     CANNOT clear Hold-at-Gate, weaken hold_gate/local_only, toggle HOLD ALL, or mutate hangar/bay/editor config.
_ENV_OPERATOR_TOKEN = (os.environ.get("MEMPORT_OPERATOR_TOKEN") or os.environ.get("MEMPORT_API_TOKEN") or "").strip()
_LEGACY_API_TOKEN_PROMOTED = bool(not os.environ.get("MEMPORT_OPERATOR_TOKEN", "").strip() and os.environ.get("MEMPORT_API_TOKEN", "").strip())
MEMPORT_OPERATOR_TOKEN = _ENV_OPERATOR_TOKEN or secrets.token_urlsafe(32)
MEMPORT_AUTH_TOKEN = MEMPORT_OPERATOR_TOKEN  # backwards-compatible internal alias
MEMPORT_OPERATOR_TOKEN_SOURCE = (
    "env (MEMPORT_OPERATOR_TOKEN)" if os.environ.get("MEMPORT_OPERATOR_TOKEN", "").strip()
    else ("env (LEGACY MEMPORT_API_TOKEN — migrate!)" if _LEGACY_API_TOKEN_PROMOTED else "ephemeral per-launch")
)
_ENV_AGENT_TOKEN = os.environ.get("MEMPORT_AGENT_TOKEN", "").strip()
if _ENV_AGENT_TOKEN and hmac.compare_digest(_ENV_AGENT_TOKEN, MEMPORT_OPERATOR_TOKEN):
    raise SystemExit(
        "FATAL: MEMPORT_AGENT_TOKEN must be distinct from MEMPORT_OPERATOR_TOKEN / MEMPORT_API_TOKEN. "
        "Memport refuses to start when human operator and agent credentials collapse to the same token."
    )
MEMPORT_AGENT_TOKEN = _ENV_AGENT_TOKEN or secrets.token_urlsafe(32)
while hmac.compare_digest(MEMPORT_AGENT_TOKEN, MEMPORT_OPERATOR_TOKEN):
    MEMPORT_AGENT_TOKEN = secrets.token_urlsafe(32)
MEMPORT_AGENT_TOKEN_SOURCE = "env (MEMPORT_AGENT_TOKEN)" if _ENV_AGENT_TOKEN else "ephemeral per-launch"
MEMPORT_TOKEN_FILE = Path(os.environ["MEMPORT_TOKEN_FILE"]).resolve() if os.environ.get("MEMPORT_TOKEN_FILE") else (DB_PATH.parent / ".memport-tokens.json")
MEMPORT_AUTH_PRINCIPAL = os.environ.get("MEMPORT_PRINCIPAL", "").strip() or "Managing Editor"
MEMPORT_AGENT_PRINCIPAL = os.environ.get("MEMPORT_AGENT_PRINCIPAL", "").strip() or "Automated Agent"
ALLOWED_SHARED_DOCS: frozenset[str] = frozenset({"MEMPORT-ROADMAP.md", "PENDING-FEATURES.md", "README.md"})
ALLOWED_EXTERNAL_EDITORS: frozenset[str] = frozenset({"system", "notepad++", "vscode", "notepad"})


def write_runtime_token_file(display_host: str, port: int) -> Path:
    """Persist runtime Operator & Agent tokens to an owner-only (0600) local file instead of stdout/Docker logs."""
    MEMPORT_TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        {
            "version": "0.9.11",
            "written_at": utc_now(),
            "pid": os.getpid(),
            "operator_url": f"http://{display_host}:{port}/?token={MEMPORT_OPERATOR_TOKEN}",
            "operator_token": MEMPORT_OPERATOR_TOKEN,
            "operator_source": MEMPORT_OPERATOR_TOKEN_SOURCE,
            "agent_token": MEMPORT_AGENT_TOKEN,
            "agent_source": MEMPORT_AGENT_TOKEN_SOURCE,
            "mcp_endpoint": f"http://{display_host}:{port}/mcp",
        },
        indent=2,
    ).encode("utf-8")
    if os.name != "nt":
        fd = os.open(str(MEMPORT_TOKEN_FILE), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.write(fd, payload)
        finally:
            os.close(fd)
        try:
            os.chmod(MEMPORT_TOKEN_FILE, 0o600)
        except Exception:
            pass
    else:
        MEMPORT_TOKEN_FILE.write_bytes(payload)
        user_acct = (os.environ.get("USERNAME") or "").strip()
        if user_acct:
            try:
                subprocess.run(
                    ["icacls", str(MEMPORT_TOKEN_FILE), "/inheritance:r", "/grant:r", f"{user_acct}:(R,W)"],
                    capture_output=True,
                    timeout=5,
                    check=False,
                )
            except Exception:
                pass
    return MEMPORT_TOKEN_FILE
_SERVER_PORT_ACTIVE = DEFAULT_PORT
GPU_COOLDOWN_SECONDS = 3.0
MCP_PROTOCOL_VERSION = "2025-03-26"

VALID_RESOURCE_SCOPES = ("everyone", "team", "bay", "user")
VALID_RESOURCE_KINDS = ("url", "file", "dir", "tool", "connector", "note")
ALL_PILOT_TOOLS = ("rss_wire", "web_search", "paper_search", "repo_scan", "cf_image_gen", "membraine_read", "hn_comments", "weather", "resources_read", "membox_read", "membox_write", "draft_export")
DEFAULT_TOOLS_BY_ROLE: dict[str, list[str]] = {
    "researcher": ["rss_wire", "web_search", "paper_search", "membraine_read", "hn_comments", "weather", "resources_read", "membox_read", "membox_write"],
    "analyst": ["resources_read", "membox_read", "membox_write"],
    "journalist": ["resources_read", "membox_read", "membox_write", "draft_export"],
    "generalist": ["web_search", "weather", "resources_read", "membox_read", "membox_write"],
}

VALID_CONDITIONS = ("red", "yellow", "green", "blue")
CONDITION_RANK = {"red": 0, "yellow": 1, "green": 2, "blue": 3}

VALID_TEAM_MODES = ("manual", "auto", "autopilot")
FUEL_PRESETS: dict[str, int] = {
    "brief": 640,
    "standard": 1536,
    "feature": 3072,
    "deep": 4096,
}
FUEL_ORDER = ("brief", "standard", "feature", "deep")


def _next_fuel_preset(cur: str) -> str:
    c = (cur or "standard").strip().lower()
    if c in FUEL_ORDER:
        idx = FUEL_ORDER.index(c)
        return FUEL_ORDER[min(len(FUEL_ORDER) - 1, idx + 1)]
    return "feature"

DEFAULT_TEAMS = [
    {
        "team_id": "ai-newsroom",
        "label": "AI Newsroom",
        "description": "Researcher → Analyst → Journalist editorial relay over shared Membot cartridges",
        "mode": "auto",
        "stage_order": ["ai-researcher", "ai-analyst", "ai-journalist"],
        "max_followups": 2,
    }
]

# Safety-First Mission Blueprints (Starter Team + Scoped Resource Templates)
# Always err toward safety: pre-armed Hold at Gate on outbound/write stages, read-only intake, USER-ONLY private locks!
MISSION_BLUEPRINTS: list[dict[str, Any]] = [
    {
        "blueprint_id": "ai-newsroom",
        "label": "AI Newsroom",
        "icon": "📰",
        "safety_note": "Read-only web/RSS intake; local Markdown drafts + optional RSS broadcast.",
        "description": "Flagship 3-stage editorial relay (Researcher → Analyst → Journalist) with live RSS wire, Membraine primary-source reader, and Masthead.",
        "team_id": "ai-newsroom",
        "mode": "auto",
        "max_followups": 2,
        "shared_cart_id": "",
        "pilots": [
            {"bay_id": "ai-researcher", "label": "AI News Researcher", "role": "researcher", "model": "qwen2.5:14b", "cart_id": "newsroom-research", "fuel_preset": "standard", "hold_gate": False, "auto_claim": False, "tools": ["rss_wire", "web_search", "membraine_read", "hn_comments", "weather", "resources_read", "membox_read", "membox_write"]},
            {"bay_id": "ai-analyst", "label": "Industry Analyst", "role": "analyst", "model": "qwen2.5:14b", "cart_id": "newsroom-analysis", "fuel_preset": "standard", "hold_gate": False, "auto_claim": False, "tools": ["resources_read", "membox_read", "membox_write"]},
            {"bay_id": "ai-journalist", "label": "Blogger / Journalist", "role": "journalist", "model": "gemma4:latest", "cart_id": "newsroom-drafts", "fuel_preset": "feature", "hold_gate": False, "auto_claim": False, "tools": ["resources_read", "membox_read", "membox_write", "draft_export"]},
        ],
        "resources": [
            {"scope_type": "team", "scope_id": "ai-newsroom", "kind": "file", "label": "Memport Living Roadmap", "uri": "MEMPORT-ROADMAP.md", "notes": "Shared editorial & product reference"},
        ],
    },
    {
        "blueprint_id": "personal-assistant",
        "label": "Personal Assistant & Inbox Organizer",
        "icon": "📬",
        "safety_note": "SAFETY FIRST: Read-only inbox triage, 🔒 USER-ONLY private rules, and 🚦 Hold at Gate PRE-ARMED before Reply Drafter!",
        "description": "Organizes daily priorities and drafts replies while pausing at a mandatory Hold at Gate before any outbound message.",
        "team_id": "personal-assistant",
        "mode": "auto",
        "max_followups": 1,
        "shared_cart_id": "team-personal-assistant",
        "pilots": [
            {"bay_id": "inbox-triager", "label": "Inbox Triager", "role": "researcher", "model": "qwen2.5:7b", "cart_id": "pa-triage", "fuel_preset": "brief", "hold_gate": False, "auto_claim": False, "tools": ["resources_read", "membox_read", "membox_write"]},
            {"bay_id": "day-planner", "label": "Daily Priority Planner", "role": "analyst", "model": "qwen2.5:14b", "cart_id": "pa-planner", "fuel_preset": "standard", "hold_gate": False, "auto_claim": False, "tools": ["weather", "resources_read", "membox_read", "membox_write"]},
            {"bay_id": "reply-drafter", "label": "Reply Drafter (Gated)", "role": "journalist", "model": "gemma4:latest", "cart_id": "pa-drafts", "fuel_preset": "standard", "hold_gate": True, "auto_claim": False, "tools": ["resources_read", "membox_read", "membox_write", "draft_export"]},
        ],
        "resources": [
            {"scope_type": "team", "scope_id": "personal-assistant", "kind": "connector", "label": "Gmail Connector (Read-Only Triage)", "uri": "connector://gmail?mode=readonly", "notes": "Placeholder connector — read-only inbox triage until explicitly authorized"},
            {"scope_type": "team", "scope_id": "personal-assistant", "kind": "connector", "label": "Google Calendar Connector", "uri": "connector://gcal?mode=readonly", "notes": "Placeholder connector — read daily schedule & conflicts"},
            {"scope_type": "user", "scope_id": "managing-editor", "kind": "note", "label": "Personal VIP & Tone Preferences", "uri": "local://pa-private-preferences", "notes": "🔒 USER ONLY by default — keep private until you explicitly scope to Team"},
        ],
    },
    {
        "blueprint_id": "office-manager",
        "label": "Office Manager / Ops Desk",
        "icon": "🗂",
        "safety_note": "SAFETY FIRST: Shared Ops Blackboard, scoped Drive/Sheets/OpenOffice slots, and 🚦 Hold at Gate PRE-ARMED on Status Reporter!",
        "description": "Claims incoming office/ops Job Tickets, organizes docs & spreadsheets, and prepares gated executive status rollups.",
        "team_id": "office-manager",
        "mode": "auto",
        "max_followups": 1,
        "shared_cart_id": "team-office-manager",
        "pilots": [
            {"bay_id": "ops-intake", "label": "Ops Intake Clerk", "role": "generalist", "model": "qwen2.5:7b", "cart_id": "ops-intake", "fuel_preset": "brief", "hold_gate": False, "auto_claim": True, "tools": ["web_search", "weather", "resources_read", "membox_read", "membox_write"]},
            {"bay_id": "docs-clerk", "label": "Docs & Sheets Coordinator", "role": "analyst", "model": "qwen2.5:14b", "cart_id": "ops-docs", "fuel_preset": "standard", "hold_gate": False, "auto_claim": False, "tools": ["resources_read", "membox_read", "membox_write"]},
            {"bay_id": "ops-reporter", "label": "Status Reporter (Gated)", "role": "journalist", "model": "gemma4:latest", "cart_id": "ops-reports", "fuel_preset": "standard", "hold_gate": True, "auto_claim": False, "tools": ["resources_read", "membox_read", "membox_write", "draft_export"]},
        ],
        "resources": [
            {"scope_type": "team", "scope_id": "office-manager", "kind": "connector", "label": "Google Drive / Sheets Connector", "uri": "connector://gdrive-sheets", "notes": "Placeholder connector for shared ops trackers & docs"},
            {"scope_type": "team", "scope_id": "office-manager", "kind": "connector", "label": "OpenOffice / LibreOffice Workspace", "uri": "connector://openoffice-local", "notes": "Local document & spreadsheet bridge"},
            {"scope_type": "user", "scope_id": "managing-editor", "kind": "note", "label": "Ops Approval Thresholds", "uri": "local://ops-approval-rules", "notes": "🔒 USER ONLY by default — financial/vendor approval guardrails"},
        ],
    },
    {
        "blueprint_id": "repo-cartographer",
        "label": "Repo Cartographer & Tribal-Memory Builder",
        "icon": "🧭",
        "safety_note": "SAFETY FIRST: Read-only codebase exploration, persistent repo-memory cart with Why Notes, and 🚦 Hold at Gate ARMED before ADR/Doc export!",
        "description": "Maps unfamiliar repositories into permanent Membot tribal memory (architecture notes, edge-case gotchas, and Why Notes) reusable across Antigravity, Claude Code, and local models.",
        "team_id": "repo-cartographer",
        "mode": "auto",
        "max_followups": 2,
        "shared_cart_id": "team-repo-memory",
        "pilots": [
            {"bay_id": "code-scout", "label": "Codebase Scout", "role": "researcher", "model": "qwen2.5:14b", "cart_id": "repo-scout", "fuel_preset": "standard", "hold_gate": False, "auto_claim": False, "tools": ["repo_scan", "web_search", "resources_read", "membox_read", "membox_write"]},
            {"bay_id": "arch-analyst", "label": "Architecture & Gotcha Analyst", "role": "analyst", "model": "qwen2.5:14b", "cart_id": "repo-arch", "fuel_preset": "standard", "hold_gate": False, "auto_claim": False, "tools": ["repo_scan", "resources_read", "membox_read", "membox_write"]},
            {"bay_id": "adr-writer", "label": "ADR & Onboarding Writer (Gated)", "role": "journalist", "model": "gemma4:latest", "cart_id": "repo-docs", "fuel_preset": "feature", "hold_gate": True, "auto_claim": False, "tools": ["resources_read", "membox_read", "membox_write", "draft_export"]},
        ],
        "resources": [
            {"scope_type": "team", "scope_id": "repo-cartographer", "kind": "dir", "label": "Target Codebase Directory", "uri": ".", "notes": "Read-only scoped repo directory for repo_scan"},
            {"scope_type": "user", "scope_id": "managing-editor", "kind": "note", "label": "Private Security / Secret Handling Rules", "uri": "local://repo-security-rules", "notes": "🔒 USER ONLY by default — never expose tokens or secrets to worker prompts"},
        ],
    },
    {
        "blueprint_id": "tech-scout-cc",
        "label": "Tech Radar → Concept Cluster Builder",
        "icon": "🧠",
        "safety_note": "Read-only ArXiv / HN / Web scouting via Membraine prompt-injection scanner; distills findings into a permanent searchable Concept Cluster cart!",
        "description": "Tracks papers, GitHub repos, and HN threads, fact-checks benchmarks via primary sources, and synthesizes durable Concept Cluster notes for future coding & research sessions.",
        "team_id": "tech-scout-cc",
        "mode": "auto",
        "max_followups": 2,
        "shared_cart_id": "cc-tech-radar",
        "pilots": [
            {"bay_id": "radar-scout", "label": "ArXiv / HN / Web Scout", "role": "researcher", "model": "qwen2.5:14b", "cart_id": "radar-leads", "fuel_preset": "standard", "hold_gate": False, "auto_claim": False, "tools": ["rss_wire", "web_search", "membraine_read", "hn_comments", "resources_read", "membox_read", "membox_write"]},
            {"bay_id": "claim-verifier", "label": "Benchmark & Claim Fact-Checker", "role": "analyst", "model": "qwen2.5:14b", "cart_id": "radar-verified", "fuel_preset": "standard", "hold_gate": False, "auto_claim": False, "tools": ["membraine_read", "hn_comments", "resources_read", "membox_read", "membox_write"]},
            {"bay_id": "cc-synthesizer", "label": "Concept Cluster Synthesizer", "role": "journalist", "model": "gemma4:latest", "cart_id": "cc-tech-radar", "fuel_preset": "feature", "hold_gate": False, "auto_claim": False, "tools": ["resources_read", "membox_read", "membox_write", "draft_export"]},
        ],
        "resources": [
            {"scope_type": "team", "scope_id": "tech-scout-cc", "kind": "url", "label": "Hacker News Frontpage", "uri": "https://news.ycombinator.com/", "notes": "Primary developer & AI engineering discussion wire"},
            {"scope_type": "team", "scope_id": "tech-scout-cc", "kind": "note", "label": "Concept Cluster Format Guide", "uri": "local://cc-format-guide", "notes": "Structure each finding as an atomic CC-XX note with exact URLs and Why Notes"},
        ],
    },
    {
        "blueprint_id": "polymath-lab",
        "label": "Polymath Research Colloquium (6-Agent Seminar)",
        "icon": "🔬",
        "safety_note": "RIGOR FIRST: Independent Round-1 position memos (anti-groupthink), live arXiv + OpenAlex citation grounding, and 🚦 Hold at Gate ARMED before PI Abstract Synthesis!",
        "description": "5 domain scientists (Linguistics, AI/ML, Physics, Mathematics, Music Theory) independently stress-test a unifying hypothesis using real arXiv/OpenAlex literature, then a Project Manager / PI synthesizes a working paper abstract + falsifiability tests.",
        "team_id": "polymath-lab",
        "mode": "auto",
        "max_followups": 1,
        "shared_cart_id": "team-polymath-lab",
        "pilots": [
            {"bay_id": "poly-linguist", "label": "Linguistics Specialist", "role": "researcher", "model": "qwen2.5:14b", "cart_id": "poly-linguist", "fuel_preset": "standard", "hold_gate": False, "auto_claim": False, "tools": ["paper_search", "web_search", "resources_read", "membox_read", "membox_write"]},
            {"bay_id": "poly-aiml", "label": "AI / ML Specialist", "role": "researcher", "model": "qwen2.5:14b", "cart_id": "poly-aiml", "fuel_preset": "standard", "hold_gate": False, "auto_claim": False, "tools": ["paper_search", "web_search", "resources_read", "membox_read", "membox_write"]},
            {"bay_id": "poly-physicist", "label": "Physics Specialist", "role": "researcher", "model": "qwen2.5:14b", "cart_id": "poly-physicist", "fuel_preset": "standard", "hold_gate": False, "auto_claim": False, "tools": ["paper_search", "web_search", "resources_read", "membox_read", "membox_write"]},
            {"bay_id": "poly-math", "label": "Mathematics Specialist", "role": "researcher", "model": "qwen2.5:14b", "cart_id": "poly-math", "fuel_preset": "standard", "hold_gate": False, "auto_claim": False, "tools": ["paper_search", "web_search", "resources_read", "membox_read", "membox_write"]},
            {"bay_id": "poly-music", "label": "Music Theory Specialist", "role": "researcher", "model": "gemma4:latest", "cart_id": "poly-music", "fuel_preset": "standard", "hold_gate": False, "auto_claim": False, "tools": ["paper_search", "web_search", "resources_read", "membox_read", "membox_write"]},
            {"bay_id": "poly-pi", "label": "Project Manager / PI Synthesizer", "role": "journalist", "model": "gemma4:latest", "cart_id": "poly-abstracts", "fuel_preset": "feature", "hold_gate": True, "auto_claim": False, "tools": ["paper_search", "resources_read", "membox_read", "membox_write", "draft_export"]},
        ],
        "resources": [
            {"scope_type": "team", "scope_id": "polymath-lab", "kind": "file", "label": "Seed Transcript: Hyperdimensional Embeddings (Math/Physics/Language/Music)", "uri": "docs/seed-hyperdimensional-embeddings.md", "notes": "Primary research seed framing Gauge Freedom, Smoothness vs. Exactness, and Attractor Dynamics"},
            {"scope_type": "team", "scope_id": "polymath-lab", "kind": "note", "label": "Anti-Sycophancy & Citation Integrity Protocol", "uri": "rule://polymath/rigor-protocol", "notes": "Never act as a cheerleader. Every specialist MUST document (1) formal bridges, (2) where the analogy breaks down with counterexamples, (3) a testable prediction/morphism, and (4) ONLY verified citations from retrieved arXiv/OpenAlex literature."},
        ],
    },
    {
        "blueprint_id": "pr-review-squad",
        "label": "PR Review & Security Regression Guardian",
        "icon": "🛡️",
        "safety_note": "SAFETY FIRST: Strictly read-only repo_scan & git diff inspection, persistent regression memory with Why Notes, and 🚦 Hold at Gate ARMED before Patch/Test Proposer!",
        "description": "Audits local repos and PR diffs for overlooked bugs, security holes, TODO stubs, and past regressions — remembering recurring codebase gotchas across sessions.",
        "team_id": "pr-review-squad",
        "mode": "auto",
        "max_followups": 1,
        "shared_cart_id": "team-pr-review",
        "pilots": [
            {"bay_id": "diff-scout", "label": "Diff & Stub Scout", "role": "researcher", "model": "qwen2.5:14b", "cart_id": "pr-scout", "fuel_preset": "standard", "hold_gate": False, "auto_claim": False, "tools": ["repo_scan", "resources_read", "membox_read", "membox_write"]},
            {"bay_id": "sec-auditor", "label": "Security & Edge-Case Auditor", "role": "analyst", "model": "qwen2.5:14b", "cart_id": "pr-security", "fuel_preset": "standard", "hold_gate": False, "auto_claim": False, "tools": ["repo_scan", "resources_read", "membox_read", "membox_write"]},
            {"bay_id": "patch-proposer", "label": "Patch & Test Proposer (Gated)", "role": "journalist", "model": "gemma4:latest", "cart_id": "pr-proposals", "fuel_preset": "feature", "hold_gate": True, "auto_claim": False, "tools": ["resources_read", "membox_read", "membox_write", "draft_export"]},
        ],
        "resources": [
            {"scope_type": "team", "scope_id": "pr-review-squad", "kind": "dir", "label": "Audit Target Repository", "uri": ".", "notes": "Read-only repo_scan target (set to any confined workspace directory)"},
            {"scope_type": "team", "scope_id": "pr-review-squad", "kind": "note", "label": "Security & Audit Checklist", "uri": "rule://pr-review/audit-checklist", "notes": "Report ONLY real file:line findings from repo_scan or inspected files: security holes (XSS/injection/eval/shell/auth), bare excepts, forgotten TODO/stubs, race conditions, and missing tests."},
            {"scope_type": "user", "scope_id": "managing-editor", "kind": "note", "label": "Private Deployment & Credential Boundaries", "uri": "local://pr-private-boundaries", "notes": "🔒 USER ONLY by default — never expose production keys or SSH creds to worker bays"},
        ],
    },
    {
        "blueprint_id": "ops-postmortem",
        "label": "Incident Postmortem & Runbook Desk",
        "icon": "🚨",
        "safety_note": "SAFETY FIRST: Read-only log & repo triage, permanent searchable runbooks cart with Why Notes, and 🚦 Hold at Gate ARMED before publishing Runbook/Postmortem!",
        "description": "Triages server/app failures, isolates root causes against recent git changes, and compiles permanent searchable runbooks so repeat incidents resolve in seconds.",
        "team_id": "ops-postmortem",
        "mode": "auto",
        "max_followups": 1,
        "shared_cart_id": "team-runbooks",
        "pilots": [
            {"bay_id": "log-triage", "label": "Log & Git Triage Scout", "role": "researcher", "model": "qwen2.5:7b", "cart_id": "ops-triage", "fuel_preset": "brief", "hold_gate": False, "auto_claim": True, "tools": ["repo_scan", "web_search", "resources_read", "membox_read", "membox_write"]},
            {"bay_id": "rca-analyst", "label": "Root-Cause Analyst", "role": "analyst", "model": "qwen2.5:14b", "cart_id": "ops-rca", "fuel_preset": "standard", "hold_gate": False, "auto_claim": False, "tools": ["repo_scan", "resources_read", "membox_read", "membox_write"]},
            {"bay_id": "runbook-writer", "label": "Runbook & Postmortem Writer (Gated)", "role": "journalist", "model": "gemma4:latest", "cart_id": "ops-runbooks", "fuel_preset": "feature", "hold_gate": True, "auto_claim": False, "tools": ["resources_read", "membox_read", "membox_write", "draft_export"]},
        ],
        "resources": [
            {"scope_type": "team", "scope_id": "ops-postmortem", "kind": "dir", "label": "Service Repository Root", "uri": ".", "notes": "Read-only repo_scan target for correlating incidents with recent commits"},
            {"scope_type": "user", "scope_id": "managing-editor", "kind": "note", "label": "Production Host & Escalation Contacts", "uri": "local://ops-private-escalation", "notes": "🔒 USER ONLY by default — private host IPs & on-call numbers stay hidden from agents"},
        ],
    },
]

DEFAULT_BAYS = [
    {
        "bay_id": "ai-researcher",
        "slot": 1,
        "label": "AI News Researcher",
        "role": "researcher",
        "capabilities": "research,web,general",
        "cart_id": "newsroom-research",
        "agent_id": "gemma4-31b/ai-researcher",
        "model": DEFAULT_MODEL,
        "team_id": "ai-newsroom",
        "is_tower": 0,
        "fuel_preset": "standard",
        "num_predict": 1536,
        "status": "READY",
        "ticker": "Pilot armed (gemma4:31b) — click [Take Off] or [Launch Team]",
    },
    {
        "bay_id": "ai-analyst",
        "slot": 2,
        "label": "Industry Analyst",
        "role": "analyst",
        "capabilities": "analysis,synthesis,general",
        "cart_id": "newsroom-analysis",
        "agent_id": "gemma4-31b/ai-analyst",
        "model": DEFAULT_MODEL,
        "team_id": "ai-newsroom",
        "is_tower": 0,
        "fuel_preset": "standard",
        "num_predict": 1536,
        "status": "READY",
        "ticker": "Pilot armed (gemma4:31b) — reads newsroom-research + own cart",
    },
    {
        "bay_id": "ai-journalist",
        "slot": 3,
        "label": "Blogger / Journalist",
        "role": "journalist",
        "capabilities": "writing,editorial,general",
        "cart_id": "newsroom-drafts",
        "agent_id": "gemma4-31b/ai-journalist",
        "model": DEFAULT_MODEL,
        "team_id": "ai-newsroom",
        "is_tower": 0,
        "fuel_preset": "feature",
        "num_predict": 3072,
        "status": "READY",
        "ticker": "Pilot armed (gemma4:31b · Feature 3k) — cumulative Markdown drafts",
    },
    {
        "bay_id": "mission-control",
        "slot": 0,
        "label": "Controller's Chair · Live Transcript",
        "role": "control_transcript",
        "capabilities": "atc,transcript",
        "cart_id": "antigravity-control",
        "agent_id": "gemini-4-neon",
        "model": "external/antigravity",
        "team_id": "",
        "is_tower": 1,
        "fuel_preset": "standard",
        "num_predict": 1536,
        "status": "IN_FLIGHT",
        "ticker": "Protected ATC Tower · live Antigravity transcript stream",
    },
    {
        "bay_id": "carryover-core",
        "slot": 0,
        "label": "Controller's Chair · Core Memory",
        "role": "carryover",
        "capabilities": "memory",
        "cart_id": "antigravity-agent",
        "agent_id": "gemini-4-neon",
        "model": "external/antigravity",
        "team_id": "",
        "is_tower": 1,
        "fuel_preset": "standard",
        "num_predict": 1536,
        "status": "LANDED",
        "ticker": "Protected ATC Tower · high-signal carryovers & Memport vision",
    },
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ─────────────────────────────────────────────────────────────────────────────
# SQLITE STATE: BAYS, COMMS, JOB TICKETS, HOT STACK, FLIGHT LOGS
# ─────────────────────────────────────────────────────────────────────────────

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS bays (
    bay_id         TEXT PRIMARY KEY,
    slot           INTEGER NOT NULL DEFAULT 10,
    label          TEXT NOT NULL,
    role           TEXT NOT NULL DEFAULT 'generalist',
    capabilities   TEXT NOT NULL DEFAULT 'general',
    cart_id        TEXT NOT NULL DEFAULT '',
    agent_id       TEXT NOT NULL DEFAULT '',
    model          TEXT NOT NULL DEFAULT 'gemma4:latest',
    conv_id        TEXT NOT NULL DEFAULT '',
    status         TEXT NOT NULL DEFAULT 'READY',
    ticker         TEXT NOT NULL DEFAULT '',
    last_thought   TEXT NOT NULL DEFAULT '',
    auto_claim     INTEGER NOT NULL DEFAULT 0,
    runs_count     INTEGER NOT NULL DEFAULT 0,
    last_run_sec   REAL NOT NULL DEFAULT 0.0,
    hot_json       TEXT NOT NULL DEFAULT '[]',
    updated_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS comms (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    from_agent  TEXT NOT NULL,
    to_agent    TEXT NOT NULL,
    kind        TEXT NOT NULL DEFAULT 'message',
    condition   TEXT NOT NULL DEFAULT 'green',
    text        TEXT NOT NULL,
    ref         TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'open',
    reply_to    INTEGER,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_comms_to_status ON comms(to_agent, status, id);

CREATE TABLE IF NOT EXISTS tickets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    created_by  TEXT NOT NULL,
    capability  TEXT NOT NULL DEFAULT 'any',
    condition   TEXT NOT NULL DEFAULT 'green',
    title       TEXT NOT NULL,
    body        TEXT NOT NULL,
    ref         TEXT NOT NULL DEFAULT '',
    status      TEXT NOT NULL DEFAULT 'open',
    claimed_by  TEXT NOT NULL DEFAULT '',
    result_ref  TEXT NOT NULL DEFAULT '',
    summary     TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status, id);

CREATE TABLE IF NOT EXISTS hot_stack (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    bay_id      TEXT NOT NULL,
    cart_id     TEXT NOT NULL,
    passage_idx INTEGER NOT NULL,
    preview     TEXT NOT NULL DEFAULT '',
    hits        INTEGER NOT NULL DEFAULT 1,
    last_hit_at TEXT NOT NULL,
    UNIQUE(bay_id, cart_id, passage_idx)
);

CREATE TABLE IF NOT EXISTS flight_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    bay_id      TEXT NOT NULL,
    level       TEXT NOT NULL DEFAULT 'INFO',
    phase       TEXT NOT NULL DEFAULT 'FLIGHT',
    message     TEXT NOT NULL,
    detail      TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_flight_log_bay ON flight_log(bay_id, id DESC);

CREATE TABLE IF NOT EXISTS deliverables (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    bay_id      TEXT NOT NULL,
    cart_id     TEXT NOT NULL,
    agent_id    TEXT NOT NULL DEFAULT '',
    model       TEXT NOT NULL DEFAULT '',
    result_ref  TEXT NOT NULL DEFAULT '',
    text        TEXT NOT NULL,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_deliverables_cart ON deliverables(cart_id, id DESC);

CREATE TABLE IF NOT EXISTS teams (
    team_id          TEXT PRIMARY KEY,
    label            TEXT NOT NULL,
    description      TEXT NOT NULL DEFAULT '',
    mode             TEXT NOT NULL DEFAULT 'auto',
    stage_order_json TEXT NOT NULL DEFAULT '[]',
    max_followups    INTEGER NOT NULL DEFAULT 2,
    active_cycle_id  TEXT NOT NULL DEFAULT '',
    cycle_hops       INTEGER NOT NULL DEFAULT 0,
    pending_bay_id   TEXT NOT NULL DEFAULT '',
    status           TEXT NOT NULL DEFAULT 'IDLE',
    last_brief       TEXT NOT NULL DEFAULT '',
    masthead         TEXT NOT NULL DEFAULT '',
    shared_cart_id   TEXT NOT NULL DEFAULT '',
    updated_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS team_feeds (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    team_id     TEXT NOT NULL,
    source      TEXT NOT NULL,
    url         TEXT NOT NULL,
    filter_ai   INTEGER NOT NULL DEFAULT 0,
    enabled     INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT NOT NULL,
    UNIQUE(team_id, url)
);
CREATE INDEX IF NOT EXISTS idx_team_feeds_team ON team_feeds(team_id, enabled);

CREATE TABLE IF NOT EXISTS resources (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    scope_type  TEXT NOT NULL DEFAULT 'everyone',
    scope_id    TEXT NOT NULL DEFAULT '',
    kind        TEXT NOT NULL DEFAULT 'url',
    label       TEXT NOT NULL,
    uri         TEXT NOT NULL,
    notes       TEXT NOT NULL DEFAULT '',
    enabled     INTEGER NOT NULL DEFAULT 1,
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_resources_scope ON resources(scope_type, scope_id, enabled);

CREATE TABLE IF NOT EXISTS chat_messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    channel     TEXT NOT NULL DEFAULT 'ai-newsroom',
    sender      TEXT NOT NULL,
    sender_kind TEXT NOT NULL DEFAULT 'human',
    model       TEXT NOT NULL DEFAULT '',
    text        TEXT NOT NULL,
    ref         TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_channel ON chat_messages(channel, id DESC);

CREATE TABLE IF NOT EXISTS hangar (
    pilot_id       TEXT PRIMARY KEY,
    label          TEXT NOT NULL,
    role           TEXT NOT NULL DEFAULT 'generalist',
    capabilities   TEXT NOT NULL DEFAULT 'general',
    cart_id        TEXT NOT NULL DEFAULT '',
    model          TEXT NOT NULL DEFAULT 'gemma4:31b',
    aircraft_class TEXT NOT NULL DEFAULT 'Class 3 · Heavy',
    fuel_preset    TEXT NOT NULL DEFAULT 'standard',
    num_predict    INTEGER NOT NULL DEFAULT 1536,
    tools_json     TEXT NOT NULL DEFAULT '[]',
    description    TEXT NOT NULL DEFAULT '',
    created_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS schedules (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    team_id           TEXT NOT NULL,
    label             TEXT NOT NULL,
    schedule_type     TEXT NOT NULL DEFAULT 'interval',
    interval_min      INTEGER NOT NULL DEFAULT 120,
    daily_hhmm        TEXT NOT NULL DEFAULT '06:00',
    once_at           TEXT NOT NULL DEFAULT '',
    brief             TEXT NOT NULL DEFAULT '',
    skip_if_unchanged INTEGER NOT NULL DEFAULT 1,
    enabled           INTEGER NOT NULL DEFAULT 1,
    last_run_at       TEXT NOT NULL DEFAULT '',
    last_status       TEXT NOT NULL DEFAULT 'READY',
    created_at        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS seen_urls (
    team_id       TEXT NOT NULL,
    url           TEXT NOT NULL,
    first_seen_at TEXT NOT NULL,
    PRIMARY KEY (team_id, url)
);

CREATE TABLE IF NOT EXISTS neuron_usage (
    day_utc     TEXT PRIMARY KEY,
    neurons_est INTEGER NOT NULL DEFAULT 0,
    calls_count INTEGER NOT NULL DEFAULT 0,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS kv_settings (
    k          TEXT PRIMARY KEY,
    v          TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ambient_state (
    channel              TEXT NOT NULL,
    bay_id               TEXT NOT NULL,
    last_seen_msg_id     INTEGER NOT NULL DEFAULT 0,
    chip_timestamps_json TEXT NOT NULL DEFAULT '[]',
    pass_count           INTEGER NOT NULL DEFAULT 0,
    updated_at           TEXT NOT NULL,
    PRIMARY KEY (channel, bay_id)
);

CREATE TABLE IF NOT EXISTS tasklists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    team_id TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    priority INTEGER NOT NULL DEFAULT 1,
    is_htp INTEGER NOT NULL DEFAULT 0,
    stashed_brief TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL DEFAULT 'Managing Editor',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasklist_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tasklist_id INTEGER NOT NULL,
    seq INTEGER NOT NULL,
    title TEXT NOT NULL,
    assigned_bay TEXT NOT NULL DEFAULT 'any',
    depends_on_seq INTEGER NOT NULL DEFAULT 0,
    hold_gate INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'pending',
    result_ref TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tasklist_items_tl ON tasklist_items(tasklist_id, seq);

CREATE TABLE IF NOT EXISTS draft_meta (
    rel_path TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'draft',
    notes TEXT NOT NULL DEFAULT '',
    final_path TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clearance_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bay_id TEXT NOT NULL,
    controller TEXT NOT NULL DEFAULT '',
    trigger TEXT NOT NULL DEFAULT 'manual',
    decision TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    gate_armed INTEGER NOT NULL DEFAULT 0,
    clear_gate_used INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_clearance_log_bay ON clearance_log(bay_id, id DESC);
"""

DRAFT_STATUSES: tuple[str, ...] = ("draft", "editing", "reviewed", "final", "published", "archived")

MEMORY_APERTURES: dict[str, dict[str, Any]] = {
    "laser": {"label": "🎯 Laser (top-3)", "top_k": 3, "hot_k": 5},
    "balanced": {"label": "⚖ Balanced (top-6)", "top_k": 6, "hot_k": 8},
    "deep": {"label": "🔭 Deep Dive (top-12)", "top_k": 12, "hot_k": 15},
}

CF_MODELS: list[str] = [
    "cf/@cf/meta/llama-3.1-8b-instruct-fast",
    "cf/@cf/google/gemma-4-26b-a4b-it",
    "cf/@cf/deepseek-ai/deepseek-v4.1-flash-1214",
    "cf/@cf/mistralai/mistral-small-3.1-24b-instruct",
    "cf/@cf/qwen/qwen2.5-coder-32b-instruct",
    "cf/@cf/meta/llama-3.3-70b-instruct-fp8-fast",
    "cf/@cf/openai/gpt-oss-120b",
    "cf/@cf/google/gemma-3-12b-it",
    "cf/@cf/meta/llama-3.2-3b-instruct",
]
CF_IMAGE_MODELS: list[str] = [
    "@cf/black-forest-labs/flux-1-schnell",
    "@cf/black-forest-labs/flux-2-klein-4b",
    "@cf/black-forest-labs/flux-2-klein-9b",
    "@cf/black-forest-labs/flux-2-dev",
    "@cf/leonardo/phoenix-1.0",
]
CF_IMAGE_MODEL = "@cf/black-forest-labs/flux-1-schnell"
CF_DAILY_NEURON_LIMIT = 10000
CF_DEFAULT_OFFLOAD_MODEL = "cf/@cf/meta/llama-3.1-8b-instruct-fast"
CF_DEFAULT_ANALYST_OFFLOAD = "cf/@cf/mistralai/mistral-small-3.1-24b-instruct"
_CF_CATALOG_CACHE: dict[str, Any] = {"ts": 0.0, "items": [], "total_count": 0, "fetched_at": ""}


def classify_aircraft(model: str) -> dict[str, str]:
    m = (model or "").lower()
    if m.startswith("external/"):
        return {"tier": "4", "icon": "🏛", "name": "Command", "badge": "C4 · Frontier"}
    if any(k in m for k in ("3b", "7b", "8b", "fast", "mini")):
        return {"tier": "1", "icon": "🛩", "name": "Cessna", "badge": "C1 · Cessna"}
    if any(k in m for k in ("12b", "14b", "24b", "small")):
        return {"tier": "2", "icon": "🚁", "name": "Helicopter", "badge": "C2 · Heli"}
    return {"tier": "3", "icon": "✈", "name": "Fighter Jet", "badge": "C3 · Heavy"}

_DB_LOCK = threading.RLock()
_GLOBAL_HOLD = threading.Event()
_CANCELLED_TICKETS: set[int] = set()
_AMBIENT_ABORTED_CHANNELS: set[str] = set()
_AMBIENT_LAST_TICK: dict[str, float] = {}


def resolve_fuel_tokens(fuel_preset: str | None = None, num_predict: int | None = None) -> tuple[str, int]:
    preset = (fuel_preset or "").strip().lower()
    if preset in FUEL_PRESETS:
        return preset, FUEL_PRESETS[preset]
    if num_predict is not None:
        try:
            tok = max(256, min(8192, int(num_predict)))
            for name, val in FUEL_PRESETS.items():
                if val == tok:
                    return name, tok
            return "custom", tok
        except (TypeError, ValueError):
            pass
    return "standard", FUEL_PRESETS["standard"]


@contextmanager
def get_db(db_path: Path = DB_PATH):
    conn = sqlite3.connect(str(db_path), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA busy_timeout = 30000")
        yield conn
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path = DB_PATH) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    DRAFTS_DIR.mkdir(parents=True, exist_ok=True)
    with _DB_LOCK, get_db(db_path) as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.executescript(_SCHEMA_SQL)
        # Forward-migrate v0.1 bays table cleanly if existing DB is present
        cols = {row[1] for row in conn.execute("PRAGMA table_info(bays)").fetchall()}
        migrations = [
            ("capabilities", "TEXT NOT NULL DEFAULT 'general'"),
            ("model", f"TEXT NOT NULL DEFAULT '{DEFAULT_MODEL}'"),
            ("last_thought", "TEXT NOT NULL DEFAULT ''"),
            ("auto_claim", "INTEGER NOT NULL DEFAULT 0"),
            ("runs_count", "INTEGER NOT NULL DEFAULT 0"),
            ("last_run_sec", "REAL NOT NULL DEFAULT 0.0"),
            ("team_id", "TEXT NOT NULL DEFAULT ''"),
            ("is_tower", "INTEGER NOT NULL DEFAULT 0"),
            ("hold_gate", "INTEGER NOT NULL DEFAULT 0"),
            ("fuel_preset", "TEXT NOT NULL DEFAULT 'standard'"),
            ("num_predict", "INTEGER NOT NULL DEFAULT 1536"),
            ("tools_json", "TEXT NOT NULL DEFAULT '[]'"),
            ("local_only", "INTEGER NOT NULL DEFAULT 0"),
            ("auto_dispatch", "INTEGER NOT NULL DEFAULT 1"),
            ("active_controller", "TEXT NOT NULL DEFAULT ''"),
            ("aperture", "TEXT NOT NULL DEFAULT 'balanced'"),
        ]
        for col, ddl in migrations:
            if col not in cols:
                conn.execute(f"ALTER TABLE bays ADD COLUMN {col} {ddl}")

        # Forward-migrate teams table cleanly (v0.5.1 Masthead + Shared Team Blackboard Cart, v0.6.5 Team Hangars)
        tcols = {row[1] for row in conn.execute("PRAGMA table_info(teams)").fetchall()}
        for col, ddl in (
            ("masthead", "TEXT NOT NULL DEFAULT ''"),
            ("shared_cart_id", "TEXT NOT NULL DEFAULT ''"),
            ("autopilot_runs", "INTEGER NOT NULL DEFAULT 3"),
            ("autopilot_done", "INTEGER NOT NULL DEFAULT 0"),
            ("locked_by", "TEXT NOT NULL DEFAULT ''"),
            ("parked", "INTEGER NOT NULL DEFAULT 0"),
        ):
            if col not in tcols:
                conn.execute(f"ALTER TABLE teams ADD COLUMN {col} {ddl}")

        # Forward-migrate hangar table so parked pilots preserve Hold-at-Gate, Auto-Claim & Privacy Gate flags
        hcols = {row[1] for row in conn.execute("PRAGMA table_info(hangar)").fetchall()}
        for col, ddl in (
            ("hold_gate", "INTEGER NOT NULL DEFAULT 0"),
            ("auto_claim", "INTEGER NOT NULL DEFAULT 0"),
            ("local_only", "INTEGER NOT NULL DEFAULT 0"),
            ("auto_dispatch", "INTEGER NOT NULL DEFAULT 1"),
        ):
            if col not in hcols:
                conn.execute(f"ALTER TABLE hangar ADD COLUMN {col} {ddl}")

        now = utc_now()
        # Forward-migrate chat_messages for v0.9.5 inline collapsible tool & thinking pills and v0.9.6 non-destructive archive/clear
        cmcols = {row[1] for row in conn.execute("PRAGMA table_info(chat_messages)").fetchall()}
        if "meta_json" not in cmcols:
            conn.execute("ALTER TABLE chat_messages ADD COLUMN meta_json TEXT NOT NULL DEFAULT '{}'")
        if "archived" not in cmcols:
            conn.execute("ALTER TABLE chat_messages ADD COLUMN archived INTEGER NOT NULL DEFAULT 0")

        # Startup orphan recovery: any bay left IN_FLIGHT/HOLDING or tasklist item left in_flight across a restart is cleanly reset
        conn.execute(
            "UPDATE tasklist_items SET status = 'pending', notes = 'Recovered after server restart', updated_at = ? WHERE status = 'in_flight'",
            (now,),
        )
        # Seed default scoped Resources & Connectors if empty
        if conn.execute("SELECT COUNT(*) FROM resources").fetchone()[0] == 0:
            seed_resources = [
                ("everyone", "", "connector", "Membot Persistent Memory", DEFAULT_MEMBOT_URL, "Local Membox cartridge pool (attribution, locks & Why Notes)"),
                ("everyone", "", "connector", "Membraine Web Reader", DEFAULT_MEMBRAINE_URL, "Headless Chromium primary-source web reader with prompt-injection scanner"),
                ("team", "ai-newsroom", "file", "Memport Living Roadmap", "memport-proto/MEMPORT-ROADMAP.md", "Shared product/editorial context visible to AI Newsroom"),
                ("user", "managing-editor", "note", "Managing Editor Private Desk Notes", "local://managing-editor-private", "USER ONLY — hidden from all agents unless ATC changes scope to Team or Everyone"),
            ]
            for stype, sid, kind, lbl, uri, notes in seed_resources:
                conn.execute(
                    """
                    INSERT INTO resources (scope_type, scope_id, kind, label, uri, notes, enabled, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (stype, sid, kind, lbl, uri, notes, now),
                )

        # Seed Hangar Pilot Roster library if empty
        if conn.execute("SELECT COUNT(*) FROM hangar").fetchone()[0] == 0:
            seed_hangar = [
                ("fact-checker", "Fact Checker", "researcher", "research,verify,general", "newsroom-research", "qwen2.5:14b", "C2 · Heli", "standard", 1536, ["membraine_read", "hn_comments", "resources_read", "membox_read", "membox_write"], "Fast in-VRAM verifier that opens primary sources via Membraine to double-check claims & URLs."),
                ("portland-scout", "Portland Local Scout", "generalist", "weather,local,general", "bay-portland-scout", "qwen2.5:7b", "C1 · Cessna", "brief", 640, ["weather", "membraine_read", "resources_read", "membox_read", "membox_write"], "Ultra-fast local scout built for weather checks, quick lookups, and self-claiming general Job Tickets."),
                ("copy-editor", "Copy Editor & Masthead", "journalist", "writing,editing,general", "newsroom-drafts", "gemma4:31b", "C3 · Heavy", "feature", 3072, ["resources_read", "membox_read", "membox_write", "draft_export"], "Editorial polisher specializing in headlines, hyperlinks, structure, and publication naming."),
                ("code-reviewer", "Code & QA Auditor", "analyst", "code,qa,analysis,general", "agent-testbed-qa", "qwen2.5:14b", "C2 · Heli", "standard", 1536, ["resources_read", "membox_read", "membox_write"], "Reviews local workspace files and briefs for bugs, edge cases, and test coverage."),
                ("cf-fast-scout", "Cloudflare Wire Scout", "researcher", "research,triage,general", "newsroom-research", "cf/@cf/meta/llama-3.1-8b-instruct-fast", "C1 · Cessna", "brief", 640, ["rss_wire", "weather", "resources_read", "membox_read", "membox_write"], "Off-GPU Cloudflare Workers AI scout (bypasses local GPU lock for true parallel flights; requires CF_ACCOUNT_ID + CF_API_TOKEN)."),
            ]
            for pid, lbl, role, caps, cid, mdl, acls, fp, npt, tlist, desc in seed_hangar:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO hangar
                      (pilot_id, label, role, capabilities, cart_id, model, aircraft_class,
                       fuel_preset, num_predict, tools_json, description, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (pid, lbl, role, caps, cid, mdl, acls, fp, npt, json.dumps(tlist), desc, now),
                )

        # Seed initial welcome message in Discord-style Team Chat Room if empty
        if conn.execute("SELECT COUNT(*) FROM chat_messages").fetchone()[0] == 0:
            conn.execute(
                """
                INSERT INTO chat_messages (channel, sender, sender_kind, model, text, ref, created_at)
                VALUES ('ai-newsroom', 'Controller''s Chair', 'tower', 'gemini-4-neon', ?, '', ?)
                """,
                (
                    "Welcome to **#ai-newsroom**! Mention any pilot (`@ai-researcher`, `@ai-analyst`, `@ai-journalist`) to pull them into the conversation, or type `@ai-newsroom` to kick off a full team pass. Completed flights automatically post summaries here.",
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO chat_messages (channel, sender, sender_kind, model, text, ref, created_at)
                VALUES ('tower-lounge', 'Controller''s Chair', 'tower', 'gemini-4-neon', ?, '', ?)
                """,
                (
                    "**#tower-lounge** is ready for Managing Editor notes, multi-user coordination, and cross-team strategy.",
                    now,
                ),
            )
        for t in DEFAULT_TEAMS:
            if not conn.execute("SELECT 1 FROM teams WHERE team_id = ?", (t["team_id"],)).fetchone():
                conn.execute(
                    """
                    INSERT INTO teams
                      (team_id, label, description, mode, stage_order_json, max_followups,
                       active_cycle_id, cycle_hops, pending_bay_id, status, last_brief, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, '', 0, '', 'IDLE', '', ?)
                    """,
                    (
                        t["team_id"],
                        t["label"],
                        t["description"],
                        t["mode"],
                        json.dumps(t["stage_order"]),
                        t["max_followups"],
                        now,
                    ),
                )
            # Seed default RSS wire feeds for ai-newsroom if none exist yet
            if t["team_id"] == "ai-newsroom":
                cnt_f = conn.execute("SELECT COUNT(*) FROM team_feeds WHERE team_id = ?", (t["team_id"],)).fetchone()[0]
                if cnt_f == 0:
                    seed_feeds = [
                        ("TechCrunch AI", "https://techcrunch.com/category/artificial-intelligence/feed/", 0),
                        ("The Verge AI", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", 0),
                        ("MIT Tech Review", "https://www.technologyreview.com/topic/artificial-intelligence/feed", 0),
                        ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/technology-lab", 1),
                        ("Hacker News (Algolia AI)", "builtin://hn-algolia", 0),
                    ]
                    for src, furl, fai in seed_feeds:
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO team_feeds (team_id, source, url, filter_ai, enabled, created_at)
                            VALUES (?, ?, ?, ?, 1, ?)
                            """,
                            (t["team_id"], src, furl, fai, now),
                        )

        for bay in DEFAULT_BAYS:
            existing = conn.execute("SELECT bay_id, model, role, team_id, fuel_preset, num_predict FROM bays WHERE bay_id = ?", (bay["bay_id"],)).fetchone()
            if not existing:
                conn.execute(
                    """
                    INSERT INTO bays
                      (bay_id, slot, label, role, capabilities, cart_id, agent_id, model, conv_id,
                       status, ticker, last_thought, auto_claim, runs_count, last_run_sec, hot_json,
                       team_id, is_tower, hold_gate, fuel_preset, num_predict, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?, '', 0, 0, 0.0, '[]', ?, ?, 0, ?, ?, ?)
                    """,
                    (
                        bay["bay_id"],
                        bay["slot"],
                        bay["label"],
                        bay["role"],
                        bay["capabilities"],
                        bay["cart_id"],
                        bay["agent_id"],
                        bay["model"],
                        bay["status"],
                        bay["ticker"],
                        bay.get("team_id", ""),
                        bay.get("is_tower", 0),
                        bay.get("fuel_preset", "standard"),
                        bay.get("num_predict", 1536),
                        now,
                    ),
                )
            else:
                if bay["bay_id"] in ("ai-researcher", "ai-analyst", "ai-journalist"):
                    cur_team = existing["team_id"] or bay.get("team_id", "")
                    cur_fp = existing["fuel_preset"] or bay.get("fuel_preset", "standard")
                    cur_np = existing["num_predict"] or bay.get("num_predict", 1536)
                    # Upgrade journalist default fuel to Feature (3072) if still at default standard
                    if bay["bay_id"] == "ai-journalist" and cur_fp == "standard" and cur_np == 1536:
                        cur_fp, cur_np = "feature", 3072
                    conn.execute(
                        """
                        UPDATE bays
                           SET role = ?, capabilities = ?, team_id = ?, is_tower = 0,
                               fuel_preset = ?, num_predict = ?,
                               tools_json = CASE WHEN tools_json = '' OR tools_json = '[]' THEN ? ELSE tools_json END,
                               model = CASE WHEN model = '' THEN ? ELSE model END
                         WHERE bay_id = ?
                        """,
                        (
                            bay["role"],
                            bay["capabilities"],
                            cur_team,
                            cur_fp,
                            cur_np,
                            json.dumps(DEFAULT_TOOLS_BY_ROLE.get(bay["role"], DEFAULT_TOOLS_BY_ROLE["generalist"])),
                            bay["model"],
                            bay["bay_id"],
                        ),
                    )
                elif bay["bay_id"] in ("mission-control", "carryover-core"):
                    conn.execute(
                        "UPDATE bays SET label = ?, slot = 0, capabilities = ?, model = ?, team_id = '', is_tower = 1, auto_claim = 0 WHERE bay_id = ?",
                        (bay["label"], bay["capabilities"], bay["model"], bay["bay_id"]),
                    )
        # Startup Orphan Recovery: clear any ghost IN_FLIGHT/RUNNING statuses stranded by a server restart
        conn.execute(
            "UPDATE bays SET status = 'LANDED', ticker = 'Recovered from server restart — ready for takeoff', updated_at = ? WHERE status = 'IN_FLIGHT'",
            (now,),
        )
        conn.execute(
            "UPDATE teams SET status = 'IDLE', active_cycle_id = '', pending_bay_id = '', updated_at = ? WHERE status = 'RUNNING'",
            (now,),
        )
        conn.commit()


def append_flight_log(bay_id: str, phase: str, message: str, detail: str = "", level: str = "INFO") -> None:
    with _DB_LOCK, get_db() as conn:
        conn.execute(
            """
            INSERT INTO flight_log (bay_id, level, phase, message, detail, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (bay_id, level, phase, message[:300], detail[:12000], utc_now()),
        )
        conn.commit()


def update_bay_fields(bay_id: str, **fields: Any) -> None:
    if not fields:
        return
    fields["updated_at"] = utc_now()
    sets = ", ".join(f"{k} = ?" for k in fields)
    vals = list(fields.values()) + [bay_id]
    with _DB_LOCK, get_db() as conn:
        conn.execute(f"UPDATE bays SET {sets} WHERE bay_id = ?", vals)
        conn.commit()


def record_hot_touch(bay_id: str, cart_id: str, passage_idx: int, preview: str) -> None:
    with _DB_LOCK, get_db() as conn:
        conn.execute(
            """
            INSERT INTO hot_stack (bay_id, cart_id, passage_idx, preview, hits, last_hit_at)
            VALUES (?, ?, ?, ?, 1, ?)
            ON CONFLICT(bay_id, cart_id, passage_idx)
            DO UPDATE SET hits = hits + 1,
                          preview = CASE WHEN excluded.preview != '' THEN excluded.preview ELSE hot_stack.preview END,
                          last_hit_at = excluded.last_hit_at
            """,
            (bay_id, cart_id, int(passage_idx), preview[:200], utc_now()),
        )
        conn.commit()


# ─────────────────────────────────────────────────────────────────────────────
# LOCAL OLLAMA CLIENT + SINGLE-GPU QUEUE LOCK
# ─────────────────────────────────────────────────────────────────────────────

_NO_PROXY = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_OLLAMA_LOCK = threading.Lock()
_LAST_GPU_DONE = 0.0
_CACHED_MODELS: list[str] = []
_CACHED_MODELS_TS = 0.0


def list_ollama_models(ollama_url: str = DEFAULT_OLLAMA_URL, force: bool = False) -> list[str]:
    global _CACHED_MODELS, _CACHED_MODELS_TS
    now = time.monotonic()
    if not force and _CACHED_MODELS and (_OLLAMA_LOCK.locked() or (now - _CACHED_MODELS_TS) < 20.0):
        return list(_CACHED_MODELS)
    try:
        raw = _NO_PROXY.open(f"{ollama_url.rstrip('/')}/api/tags", timeout=5.0).read().decode("utf-8")
        data = json.loads(raw)
        models = [
            m["name"]
            for m in data.get("models", [])
            if isinstance(m, dict) and m.get("name") and "embed" not in m["name"].lower()
        ]
        # Prefer gemma4* first
        models.sort(key=lambda n: (0 if "gemma4" in n.lower() else 1, n.lower()))
        _CACHED_MODELS = models
        _CACHED_MODELS_TS = now
        return list(models)
    except Exception:
        return list(_CACHED_MODELS) or [DEFAULT_MODEL]


_FLIGHT_PROGRESS: dict[str, dict[str, Any]] = {}


def set_flight_progress(bay_id: str, **fields: Any) -> None:
    cur = dict(_FLIGHT_PROGRESS.get(bay_id) or {})
    cur.update(fields)
    cur["updated_at"] = time.monotonic()
    _FLIGHT_PROGRESS[bay_id] = cur


def clear_flight_progress(bay_id: str) -> None:
    _FLIGHT_PROGRESS.pop(bay_id, None)


def call_ollama_pilot(
    prompt: str,
    *,
    model: str = DEFAULT_MODEL,
    system: str = "",
    ollama_url: str = DEFAULT_OLLAMA_URL,
    num_ctx: int = 8192,
    num_predict: int = 1536,
    think: bool | None = None,
    timeout: int = 600,
    progress_cb: Any = None,
) -> tuple[str, str, dict[str, Any]]:
    """Run local Ollama inference with live NDJSON streaming under a single-GPU lock."""
    global _LAST_GPU_DONE
    use_think = ("gemma4" in model.lower() or "qwen3" in model.lower()) if think is None else think
    body: dict[str, Any] = {
        "model": model,
        "prompt": prompt,
        "stream": True,
        "think": use_think,
        "options": {
            "temperature": 0.3,
            "num_ctx": num_ctx,
            "num_predict": num_predict,
        },
    }
    if system:
        body["system"] = system

    text_parts: list[str] = []
    think_parts: list[str] = []
    final_data: dict[str, Any] = {}
    think_chunks = 0
    out_chunks = 0

    with _OLLAMA_LOCK:
        since_last = time.monotonic() - _LAST_GPU_DONE
        if _LAST_GPU_DONE > 0 and since_last < GPU_COOLDOWN_SECONDS:
            time.sleep(GPU_COOLDOWN_SECONDS - since_last)
        t0 = time.monotonic()
        last_cb = 0.0
        if progress_cb:
            progress_cb({
                "phase": "loading",
                "pct": 0,
                "think_tok": 0,
                "out_tok": 0,
                "max_tok": num_predict,
                "tok_per_sec": 0.0,
                "elapsed_sec": 0.0,
                "label": f"Loading {model} & prefilling prompt…",
                "preview": "",
            })
        def _stream_once(payload_dict: dict[str, Any]) -> None:
            nonlocal think_chunks, out_chunks, final_data, last_cb
            req = urllib.request.Request(
                f"{ollama_url.rstrip('/')}/api/generate",
                data=json.dumps(payload_dict).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with _NO_PROXY.open(req, timeout=timeout) as resp:
                for raw_line in resp:
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    th = chunk.get("thinking") or ""
                    rs = chunk.get("response") or ""
                    if th:
                        think_parts.append(th)
                        think_chunks += 1
                    if rs:
                        text_parts.append(rs)
                        out_chunks += 1
                    now_m = time.monotonic()
                    if progress_cb and (now_m - last_cb >= 0.35 or chunk.get("done")):
                        last_cb = now_m
                        el = round(now_m - t0, 1)
                        total_c = think_chunks + out_chunks
                        tps = round(total_c / max(0.25, now_m - t0), 1)
                        if out_chunks > 0:
                            phase = "writing"
                            pct = min(98, max(3, int((out_chunks / max(1, num_predict)) * 100)))
                            lbl = f"Writing · {out_chunks}/{num_predict} tok ({pct}%) · {tps} tok/s · {el}s"
                            prev = "".join(text_parts[-40:])[-180:].strip()
                        elif think_chunks > 0:
                            phase = "thinking"
                            pct = min(95, int((think_chunks / max(1, num_predict)) * 100))
                            lbl = f"Thinking · {think_chunks} tok · {tps} tok/s · {el}s"
                            prev = "".join(think_parts[-40:])[-180:].strip()
                        else:
                            phase = "loading"
                            pct = 0
                            lbl = f"Loading {model} & prefilling prompt… ({el}s)"
                            prev = ""
                        progress_cb({
                            "phase": phase,
                            "pct": pct,
                            "think_tok": think_chunks,
                            "out_tok": out_chunks,
                            "max_tok": num_predict,
                            "tok_per_sec": tps,
                            "elapsed_sec": el,
                            "label": lbl,
                            "preview": prev,
                        })
                    if chunk.get("done"):
                        final_data = chunk
                        break

        try:
            try:
                _stream_once(body)
            except urllib.error.HTTPError as exc:
                err_body = ""
                try:
                    err_body = exc.read().decode("utf-8", errors="replace").strip()
                except Exception:
                    pass
                # Auto-fallback for GGUFs / models whose Ollama template rejects `"think": true`
                if exc.code == 400 and body.get("think") and "does not support thinking" in err_body.lower():
                    body_nothink = dict(body)
                    body_nothink.pop("think", None)
                    text_parts.clear()
                    think_parts.clear()
                    think_chunks = 0
                    out_chunks = 0
                    final_data = {}
                    _stream_once(body_nothink)
                else:
                    raise RuntimeError(f"Ollama HTTP {exc.code}: {err_body or exc.reason}") from exc
        except urllib.error.HTTPError as exc2:
            err_body2 = ""
            try:
                err_body2 = exc2.read().decode("utf-8", errors="replace").strip()
            except Exception:
                pass
            raise RuntimeError(f"Ollama HTTP {exc2.code}: {err_body2 or exc2.reason}") from exc2
        finally:
            _LAST_GPU_DONE = time.monotonic()

    dt = round(time.monotonic() - t0, 2)
    text = "".join(text_parts).strip()
    thinking = "".join(think_parts).strip()
    meta = {
        "elapsed_sec": dt,
        "prompt_eval_count": final_data.get("prompt_eval_count"),
        "eval_count": final_data.get("eval_count") or out_chunks,
        "done_reason": final_data.get("done_reason"),
        "thinking_chars": len(thinking),
    }
    return text, thinking, meta


def cf_configured() -> bool:
    return bool(os.environ.get("CF_ACCOUNT_ID", "").strip() and os.environ.get("CF_API_TOKEN", "").strip())


def cf_account_masked() -> str:
    acct = os.environ.get("CF_ACCOUNT_ID", "").strip()
    if not acct:
        return ""
    if len(acct) >= 10:
        return f"{acct[:4]}…{acct[-4:]}"
    return "configured"


_SIMULATE_CF_429 = False


class CloudflareQuotaError(RuntimeError):
    """Raised when Cloudflare Workers AI returns HTTP 429/402 or daily neuron exhaustion."""


def _is_cf_quota_error(http_code: int, err_text: str) -> bool:
    if http_code in (429, 402):
        return True
    low = (err_text or "").lower()
    return any(
        k in low
        for k in (
            "quota",
            "neuron",
            "rate limit",
            "ratelimit",
            "daily limit",
            "free allocation",
            "limit exceeded",
            "too many requests",
            "4006",
            "3036",
        )
    )


def estimate_cf_neurons(cf_model: str, prompt_tokens: int, completion_tokens: int) -> int:
    """Model-weighted Cloudflare Workers AI neuron estimate (matches real 8B / 24B / 70B+ burn rates)."""
    low = (cf_model or "").lower()
    if any(k in low for k in ("120b", "70b", "deepseek-r1", "deepseek-v4")):
        in_rate, out_rate, floor_n = 0.035, 0.180, 65
    elif any(k in low for k in ("32b", "27b", "26b", "24b", "20b", "mistral-small", "gemma-4", "qwq")):
        in_rate, out_rate, floor_n = 0.016, 0.080, 30
    elif any(k in low for k in ("14b", "12b", "11b")):
        in_rate, out_rate, floor_n = 0.010, 0.045, 18
    else:
        in_rate, out_rate, floor_n = 0.005, 0.025, 8
    return max(floor_n, int((max(0, prompt_tokens) * in_rate) + (max(0, completion_tokens) * out_rate)))


def estimate_cf_image_neurons(cf_model: str, steps: int = 4) -> int:
    low = (cf_model or "").lower()
    base = 250
    if "flux-2-dev" in low:
        base = 650
    elif "flux-2" in low:
        base = 320
    elif "phoenix" in low or "stable-diffusion" in low:
        base = 220
    return max(100, int(base * (max(1, int(steps)) / 4.0)))


def get_cf_settings() -> dict[str, Any]:
    defaults = {
        "auto_dispatch_enabled": True,
        "cf_soft_cap_pct": 90,
        "cf_offload_model": CF_DEFAULT_OFFLOAD_MODEL,
        "cf_fallback_model": "auto",
    }
    try:
        with _DB_LOCK, get_db() as conn:
            rows = conn.execute("SELECT k, v FROM kv_settings WHERE k LIKE 'cf_%' OR k = 'auto_dispatch_enabled'").fetchall()
        for r in rows:
            k, v = r["k"], r["v"]
            if k == "auto_dispatch_enabled":
                defaults[k] = v.lower() in ("1", "true", "yes", "on")
            elif k == "cf_soft_cap_pct":
                try:
                    defaults[k] = max(20, min(99, int(v)))
                except ValueError:
                    pass
            elif k in ("cf_offload_model", "cf_fallback_model") and v.strip():
                defaults[k] = v.strip()
    except Exception:
        pass
    return defaults


def save_cf_settings(updates: dict[str, Any]) -> dict[str, Any]:
    now = utc_now()
    with _DB_LOCK, get_db() as conn:
        for k in ("auto_dispatch_enabled", "cf_soft_cap_pct", "cf_offload_model", "cf_fallback_model"):
            if k in updates and updates[k] is not None:
                val = str(updates[k])
                if k == "auto_dispatch_enabled":
                    val = "true" if bool(updates[k]) else "false"
                elif k == "cf_soft_cap_pct":
                    val = str(max(20, min(99, int(updates[k]))))
                conn.execute(
                    "INSERT OR REPLACE INTO kv_settings (k, v, updated_at) VALUES (?, ?, ?)",
                    (k, val, now),
                )
        conn.commit()
    return get_cf_settings()


def get_pinned_cf_models() -> list[str]:
    try:
        with _DB_LOCK, get_db() as conn:
            row = conn.execute("SELECT v FROM kv_settings WHERE k = 'cf_pinned_models'").fetchone()
        if row and row["v"]:
            arr = json.loads(row["v"])
            if isinstance(arr, list):
                return [str(x).strip() for x in arr if str(x).strip().startswith("cf/")]
    except Exception:
        pass
    return []


def set_pinned_cf_model(model_id: str, pinned: bool = True) -> list[str]:
    m = (model_id or "").strip()
    if m and not m.startswith("cf/"):
        m = "cf/" + m
    cur = get_pinned_cf_models()
    if pinned:
        if m and m not in cur:
            cur.append(m)
    else:
        cur = [x for x in cur if x != m]
    with _DB_LOCK, get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO kv_settings (k, v, updated_at) VALUES ('cf_pinned_models', ?, ?)",
            (json.dumps(cur), utc_now()),
        )
        conn.commit()
    return cur


def get_active_cf_models() -> list[str]:
    out = list(CF_MODELS)
    for pm in get_pinned_cf_models():
        if pm not in out:
            out.append(pm)
    return out


def fetch_cloudflare_catalog(force: bool = False) -> dict[str, Any]:
    """Query the live Cloudflare Workers AI model catalog (Text Generation + Text-to-Image) with 15m cache."""
    now_m = time.monotonic()
    if not force and _CF_CATALOG_CACHE["items"] and (now_m - _CF_CATALOG_CACHE["ts"] < 900):
        pinned_set = set(get_active_cf_models())
        items = [dict(it, pinned=(it["full_id"] in pinned_set)) for it in _CF_CATALOG_CACHE["items"]]
        return {
            "ok": True,
            "cached": True,
            "fetched_at": _CF_CATALOG_CACHE["fetched_at"],
            "total_count": _CF_CATALOG_CACHE["total_count"],
            "count": len(items),
            "items": items,
        }
    account_id = os.environ.get("CF_ACCOUNT_ID", "").strip()
    api_token = os.environ.get("CF_API_TOKEN", "").strip()
    if not account_id or not api_token:
        return {"ok": False, "error": "Cloudflare Workers AI not configured (.env missing CF_ACCOUNT_ID / CF_API_TOKEN)", "items": []}

    seen_names: set[str] = set()
    collected: list[dict[str, Any]] = []
    total_reported = 0
    for task_q in ("Text Generation", "Text-to-Image"):
        for page in (1, 2):
            qs = urllib.parse.urlencode({"task": task_q, "per_page": 100, "page": page})
            url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/models/search?{qs}"
            req = urllib.request.Request(
                url,
                headers={"Authorization": f"Bearer {api_token}", "User-Agent": "Proto-Memport/0.7"},
            )
            try:
                with urllib.request.urlopen(req, timeout=18) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
            except Exception as exc:
                if page == 1 and not collected:
                    return {"ok": False, "error": f"Catalog fetch failed: {exc}", "items": []}
                break
            batch = data.get("result") or []
            rinfo = data.get("result_info") or {}
            total_reported = max(total_reported, int(rinfo.get("total_count") or 0))
            for it in batch:
                name = str(it.get("name") or "").strip()
                if not name or name in seen_names:
                    continue
                seen_names.add(name)
                t_name = str((it.get("task") or {}).get("name") or task_q)
                desc = re.sub(r"\s+", " ", str(it.get("description") or "").strip())[:180]
                full_id = f"cf/{name}" if t_name == "Text Generation" else name
                collected.append({
                    "name": name,
                    "full_id": full_id,
                    "task": t_name,
                    "description": desc,
                    "created_at": str(it.get("created_at") or "")[:10],
                    "aircraft": classify_aircraft(full_id)["badge"] if t_name == "Text Generation" else "🎨 Image",
                })
            if len(batch) < 50:
                break

    collected.sort(key=lambda x: (0 if x["task"] == "Text Generation" else 1, x["created_at"] or "", x["name"]), reverse=False)
    # Sort Text Generation newest-first so latest flagship models (gemma-4, deepseek-v4.1, gpt-oss-120b) shine at the top!
    text_items = sorted([x for x in collected if x["task"] == "Text Generation"], key=lambda x: (x["created_at"], x["name"]), reverse=True)
    img_items = sorted([x for x in collected if x["task"] != "Text Generation"], key=lambda x: (x["created_at"], x["name"]), reverse=True)
    ordered = text_items + img_items

    _CF_CATALOG_CACHE["ts"] = now_m
    _CF_CATALOG_CACHE["items"] = ordered
    _CF_CATALOG_CACHE["total_count"] = total_reported or len(ordered)
    _CF_CATALOG_CACHE["fetched_at"] = utc_now()

    pinned_set = set(get_active_cf_models())
    items = [dict(it, pinned=(it["full_id"] in pinned_set)) for it in ordered]
    return {
        "ok": True,
        "cached": False,
        "fetched_at": _CF_CATALOG_CACHE["fetched_at"],
        "total_count": _CF_CATALOG_CACHE["total_count"],
        "count": len(items),
        "items": items,
    }


def get_daily_neuron_usage() -> dict[str, Any]:
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    with _DB_LOCK, get_db() as conn:
        row = conn.execute("SELECT * FROM neuron_usage WHERE day_utc = ?", (day,)).fetchone()
    used = int(row["neurons_est"]) if row else 0
    calls = int(row["calls_count"]) if row else 0
    cfg = get_cf_settings()
    return {
        "day_utc": day,
        "used": used,
        "limit": CF_DAILY_NEURON_LIMIT,
        "pct": round(min(100.0, (used / max(1, CF_DAILY_NEURON_LIMIT)) * 100.0), 1),
        "soft_cap_pct": cfg["cf_soft_cap_pct"],
        "auto_dispatch_enabled": cfg["auto_dispatch_enabled"],
        "offload_model": cfg["cf_offload_model"],
        "calls": calls,
        "configured": cf_configured(),
        "account_masked": cf_account_masked(),
        "image_model": CF_IMAGE_MODEL,
        "fallback_model": cfg.get("cf_fallback_model", "auto"),
        "simulate_429_armed": _SIMULATE_CF_429,
        "exhausted": used >= CF_DAILY_NEURON_LIMIT,
    }


def mark_cf_quota_exhausted(reason: str = "") -> None:
    """Pin today's neuron usage gauge at 100% so all subsequent flights route straight to fallback."""
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    now = utc_now()
    with _DB_LOCK, get_db() as conn:
        conn.execute(
            """
            INSERT INTO neuron_usage (day_utc, neurons_est, calls_count, updated_at)
            VALUES (?, ?, 1, ?)
            ON CONFLICT(day_utc)
            DO UPDATE SET neurons_est = MAX(neurons_est, excluded.neurons_est),
                          updated_at = excluded.updated_at
            """,
            (day, CF_DAILY_NEURON_LIMIT, now),
        )
        conn.commit()


def reset_daily_neuron_usage() -> dict[str, Any]:
    """Reset today's local neuron counter (useful after testing 429 failover)."""
    global _SIMULATE_CF_429
    _SIMULATE_CF_429 = False
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    now = utc_now()
    with _DB_LOCK, get_db() as conn:
        conn.execute(
            """
            INSERT INTO neuron_usage (day_utc, neurons_est, calls_count, updated_at)
            VALUES (?, 0, 0, ?)
            ON CONFLICT(day_utc)
            DO UPDATE SET neurons_est = 0, calls_count = 0, updated_at = excluded.updated_at
            """,
            (day, now),
        )
        conn.commit()
    return get_daily_neuron_usage()


def build_fallback_cascade(
    primary_model: str,
    *,
    installed_models: list[str],
    cf_exhausted: bool = False,
    privacy_locked: bool = False,
) -> list[str]:
    """Ordered provider fallback chain preserving 100% of mission context on 429, outage, or empty output."""
    cfg = get_cf_settings()
    n_info = get_daily_neuron_usage()
    cf_ok = bool(n_info.get("configured")) and not cf_exhausted and float(n_info.get("pct") or 0) < int(n_info.get("soft_cap_pct") or 90)
    candidates: list[str] = []

    def _add(m: str) -> None:
        m = (m or "").strip()
        if m and m != primary_model and m not in candidates:
            candidates.append(m)

    healthy_local = [m for m in installed_models if m != "qwen3:8b"] or list(installed_models)
    pref_fb = (cfg.get("cf_fallback_model") or "auto").strip()
    low_prim = (primary_model or "").lower()
    is_heavy_cf = any(k in low_prim for k in ("120b", "70b", "32b", "27b", "26b", "24b", "mistral", "gemma-4", "deepseek"))

    if primary_model.startswith("cf/"):
        if cf_ok and not privacy_locked:
            for alt_cf in (CF_DEFAULT_ANALYST_OFFLOAD, "cf/@cf/meta/llama-3.3-70b-instruct-fp8-fast", CF_DEFAULT_OFFLOAD_MODEL):
                if alt_cf != primary_model:
                    _add(alt_cf)
                    break
        if pref_fb and pref_fb != "auto" and pref_fb in healthy_local:
            _add(pref_fb)
        order = (
            ("qwen2.5:14b", "gemma4:latest", "gemma3:27b", "hermes3:8b", "qwen2.5:7b", "llama3.1:8b")
            if is_heavy_cf
            else ("hermes3:8b", "qwen2.5:7b", "qwen2.5:14b", "gemma4:latest", "llama3.1:8b")
        )
        for m in order:
            if m in healthy_local:
                _add(m)
        for m in healthy_local:
            _add(m)
    else:
        if cf_ok and not privacy_locked:
            _add(cfg.get("cf_offload_model") or CF_DEFAULT_OFFLOAD_MODEL)
        for m in ("qwen2.5:14b", "gemma4:latest", "hermes3:8b", "qwen2.5:7b", "llama3.1:8b"):
            if m in healthy_local:
                _add(m)
        for m in healthy_local:
            _add(m)

    return candidates[:3]


def _record_cf_neurons(est_neurons: int) -> None:
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    now = utc_now()
    with _DB_LOCK, get_db() as conn:
        conn.execute(
            """
            INSERT INTO neuron_usage (day_utc, neurons_est, calls_count, updated_at)
            VALUES (?, ?, 1, ?)
            ON CONFLICT(day_utc)
            DO UPDATE SET neurons_est = neurons_est + excluded.neurons_est,
                          calls_count = calls_count + 1,
                          updated_at = excluded.updated_at
            """,
            (day, max(1, int(est_neurons)), now),
        )
        conn.commit()


def call_cloudflare_pilot(
    prompt: str,
    *,
    model: str,
    system: str = "",
    num_predict: int = 1024,
    timeout: int = 120,
) -> tuple[str, str, dict[str, Any]]:
    """Call Cloudflare Workers AI OpenAI-compatible endpoint (bypasses local GPU lock for parallel flights!)."""
    global _SIMULATE_CF_429
    account_id = os.environ.get("CF_ACCOUNT_ID", "").strip()
    api_token = os.environ.get("CF_API_TOKEN", "").strip()
    if not account_id or not api_token:
        raise RuntimeError(
            "Cloudflare Workers AI not configured yet. Set CF_ACCOUNT_ID and CF_API_TOKEN env vars before starting Memport."
        )
    if _SIMULATE_CF_429:
        _SIMULATE_CF_429 = False
        mark_cf_quota_exhausted("Simulated 429 test")
        raise CloudflareQuotaError(
            "[SIMULATED 429 TEST] Cloudflare Workers AI daily 10,000-neuron limit reached — triggering fallback cascade!"
        )
    cf_model = model[3:] if model.startswith("cf/") else model
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1/chat/completions"
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    body = {"model": cf_model, "messages": messages, "max_tokens": num_predict, "temperature": 0.3}
    t0 = time.monotonic()
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_token}", "User-Agent": "Proto-Memport/0.8.4"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace").strip()
        except Exception:
            pass
        if _is_cf_quota_error(exc.code, err_body):
            mark_cf_quota_exhausted(f"HTTP {exc.code}: {err_body[:160]}")
            raise CloudflareQuotaError(f"Cloudflare Quota Exhausted (HTTP {exc.code}): {err_body or exc.reason}") from exc
        raise RuntimeError(f"Cloudflare HTTP {exc.code}: {err_body or exc.reason}") from exc
    dt = round(time.monotonic() - t0, 2)
    choice = (data.get("choices") or [{}])[0]
    msg_obj = choice.get("message") or {}
    text = str(msg_obj.get("content") or "").strip()
    reasoning_text = str(msg_obj.get("reasoning_content") or msg_obj.get("reasoning") or "").strip()
    usage = data.get("usage") or {}
    ptok = int(usage.get("prompt_tokens") or (len(prompt) // 4))
    ctok = int(usage.get("completion_tokens") or ((len(text) + len(reasoning_text)) // 4))
    est_neurons = estimate_cf_neurons(cf_model, ptok, ctok)
    _record_cf_neurons(est_neurons)
    meta = {
        "elapsed_sec": dt,
        "prompt_eval_count": ptok,
        "eval_count": ctok,
        "done_reason": choice.get("finish_reason") or "stop",
        "thinking_chars": len(reasoning_text),
        "provider": "cloudflare",
        "neurons_est": est_neurons,
    }
    return text, reasoning_text, meta


def call_cloudflare_image(
    prompt: str,
    *,
    slug: str = "illustration",
    steps: int = 4,
    model: str = CF_IMAGE_MODEL,
    timeout: int = 90,
) -> dict[str, Any]:
    """Generate a crisp editorial illustration via Cloudflare Workers AI (Flux.1 Schnell) into drafts/."""
    account_id = os.environ.get("CF_ACCOUNT_ID", "").strip()
    api_token = os.environ.get("CF_API_TOKEN", "").strip()
    if not account_id or not api_token:
        raise RuntimeError("Cloudflare Workers AI not configured yet (set CF_ACCOUNT_ID + CF_API_TOKEN in .env).")
    clean_prompt = re.sub(r"\s+", " ", (prompt or "").strip())[:900]
    if not clean_prompt:
        raise RuntimeError("Image prompt is empty.")
    cf_m = model[3:] if model.startswith("cf/") else model
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/run/{cf_m}"
    body = {"prompt": clean_prompt, "steps": max(1, min(8, int(steps)))}
    t0 = time.monotonic()
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_token}",
            "User-Agent": "Proto-Memport/0.7",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        err_body = ""
        try:
            err_body = exc.read().decode("utf-8", errors="replace").strip()
        except Exception:
            pass
        if _is_cf_quota_error(exc.code, err_body):
            mark_cf_quota_exhausted(f"Image HTTP {exc.code}: {err_body[:160]}")
            raise CloudflareQuotaError(f"Cloudflare Image Quota Exhausted (HTTP {exc.code}): {err_body or exc.reason}") from exc
        raise RuntimeError(f"Cloudflare Image HTTP {exc.code}: {err_body or exc.reason}") from exc

    img_bytes = b""
    ext = ".png"
    if "application/json" in ctype or raw[:1] == b"{":
        parsed = json.loads(raw.decode("utf-8", errors="replace"))
        b64 = (parsed.get("result") or {}).get("image") or parsed.get("image") or ""
        if not b64:
            raise RuntimeError(f"Cloudflare image response missing image payload: {str(parsed)[:240]}")
        img_bytes = base64.b64decode(b64)
        if img_bytes[:3] == b"\xff\xd8\xff":
            ext = ".jpg"
    else:
        img_bytes = raw
        if "jpeg" in ctype or img_bytes[:3] == b"\xff\xd8\xff":
            ext = ".jpg"
        elif "webp" in ctype:
            ext = ".webp"

    if len(img_bytes) < 512:
        raise RuntimeError(f"Cloudflare returned unexpectedly small image ({len(img_bytes)} bytes).")

    DRAFTS_DIR.mkdir(parents=True, exist_ok=True)
    safe_slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", (slug or "img").lower()).strip("-")[:36] or "img"
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    fname = f"img-{stamp}-{safe_slug}{ext}"
    out_path = DRAFTS_DIR / fname
    out_path.write_bytes(img_bytes)
    dt = round(time.monotonic() - t0, 2)
    est_neurons = estimate_cf_image_neurons(cf_m, steps)
    _record_cf_neurons(est_neurons)
    return {
        "ok": True,
        "filename": fname,
        "url": f"/drafts/{fname}",
        "bytes": len(img_bytes),
        "elapsed_sec": dt,
        "model": cf_m,
        "neurons_est": est_neurons,
        "prompt": clean_prompt,
    }


def resolve_dispatch_model(
    bay: dict[str, Any],
    *,
    bay_tools: list[str],
    fuel_preset: str,
    mission: str,
    is_chat_reply: bool,
    installed_models: list[str],
    upgrade_on_retry: bool = False,
    cart_sealed: bool = False,
    gpu_busy: bool | None = None,
    neuron_info: dict[str, Any] | None = None,
) -> tuple[str, str, bool]:
    """Deterministic 6-Signal Auto-Dispatch Router (Privacy Gate, Neuron Guard, GPU-Busy Offload, Upgrade-on-Retry)."""
    assigned = (bay.get("model") or DEFAULT_MODEL).strip()
    if assigned.startswith("external/"):
        return assigned, "External harness bay", False

    cfg = get_cf_settings()
    n_info = neuron_info if neuron_info is not None else get_daily_neuron_usage()
    cf_ok = bool(n_info.get("configured"))
    cf_pct = float(n_info.get("pct") or 0.0)
    soft_cap = int(n_info.get("soft_cap_pct") or cfg.get("cf_soft_cap_pct") or 90)
    local_only = bool(bay.get("local_only"))
    bay_auto = bool(bay.get("auto_dispatch", 1))
    global_auto = bool(cfg.get("auto_dispatch_enabled", True))
    is_gpu_busy = _OLLAMA_LOCK.locked() if gpu_busy is None else bool(gpu_busy)

    def _pick_local(prefer: tuple[str, ...] = ("qwen2.5:14b", "gemma4:latest", "qwen2.5:7b")) -> str:
        for m in prefer:
            if m in installed_models:
                return m
        return installed_models[0] if installed_models else DEFAULT_MODEL

    # Signal 1: Hard Privacy Gate (Local-Only / repo_scan / Sealed Cart / PII or USER ONLY prompt / Secret Guard!)
    sensitive_mission = bool(re.search(r"\b(user[\s_-]?only|pii|hipaa|confidential|private[\s_-]?key|secret)\b", mission or "", re.I)) or _has_secret_credential(mission or "")
    privacy_locked = local_only or ("repo_scan" in bay_tools) or cart_sealed or sensitive_mission
    if privacy_locked:
        if assigned.startswith("cf/"):
            loc = _pick_local(("qwen2.5:14b", "gemma4:latest", "qwen2.5:7b"))
            return loc, f"Signal 1 [Privacy Gate]: sensitive/local-only scope locked off cloud → routed to local {loc}", True
        if upgrade_on_retry:
            tier = classify_aircraft(assigned)["tier"]
            if tier == "1":
                up = _pick_local(("qwen2.5:14b", "gemma4:latest"))
                return up, f"Signal 6 [Upgrade-on-Retry · Local]: C1 → C2 ({up})", up != assigned
            if tier == "2":
                up = _pick_local(("gemma4:latest", "gemma3:27b", "gemma4:31b"))
                return up, f"Signal 6 [Upgrade-on-Retry · Local]: C2 → C3 ({up})", up != assigned
        return assigned, "Signal 1 [Privacy Gate]: pinned to local GPU", False

    # Signal 3: Daily Neuron Budget Failover (> soft_cap_pct% -> local Ollama)
    if assigned.startswith("cf/") and (not cf_ok or cf_pct >= soft_cap):
        loc = _pick_local(("qwen2.5:14b", "gemma4:latest", "qwen2.5:7b"))
        why = f"CF neurons at {cf_pct}% >= {soft_cap}% soft cap" if cf_ok else "CF credentials unset"
        return loc, f"Signal 3 [Neuron Guard]: {why} → failed over to local {loc}", True

    # Signal 6: Upgrade-on-Retry (bump one aircraft class cleanly)
    if upgrade_on_retry:
        tier = classify_aircraft(assigned)["tier"]
        if assigned.startswith("cf/") and cf_ok and cf_pct < soft_cap:
            if tier == "1":
                return CF_DEFAULT_ANALYST_OFFLOAD, f"Signal 6 [Upgrade-on-Retry]: C1 → C2 ({CF_DEFAULT_ANALYST_OFFLOAD})", True
            if tier == "2":
                return "cf/@cf/meta/llama-3.3-70b-instruct-fp8-fast", "Signal 6 [Upgrade-on-Retry]: C2 → C3 (cf/llama-3.3-70b-fp8-fast)", True
        else:
            if tier == "1":
                up = _pick_local(("qwen2.5:14b", "gemma4:latest"))
                return up, f"Signal 6 [Upgrade-on-Retry]: C1 → C2 ({up})", up != assigned
            if tier == "2":
                up = _pick_local(("gemma4:latest", "gemma3:27b", "gemma4:31b"))
                return up, f"Signal 6 [Upgrade-on-Retry]: C2 → C3 ({up})", up != assigned

    # Signal 2: Explicit Manual Override / Auto-Dispatch Disabled
    if not global_auto or not bay_auto or assigned.startswith("cf/"):
        return assigned, "Signal 2 [Direct Assignment]: flying assigned pilot model", False

    # Signal 4 & 5: GPU-Busy Parallel Offload (eligible brief/standard/chat flights offload off-GPU to Cloudflare!)
    if is_gpu_busy and cf_ok and cf_pct < soft_cap:
        if is_chat_reply or fuel_preset in ("brief", "standard"):
            target_cf = (
                cfg.get("cf_offload_model") or CF_DEFAULT_OFFLOAD_MODEL
                if (is_chat_reply or fuel_preset == "brief")
                else CF_DEFAULT_ANALYST_OFFLOAD
            )
            return (
                target_cf,
                f"Signal 4 [GPU-Busy Parallel Offload]: local RTX GPU busy & CF neurons {cf_pct}%<{soft_cap}% → parallel flight on {target_cf}",
                True,
            )
        return assigned, "Signal 5 [Heavy Synthesis]: feature/deep fuel kept on local Heavy GPU", False

    return assigned, "Signal 5 [Local Primary]: local GPU idle — flying assigned local model", False


def post_chat_message(
    channel: str,
    sender: str,
    text: str,
    *,
    sender_kind: str = "human",
    model: str = "",
    ref: str = "",
    meta: dict[str, Any] | None = None,
) -> int:
    now = utc_now()
    meta_str = json.dumps(meta or {}, ensure_ascii=False)[:12000]
    with _DB_LOCK, get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO chat_messages (channel, sender, sender_kind, model, text, ref, meta_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (channel.strip() or "ai-newsroom", sender.strip() or "managing-editor", sender_kind, model, text[:6000], ref, meta_str, now),
        )
        mid = int(cur.lastrowid or 0)
        conn.commit()
    return mid


AI_RSS_FEEDS: list[tuple[str, str, bool]] = [
    # (Source Name, Feed URL, ai_keyword_filter_required)
    ("TechCrunch AI", "https://techcrunch.com/category/artificial-intelligence/feed/", False),
    ("The Verge AI", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", False),
    ("MIT Tech Review", "https://www.technologyreview.com/topic/artificial-intelligence/feed", False),
    ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/technology-lab", True),
]
_AI_KW_RE = re.compile(r"\b(ai|llm|agent|model|openai|anthropic|google|gemini|claude|nvidia|gpu|neural|robot|copilot|inference|deepseek|meta|xai)\b", re.I)


def _fetch_single_rss(source: str, url: str, filter_ai: bool = False, per_feed: int = 4) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Proto-Memport/0.3 (+local-newsroom)"})
        with urllib.request.urlopen(req, timeout=7.0) as resp:
            raw = resp.read(600_000)
        root = ET.fromstring(raw)
        atom_ns = "{http://www.w3.org/2005/Atom}"
        items = root.findall(".//item") or root.findall(f".//{atom_ns}entry")
        for it in items:
            t_el = it.find("title")
            if t_el is None:
                t_el = it.find(f"{atom_ns}title")
            title = re.sub(r"\s+", " ", (t_el.text or "").strip()) if t_el is not None else ""
            if not title:
                continue
            if filter_ai and not _AI_KW_RE.search(title):
                continue
            link = ""
            l_el = it.find("link")
            if l_el is not None:
                link = (l_el.text or l_el.attrib.get("href") or "").strip()
            else:
                l_el = it.find(f"{atom_ns}link")
                if l_el is not None:
                    link = (l_el.attrib.get("href") or l_el.text or "").strip()
            pub = ""
            for tag in ("pubDate", "published", "updated", f"{atom_ns}published", f"{atom_ns}updated"):
                p_el = it.find(tag)
                if p_el is not None and p_el.text:
                    pub = p_el.text.strip()[:25]
                    break
            out.append(
                {
                    "source": source,
                    "title": title,
                    "url": link,
                    "created_at": pub or utc_now()[:19],
                    "points": "",
                    "comments": "",
                    "author": source,
                }
            )
            if len(out) >= per_feed:
                break
    except Exception:
        pass
    return out


def probe_rss_feed(url: str, filter_ai: bool = False) -> dict[str, Any]:
    """Live test-probe a candidate RSS/Atom URL so the user immediately sees if it parses cleanly."""
    if url.startswith("builtin://"):
        return {"ok": True, "count": 5, "sample": "Built-in Hacker News Algolia live AI query"}
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Proto-Memport/0.3 (+local-newsroom)"})
        with urllib.request.urlopen(req, timeout=7.0) as resp:
            raw = resp.read(600_000)
        root = ET.fromstring(raw)
        atom_ns = "{http://www.w3.org/2005/Atom}"
        items = root.findall(".//item") or root.findall(f".//{atom_ns}entry")
        sample = ""
        matched = 0
        for it in items:
            t_el = it.find("title")
            if t_el is None:
                t_el = it.find(f"{atom_ns}title")
            title = re.sub(r"\s+", " ", (t_el.text or "").strip()) if t_el is not None else ""
            if not title:
                continue
            if filter_ai and not _AI_KW_RE.search(title):
                continue
            matched += 1
            if not sample:
                sample = title[:90]
        return {"ok": matched > 0, "count": matched, "total_items": len(items), "sample": sample or "(0 matching items)"}
    except Exception as exc:
        return {"ok": False, "count": 0, "sample": "", "error": str(exc)[:140]}


def get_team_feeds(team_id: str) -> list[dict[str, Any]]:
    with _DB_LOCK, get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM team_feeds WHERE team_id = ? ORDER BY id ASC",
            (team_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def fetch_live_ai_headlines(query: str = "AI LLM agent memory", limit: int = 16, team_id: str = "ai-newsroom") -> list[dict[str, str]]:
    """Pull blended live stories across the team's enabled RSS/Atom feeds + optional HN Algolia."""
    hits: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    configured = get_team_feeds(team_id) if team_id else []
    enabled_feeds = [f for f in configured if f.get("enabled")]
    use_hn = False

    if enabled_feeds:
        per_feed = max(2, min(5, limit // max(1, len(enabled_feeds)) + 1))
        for f in enabled_feeds:
            if f["url"] == "builtin://hn-algolia":
                use_hn = True
                continue
            for item in _fetch_single_rss(f["source"], f["url"], filter_ai=bool(f.get("filter_ai")), per_feed=per_feed):
                u = item.get("url") or item["title"]
                if u not in seen_urls:
                    seen_urls.add(u)
                    hits.append(item)
    else:
        use_hn = True
        for source, feed_url, need_filter in AI_RSS_FEEDS:
            for item in _fetch_single_rss(source, feed_url, filter_ai=need_filter, per_feed=3):
                u = item.get("url") or item["title"]
                if u not in seen_urls:
                    seen_urls.add(u)
                    hits.append(item)

    if use_hn:
        q = urllib.parse.quote_plus(query[:100] or "AI agent")
        hn_url = f"https://hn.algolia.com/api/v1/search_by_date?query={q}&tags=story&hitsPerPage=5"
        try:
            req = urllib.request.Request(hn_url, headers={"User-Agent": "Proto-Memport/0.3"})
            with urllib.request.urlopen(req, timeout=8.0) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            for h in data.get("hits", []):
                title = (h.get("title") or "").strip()
                if not title:
                    continue
                link = (h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID', '')}").strip()
                if link in seen_urls:
                    continue
                seen_urls.add(link)
                hits.append(
                    {
                        "source": "Hacker News",
                        "title": title,
                        "url": link,
                        "created_at": str(h.get("created_at", ""))[:19],
                        "points": str(h.get("points") or 0),
                        "comments": str(h.get("num_comments") or 0),
                        "author": str(h.get("author") or ""),
                    }
                )
        except Exception as exc:
            if not hits:
                return [{"source": "Wire", "title": f"[Live fetch unavailable: {exc}]", "url": "", "created_at": utc_now(), "points": "0", "comments": "0", "author": ""}]

    return hits[:limit]


# ─────────────────────────────────────────────────────────────────────────────
# MEMBRAINE (8300 SSE MCP) PRIMARY-SOURCE READER + HN COMMENTS + RESOURCES
# ─────────────────────────────────────────────────────────────────────────────

class MembraineBridge:
    """Stdlib SSE MCP client for local Membraine web reader (http://127.0.0.1:8300/sse)."""

    def __init__(self, sse_url: str = DEFAULT_MEMBRAINE_URL):
        self.sse_url = sse_url
        self._health_ok = False
        self._health_ts = 0.0
        self._lock = threading.Lock()

    def check_health(self, force: bool = False) -> bool:
        now = time.monotonic()
        if not force and (now - self._health_ts) < 20.0:
            return self._health_ok
        try:
            req = urllib.request.Request(self.sse_url, headers={"Accept": "text/event-stream"})
            with _NO_PROXY.open(req, timeout=2.0) as resp:
                self._health_ok = resp.status == 200
        except Exception:
            self._health_ok = False
        self._health_ts = now
        return self._health_ok

    def call_tool(self, tool_name: str, arguments: dict[str, Any], timeout: float = 35.0) -> dict[str, Any]:
        """Run one isolated SSE MCP tool call against Membraine (handles 202 Accepted cleanly)."""
        with self._lock:
            base = self.sse_url.rsplit("/sse", 1)[0]
            ep_holder: list[str] = []
            res_holder: dict[int, dict[str, Any]] = {}
            err_holder: list[str] = []
            done_ev = threading.Event()
            ep_ev = threading.Event()

            def _sse_reader() -> None:
                try:
                    req = urllib.request.Request(self.sse_url, headers={"Accept": "text/event-stream"})
                    with _NO_PROXY.open(req, timeout=timeout) as resp:
                        ev_name = ""
                        for raw in resp:
                            if done_ev.is_set():
                                break
                            line = raw.decode("utf-8", errors="replace").strip()
                            if line.startswith("event:"):
                                ev_name = line[6:].strip()
                            elif line.startswith("data:"):
                                data = line[5:].strip()
                                if ev_name == "endpoint":
                                    ep_holder.append(data)
                                    ep_ev.set()
                                else:
                                    try:
                                        msg = json.loads(data)
                                        if isinstance(msg, dict) and "id" in msg:
                                            res_holder[int(msg["id"])] = msg
                                            if int(msg["id"]) == 2:
                                                done_ev.set()
                                                break
                                    except json.JSONDecodeError:
                                        pass
                except Exception as exc:
                    if not done_ev.is_set():
                        err_holder.append(str(exc))
                        ep_ev.set()
                        done_ev.set()

            t = threading.Thread(target=_sse_reader, daemon=True)
            t.start()
            if not ep_ev.wait(5.0) or not ep_holder:
                done_ev.set()
                raise RuntimeError(f"Membraine SSE handshake failed: {err_holder[0] if err_holder else 'timeout'}")

            post_url = f"{base}{ep_holder[0]}" if ep_holder[0].startswith("/") else ep_holder[0]

            def _post(obj: dict[str, Any]) -> None:
                req = urllib.request.Request(
                    post_url,
                    data=json.dumps(obj).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                try:
                    with _NO_PROXY.open(req, timeout=8.0) as _r:
                        pass
                except http.client.IncompleteRead:
                    pass

            _post(
                {
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {},
                        "clientInfo": {"name": "proto-memport", "version": "0.4.0"},
                    },
                }
            )
            time.sleep(0.15)
            _post({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
            _post(
                {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/call",
                    "params": {"name": tool_name, "arguments": arguments},
                }
            )
            done_ev.wait(timeout)
            done_ev.set()
            if 2 not in res_holder:
                raise RuntimeError(f"Membraine {tool_name} failed: {err_holder[0] if err_holder else 'timeout'}")
            msg = res_holder[2]
            if "error" in msg:
                raise RuntimeError(str(msg["error"]))
            res = msg.get("result", {})
            texts = [c.get("text", "") for c in res.get("content", []) if isinstance(c, dict) and c.get("type") == "text"]
            joined = "\n".join(texts).strip()
            try:
                parsed = json.loads(joined)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                pass
            return {"text": joined}

    def fetch_article(self, url: str, query: str = "", max_chars: int = 2400) -> dict[str, Any]:
        """Fetch sanitized primary-source article markdown via Membraine (with injection scan)."""
        if query:
            data = self.call_tool("web_fetch_search", {"url": url, "query": query, "top_k": 4}, timeout=35.0)
            chunks = data.get("chunks") or []
            body = "\n\n".join(str(c.get("text", c) if isinstance(c, dict) else c) for c in chunks)
        else:
            data = self.call_tool("web_fetch_all", {"url": url}, timeout=35.0)
            body = str(data.get("markdown") or data.get("content") or data.get("text") or "")
        threats = data.get("threats") or []
        title = str(data.get("title") or "")
        return {
            "url": url,
            "title": title,
            "text": body.strip()[:max_chars],
            "threats_count": len(threats) if isinstance(threats, list) else 0,
        }


MEMBRAINE = MembraineBridge(DEFAULT_MEMBRAINE_URL)


def _strip_html(raw: str) -> str:
    txt = html.unescape(raw or "")
    txt = re.sub(r"<p\s*/?>", "\n", txt, flags=re.I)
    txt = re.sub(r"<[^>]+>", "", txt)
    return re.sub(r"\n{3,}", "\n\n", txt).strip()


def fetch_hn_item_comments(item_id: str, max_comments: int = 10, max_chars: int = 2600) -> dict[str, Any]:
    """Fetch a Hacker News story and top founder/community comments via Algolia Items API."""
    url = f"https://hn.algolia.com/api/v1/items/{urllib.parse.quote(str(item_id).strip())}"
    req = urllib.request.Request(url, headers={"User-Agent": "Proto-Memport/0.4"})
    with urllib.request.urlopen(req, timeout=10.0) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    title = str(data.get("title") or f"HN Item #{item_id}")
    author = str(data.get("author") or "")
    story_url = str(data.get("url") or f"https://news.ycombinator.com/item?id={item_id}")
    lines = [f"HN STORY #{item_id}: {title} (by {author}) | {story_url}"]
    if data.get("text"):
        lines.append("POST TEXT:\n" + _strip_html(str(data["text"]))[:800])
    children = data.get("children") or []
    kept = 0
    for ch in children:
        if kept >= max_comments:
            break
        ctext = _strip_html(str(ch.get("text") or ""))
        if not ctext:
            continue
        cauth = str(ch.get("author") or "anon")
        lines.append(f"- [{cauth}]: {ctext[:360]}")
        kept += 1
    return {
        "item_id": str(item_id),
        "title": title,
        "url": f"https://news.ycombinator.com/item?id={item_id}",
        "comments_read": kept,
        "text": "\n".join(lines)[:max_chars],
    }


_WMO_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Depositing rime fog",
    51: "Light drizzle", 53: "Moderate drizzle", 55: "Dense drizzle",
    61: "Slight rain", 63: "Moderate rain", 65: "Heavy rain",
    71: "Slight snow", 73: "Moderate snow", 75: "Heavy snow",
    80: "Rain showers", 81: "Moderate rain showers", 82: "Violent rain showers",
    95: "Thunderstorm",
}


def fetch_weather_forecast(location_query: str, days: int = 7) -> dict[str, Any]:
    """Fetch live weather forecast via Open-Meteo (zero API key, stdlib only)."""
    clean_q = re.sub(r"\b(downtown|metro|area|city of)\b", "", location_query, flags=re.I).strip(" ,.")
    # Prefer just city name for Open-Meteo geocoder, use state/region hint to pick best match
    parts = [p.strip() for p in re.split(r"[,\s]+", clean_q) if p.strip()]
    city_q = clean_q.split(",")[0].strip() if "," in clean_q else (" ".join(parts[:2]) if len(parts) > 1 and len(parts[-1]) > 2 else (parts[0] if parts else "Portland"))
    state_hint = clean_q.lower()
    geo_url = f"https://geocoding-api.open-meteo.com/v1/search?name={urllib.parse.quote_plus(city_q)}&count=6&language=en&format=json"
    geo = json.loads(urllib.request.urlopen(urllib.request.Request(geo_url, headers={"User-Agent": "Proto-Memport/0.4"}), timeout=8.0).read().decode("utf-8"))
    results = geo.get("results") or []
    if not results and len(parts) > 1:
        geo_url = f"https://geocoding-api.open-meteo.com/v1/search?name={urllib.parse.quote_plus(parts[0])}&count=6&language=en&format=json"
        geo = json.loads(urllib.request.urlopen(urllib.request.Request(geo_url, headers={"User-Agent": "Proto-Memport/0.4"}), timeout=8.0).read().decode("utf-8"))
        results = geo.get("results") or []
    if not results:
        raise RuntimeError(f"Location '{location_query}' not found by Open-Meteo geocoder")

    chosen = results[0]
    for r in results:
        admin = str(r.get("admin1") or "").lower()
        cc = str(r.get("country_code") or "").lower()
        if (admin and admin in state_hint) or (admin == "oregon" and re.search(r"\bor\b", state_hint)):
            chosen = r
            break
        if cc == "us" and re.search(r"\b(us|usa|or|wa|ca|ny|tx|fl|il|co)\b", state_hint):
            chosen = r

    lat, lon = chosen["latitude"], chosen["longitude"]
    fc_url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
        f"&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m"
        f"&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code"
        f"&temperature_unit=fahrenheit&wind_speed_unit=mph&timezone=auto&forecast_days={min(14, max(3, days))}"
    )
    fc = json.loads(urllib.request.urlopen(urllib.request.Request(fc_url, headers={"User-Agent": "Proto-Memport/0.4"}), timeout=8.0).read().decode("utf-8"))
    loc_label = ", ".join(x for x in [chosen.get("name"), chosen.get("admin1"), chosen.get("country")] if x)
    cur = fc.get("current") or {}
    lines = [
        f"LIVE WEATHER FOR: {loc_label} (lat={lat:.3f}, lon={lon:.3f}, tz={fc.get('timezone')})",
        f"Current: {cur.get('temperature_2m')}°F, {_WMO_CODES.get(cur.get('weather_code'), 'code ' + str(cur.get('weather_code')))}, "
        f"humidity {cur.get('relative_humidity_2m')}%, wind {cur.get('wind_speed_10m')} mph",
        "Daily Forecast:",
    ]
    d = fc.get("daily") or {}
    for dt_s, tmax, tmin, pop, wcode in zip(
        d.get("time", []),
        d.get("temperature_2m_max", []),
        d.get("temperature_2m_min", []),
        d.get("precipitation_probability_max", []),
        d.get("weather_code", []),
    ):
        lines.append(f"- {dt_s}: High {tmax}°F / Low {tmin}°F · {_WMO_CODES.get(wcode, 'Mixed')} · Precip prob {pop}%")
    return {"location": loc_label, "text": "\n".join(lines), "url": "https://open-meteo.com/"}


def _extract_weather_location(text: str) -> str:
    if not re.search(r"\b(weather|forecast|temperature|rain|snow|humid)\b", text, flags=re.I):
        return ""
    m = re.search(r"\b(?:weather|forecast|temperature)\s+(?:in|for|at)\s+([A-Za-z][A-Za-z\s.,-]{1,42}?)(?:\s+(?:will|be|on|today|tomorrow|this|next)\b|[?.!\n]|$)", text, flags=re.I)
    if m:
        return m.group(1).strip(" ,.")
    m2 = re.search(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?(?:,\s*[A-Z]{2}|\s+(?:Oregon|Washington|California|Texas|New York)))\b", text)
    if m2:
        return m2.group(1).strip(" ,.")
    return ""


def fetch_web_search(query: str, limit: int = 5) -> dict[str, Any]:
    """Zero-key, zero-CAPTCHA general web search combining Wikipedia Search API + HN Algolia."""
    q = query.strip()[:180]
    if not q:
        return {"query": "", "results": [], "text": ""}
    results: list[dict[str, str]] = []
    hdrs = {"User-Agent": "Proto-Memport/0.5 (local agentic workbench)"}

    # 1. Wikipedia Action Search API (general knowledge, places, concepts, people)
    try:
        wurl = f"https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={urllib.parse.quote_plus(q)}&srlimit={min(3, limit)}&format=json"
        wdata = json.loads(urllib.request.urlopen(urllib.request.Request(wurl, headers=hdrs), timeout=7.0).read().decode("utf-8"))
        for hit in (wdata.get("query") or {}).get("search", []):
            title = str(hit.get("title") or "").strip()
            snip = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html.unescape(str(hit.get("snippet") or "")))).strip()
            if title:
                results.append({
                    "source": "Wikipedia",
                    "title": title,
                    "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_")),
                    "snippet": snip[:240],
                })
    except Exception:
        pass

    # 2. Hacker News Algolia Search API (tech, AI, software, primary-source links)
    try:
        rem = max(2, limit - len(results))
        hurl = f"https://hn.algolia.com/api/v1/search?query={urllib.parse.quote_plus(q)}&tags=story&hitsPerPage={rem}"
        hdata = json.loads(urllib.request.urlopen(urllib.request.Request(hurl, headers=hdrs), timeout=7.0).read().decode("utf-8"))
        for hit in hdata.get("hits", []):
            title = str(hit.get("title") or "").strip()
            h_url = str(hit.get("url") or "").strip() or f"https://news.ycombinator.com/item?id={hit.get('objectID', '')}"
            pts = hit.get("points") or 0
            cmts = hit.get("num_comments") or 0
            dt = str(hit.get("created_at") or "")[:10]
            if title and h_url.startswith("http"):
                results.append({
                    "source": "Web/HN",
                    "title": title,
                    "url": h_url,
                    "snippet": f"{dt} · {pts} pts, {cmts} comments" if pts else dt,
                })
    except Exception:
        pass

    lines = [f"LIVE WEB SEARCH QUERY: {q}"]
    for i, r in enumerate(results[:limit], 1):
        lines.append(f"{i}. [{r['source']}] [{r['title']}]({r['url']})" + (f" — {r['snippet']}" if r["snippet"] else ""))
    return {"query": q, "results": results[:limit], "text": "\n".join(lines) if results else ""}


def _extract_web_search_query(mission: str, cue_blob: str, role: str, is_chat_reply: bool) -> str:
    """Decide whether to trigger live general web search and extract a concise query."""
    # Never hijack explicit weather queries or pure article-recall questions
    m_explicit = re.search(r"(?:search(?:\s+the\s+web)?(?:\s+for)?|look\s+up|google|find\s+info\s+on|web_search:)\s*[:\-]?\s*([^\n?.!]{3,110})", cue_blob, flags=re.I)
    if m_explicit:
        return m_explicit.group(1).strip(" \"'.,")
    if role == "generalist" and not _extract_weather_location(cue_blob):
        # Extract first meaningful line from mission/ticket
        clean = re.sub(r"^\[(?:CHAT|OPEN TICKET|ORDER|TEAM BROADCAST)[^\]]*\]\s*", "", mission.strip(), flags=re.I)
        clean = re.sub(r"@[\w.-]+", "", clean).strip()
        first_line = clean.splitlines()[0].strip() if clean else ""
        if len(first_line) >= 8 and not re.search(r"\b(your cart|show me the article|latest draft|wrap up)\b", first_line, flags=re.I):
            return first_line[:110]
    if is_chat_reply:
        clean = re.sub(r"^\[CHAT[^\]]*\]\s*", "", mission.strip(), flags=re.I)
        clean = re.sub(r"@[\w.-]+", "", clean).strip()
        if re.search(r"\b(latest|news about|who is|what is|price of|when did|find|search|look up)\b", clean, flags=re.I) and not re.search(r"\b(article|draft|cart|blog|name)\b", clean, flags=re.I):
            return clean.splitlines()[0].strip()[:110]
    return ""


_POLYMATH_QUERIES: dict[str, str] = {
    "poly-linguist": "categorical compositional distributional semantics DisCoCat formal grammar vector embeddings",
    "poly-aiml": "Platonic Representation Hypothesis vector symbolic architecture hyperdimensional computing modern Hopfield attractor",
    "poly-physicist": "Noether symmetry gauge invariance Hamiltonian energy landscape neural representation manifold",
    "poly-math": "category theory sheaf theory manifold alignment Gromov Wasserstein Procrustes embedding space",
    "poly-music": "geometric music theory Tymoczko orbifold Tonnetz tonal tension attractor dynamics embeddings",
    "poly-pi": "representation alignment hyperdimensional computing attractor dynamics cross-domain embeddings",
}


def fetch_academic_papers(query: str, limit: int = 6) -> dict[str, Any]:
    """Zero-key, zero-CAPTCHA academic literature search combining arXiv Atom API + OpenAlex Works API."""
    q = query.strip()[:180]
    if not q:
        return {"query": "", "papers": [], "text": ""}
    papers: list[dict[str, str]] = []
    hdrs = {"User-Agent": "Proto-Memport/0.6 (local academic workbench; mailto:memport@project-you.local)"}

    # 1. OpenAlex Works REST API (peer-reviewed journals, conferences, citation counts & DOIs)
    try:
        oa_url = (
            f"https://api.openalex.org/works?search={urllib.parse.quote_plus(q)}"
            f"&per-page={min(4, limit)}&sort=relevance_score:desc"
            f"&select=id,title,publication_year,doi,cited_by_count,authorships,primary_location"
        )
        oa = json.loads(urllib.request.urlopen(urllib.request.Request(oa_url, headers=hdrs), timeout=9.0).read().decode("utf-8"))
        for w in oa.get("results") or []:
            title = str(w.get("title") or "").strip()
            if not title:
                continue
            authors = [
                (a.get("author") or {}).get("display_name", "")
                for a in (w.get("authorships") or [])[:3]
                if (a.get("author") or {}).get("display_name")
            ]
            auth_s = ", ".join(authors) + (" et al." if len(w.get("authorships") or []) > 3 else "")
            year = str(w.get("publication_year") or "")
            cites = int(w.get("cited_by_count") or 0)
            venue = ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or ""
            url = str(w.get("doi") or w.get("id") or "").strip()
            papers.append({
                "source": "OpenAlex",
                "title": title,
                "authors": auth_s or "Unknown",
                "year": year,
                "venue": venue[:60],
                "citations": str(cites),
                "url": url,
                "abstract": "",
            })
    except Exception:
        pass

    # 2. arXiv Atom API (fresh preprints + abstract snippets!)
    try:
        terms = [t for t in re.findall(r"[A-Za-z0-9-]+", q) if len(t) > 2][:6]
        arxiv_q = "+AND+".join(f"all:{urllib.parse.quote_plus(t)}" for t in terms[:4]) if terms else urllib.parse.quote_plus(q)
        ax_url = f"https://export.arxiv.org/api/query?search_query={arxiv_q}&start=0&max_results={min(4, limit)}&sortBy=relevance"
        raw_xml = urllib.request.urlopen(urllib.request.Request(ax_url, headers=hdrs), timeout=9.0).read().decode("utf-8", errors="replace")
        root = ET.fromstring(raw_xml)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        seen_t = {p["title"].lower() for p in papers}
        for entry in root.findall("a:entry", ns):
            title = re.sub(r"\s+", " ", (entry.findtext("a:title", default="", namespaces=ns) or "")).strip()
            if not title or title.lower() in seen_t:
                continue
            seen_t.add(title.lower())
            aid_url = (entry.findtext("a:id", default="", namespaces=ns) or "").strip().replace("http://", "https://")
            pub = (entry.findtext("a:published", default="", namespaces=ns) or "")[:4]
            auths = [a.findtext("a:name", default="", namespaces=ns) or "" for a in entry.findall("a:author", ns)[:3]]
            auth_s = ", ".join(a for a in auths if a) + (" et al." if len(entry.findall("a:author", ns)) > 3 else "")
            abst = re.sub(r"\s+", " ", (entry.findtext("a:summary", default="", namespaces=ns) or "")).strip()[:240]
            papers.append({
                "source": "arXiv",
                "title": title,
                "authors": auth_s or "Unknown",
                "year": pub,
                "venue": "arXiv",
                "citations": "",
                "url": aid_url,
                "abstract": abst,
            })
    except Exception:
        pass

    lines = [f"VERIFIED ACADEMIC LITERATURE QUERY: {q}"]
    for i, p in enumerate(papers[:limit], 1):
        meta_bits = [b for b in (p["authors"], p["year"], p["venue"], f"{p['citations']} cites" if p["citations"] else "") if b]
        lines.append(f"{i}. [{p['source']}] [{p['title']}]({p['url']}) — {' · '.join(meta_bits)}")
        if p["abstract"]:
            lines.append(f"   Abstract: {p['abstract']}...")
    return {"query": q, "papers": papers[:limit], "text": "\n".join(lines) if papers else ""}


def _build_paper_search_query(bay_id: str, bay_label: str, mission: str, cue_blob: str) -> str:
    if bay_id in _POLYMATH_QUERIES:
        # Combine discipline core query with any extra user focus keywords
        clean_m = re.sub(r"\[[^\]]+\]", "", mission or "").strip()
        extra = " ".join(re.findall(r"[A-Za-z][A-Za-z0-9-]{3,}", clean_m)[:4])
        base = _POLYMATH_QUERIES[bay_id]
        return f"{base} {extra}".strip()[:160]
    clean = re.sub(r"\[[^\]]+\]", "", mission or cue_blob).strip()
    clean = re.sub(r"@[\w.-]+", "", clean).strip()
    first_line = clean.splitlines()[0].strip() if clean else ""
    return first_line[:130] if len(first_line) >= 8 else ""


def run_readonly_repo_scan(visible_resources: list[dict[str, Any]], max_chars: int = 4400) -> dict[str, Any]:
    """Strictly read-only codebase & git audit confined to TESTBED_DIR / HERE (never writes or executes repo code)."""
    target_dir = HERE
    for r in visible_resources:
        if r.get("kind") == "dir":
            uri = str(r.get("uri") or "").strip().replace("\\", "/")
            if not uri or uri in (".", "./"):
                target_dir = HERE
                break
            stripped = uri[len("memport-proto/"):] if uri.startswith("memport-proto/") else uri
            for base, cand in ((TESTBED_DIR, uri), (HERE, stripped), (HERE, uri)):
                p = (base / cand).resolve()
                try:
                    p.relative_to(base.resolve())
                except ValueError:
                    continue
                if p.exists() and p.is_dir():
                    target_dir = p
                    break
            break

    lines: list[str] = [f"TARGET REPO DIRECTORY (READ-ONLY): {target_dir.name}/"]
    # 1. Read-only git status, recent commits & diff stat
    if (target_dir / ".git").exists():
        for label, cmd in (
            ("GIT STATUS", ["git", "-C", str(target_dir), "status", "--short"]),
            ("RECENT COMMITS", ["git", "-C", str(target_dir), "log", "-n", "6", "--oneline"]),
            ("GIT DIFF STAT", ["git", "-C", str(target_dir), "diff", "--stat"]),
        ):
            try:
                out = subprocess.check_output(cmd, stderr=subprocess.DEVNULL, text=True, timeout=4.0).strip()
                if out:
                    lines.append(f"\n[{label}]\n" + out[:700])
            except Exception:
                pass

    # 2. Inventory source files & static health/security/stub signals
    skip_dirs = {".git", "__pycache__", "node_modules", ".venv", "venv", "drafts", "cartridges"}
    src_exts = {".py", ".js", ".ts", ".tsx", ".html", ".ps1", ".sh", ".md", ".json"}
    file_stats: list[str] = []
    findings: list[str] = []
    audit_rules = [
        ("STUB/TODO", re.compile(r"\b(?:TODO|FIXME|XXX|HACK|NotImplementedError)\b")),
        ("EXEC/EVAL", re.compile(r"\b(?:eval|exec)\s*\(")),
        ("SUBPROC_SHELL", re.compile(r"shell\s*=\s*True")),
        ("BARE_EXCEPT", re.compile(r"^\s*except\s*:\s*$")),
        ("UNSAFE_LOAD", re.compile(r"\b(?:pickle\.loads?|yaml\.load)\s*\(")),
        ("TLS_VERIFY_OFF", re.compile(r"verify\s*=\s*False")),
        ("XSS_SINK", re.compile(r"\.innerHTML\s*=(?![^\n]*esc\()")),
    ]
    scanned_files = 0
    total_hits = 0
    per_file_tag: dict[tuple[str, str], int] = {}
    for root_p, dirnames, filenames in os.walk(target_dir):
        dirnames[:] = [d for d in sorted(dirnames) if d not in skip_dirs]
        for fn in sorted(filenames):
            fp = Path(root_p) / fn
            if fp.suffix.lower() not in src_exts or fp.name.endswith(".email.html"):
                continue
            try:
                rel = str(fp.relative_to(target_dir)).replace("\\", "/")
                raw = fp.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            scanned_files += 1
            lc = raw.count("\n") + 1
            file_stats.append(f"- {rel} ({lc} lines, {round(fp.stat().st_size / 1024.0, 1)} KB)")
            if fp.suffix.lower() in (".py", ".js", ".ts", ".tsx", ".html", ".ps1", ".sh"):
                for lno, ltxt in enumerate(raw.splitlines(), 1):
                    for tag, rx in audit_rules:
                        if rx.search(ltxt):
                            total_hits += 1
                            key = (rel, tag)
                            per_file_tag[key] = per_file_tag.get(key, 0) + 1
                            if per_file_tag[key] <= 4 and len(findings) < 36:
                                snippet = ltxt.strip()[:95]
                                # Redact any literal token-looking runs just in case
                                snippet = re.sub(r"[A-Za-z0-9_-]{28,}", "<REDACTED>", snippet)
                                findings.append(f"- [{tag}] {rel}:{lno} -> {snippet}")

    capped = [f"{rel} [{tag}]: {cnt} total" for (rel, tag), cnt in sorted(per_file_tag.items()) if cnt > 4]
    lines.append(f"\n[SOURCE INVENTORY · {scanned_files} files]\n" + "\n".join(file_stats[:28]))
    if findings:
        cap_note = (" · capped summary: " + "; ".join(capped)) if capped else ""
        lines.append(f"\n[STATIC AUDIT SIGNALS · {total_hits} total hit(s){cap_note} (verify each in context!)]\n" + "\n".join(findings[:32]))
    else:
        lines.append("\n[STATIC AUDIT SIGNALS]\n- 0 heuristic hits across scanned files.")
    text = "\n".join(lines)[:max_chars]
    return {"dir": target_dir.name, "files": scanned_files, "findings": total_hits, "text": text}


def get_latest_flight_trail(bay_id: str) -> list[dict[str, Any]]:
    """Return chronological steps of the bay's most recent flight (from latest TAKEOFF onward)."""
    with _DB_LOCK, get_db() as conn:
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM flight_log WHERE bay_id = ? ORDER BY id DESC LIMIT 30",
                (bay_id,),
            ).fetchall()
        ]
    if not rows:
        return []
    trail: list[dict[str, Any]] = []
    for r in rows:
        trail.append(r)
        if r.get("phase") == "TAKEOFF":
            break
    trail.reverse()
    return trail


def get_bay_tools(bay: dict[str, Any]) -> list[str]:
    raw = bay.get("tools_json") or ""
    try:
        parsed = json.loads(raw) if isinstance(raw, str) else raw
        if isinstance(parsed, list) and parsed:
            return [str(x).strip() for x in parsed if str(x).strip()]
    except Exception:
        pass
    role = (bay.get("role") or "generalist").lower()
    return list(DEFAULT_TOOLS_BY_ROLE.get(role, DEFAULT_TOOLS_BY_ROLE["generalist"]))


def get_visible_resources_for_bay(bay_id: str, team_id: str) -> list[dict[str, Any]]:
    """Return enabled resources visible to this bay (strictly excludes scope_type='user'!)."""
    with _DB_LOCK, get_db() as conn:
        rows = conn.execute(
            """
            SELECT * FROM resources
             WHERE enabled = 1
               AND (
                    scope_type = 'everyone'
                 OR (scope_type = 'team' AND scope_id = ? AND ? != '')
                 OR (scope_type = 'bay' AND scope_id = ?)
               )
             ORDER BY id ASC
            """,
            (team_id, team_id, bay_id),
        ).fetchall()
    return [dict(r) for r in rows]


def _format_resources_context(resources: list[dict[str, Any]]) -> str:
    if not resources:
        return ""
    lines = []
    for r in resources:
        scope_tag = r["scope_type"] if not r["scope_id"] else f"{r['scope_type']}:{r['scope_id']}"
        lines.append(f"- [{r['kind'].upper()} · {scope_tag}] {r['label']} -> {r['uri']}" + (f" ({r['notes']})" if r.get("notes") else ""))
        # Safely preview confined files inside TESTBED_DIR (up to 3800 chars so full seed transcripts fit cleanly)
        if r["kind"] == "file":
            doc = read_draft_file(r["uri"])
            if doc and doc.get("markdown"):
                lines.append("  FILE EXCERPT:\n  " + doc["markdown"][:3800].replace("\n", "\n  "))
    return "\n".join(lines)[:4800]


# ─────────────────────────────────────────────────────────────────────────────
# LIGHTWEIGHT MEMBOT MCP BRIDGE (RATE-LIMIT SAFE)
# ─────────────────────────────────────────────────────────────────────────────

class MembotBridge:
    def __init__(self, url: str = DEFAULT_MEMBOT_URL, api_key: str = ""):
        self.url = url
        self.api_key = api_key
        self.session_id: str | None = None
        self._req_id = 0
        self._lock = threading.Lock()
        self._cache_pool: dict[str, dict[str, Any]] = {}
        self._cache_pool_ts: float = 0.0
        self._last_error: str = ""

    def _post(self, payload: dict[str, Any], expect_response: bool = True) -> dict[str, Any] | None:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(
            self.url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with _NO_PROXY.open(req, timeout=25.0) as resp:
            sid = resp.headers.get("Mcp-Session-Id") or resp.headers.get("mcp-session-id")
            if sid:
                self.session_id = sid
            if not expect_response or resp.status == 202:
                return None
            raw = resp.read().decode("utf-8", errors="replace").strip()
            if not raw:
                return None
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "text/event-stream" in ctype or raw.startswith("event:") or raw.startswith("data:"):
                last_json = None
                for line in raw.splitlines():
                    if line.startswith("data:"):
                        p = line[5:].strip()
                        if p:
                            try:
                                obj = json.loads(p)
                                if isinstance(obj, dict):
                                    last_json = obj
                            except json.JSONDecodeError:
                                pass
                return last_json
            return json.loads(raw)

    def _ensure_init(self) -> None:
        if self.session_id:
            return
        self._req_id += 1
        self._post(
            {
                "jsonrpc": "2.0",
                "id": self._req_id,
                "method": "initialize",
                "params": {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "proto-memport", "version": "0.2.0"},
                },
            }
        )
        self._post(
            {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
            expect_response=False,
        )

    def call_tool(self, name: str, arguments: dict[str, Any]) -> str:
        with self._lock:
            for attempt in range(2):
                try:
                    self._ensure_init()
                    self._req_id += 1
                    res = self._post(
                        {
                            "jsonrpc": "2.0",
                            "id": self._req_id,
                            "method": "tools/call",
                            "params": {"name": name, "arguments": arguments},
                        }
                    )
                    if not res:
                        raise RuntimeError("Empty MCP response")
                    if "error" in res:
                        raise RuntimeError(str(res["error"]))
                    result = res.get("result", {})
                    texts = [
                        c.get("text", "")
                        for c in result.get("content", [])
                        if isinstance(c, dict) and c.get("type") == "text"
                    ]
                    joined = "\n".join(texts).strip()
                    if result.get("isError"):
                        raise RuntimeError(joined)
                    self._last_error = ""
                    return joined
                except Exception as exc:
                    self._last_error = str(exc)
                    if attempt == 0 and "rate limit" not in str(exc).lower():
                        self.session_id = None
                        continue
                    raise

    def get_membox_pool(self, force: bool = False) -> tuple[dict[str, dict[str, Any]], str]:
        now = time.monotonic()
        if not force and (now - self._cache_pool_ts) < 10.0:
            return dict(self._cache_pool), self._last_error
        try:
            text = self.call_tool("membox_list", {})
            parsed: dict[str, dict[str, Any]] = {}
            for line in text.splitlines():
                m = re.search(
                    r"'([^']+)'\s+role=(\S+)\s+n_patterns=(\d+)\s+lock_holder=(\S+)\s+acquires=(\d+)",
                    line,
                )
                if m:
                    cid = m.group(1)
                    parsed[cid] = {
                        "cart_id": cid,
                        "role": None if m.group(2) == "None" else m.group(2),
                        "n_patterns": int(m.group(3)),
                        "lock_holder": m.group(4),
                        "acquires": int(m.group(5)),
                        "mounted": True,
                    }
            self._cache_pool = parsed
            self._cache_pool_ts = now
            return dict(parsed), ""
        except Exception as exc:
            self._cache_pool_ts = now
            return dict(self._cache_pool), str(exc)

    def ensure_mounted(self, cart_id: str, role: str = "memport_agent") -> bool:
        pool, _ = self.get_membox_pool()
        if cart_id in pool:
            return True
        cpath = resolve_cart_file(cart_id)
        if not cpath or not cpath.exists():
            return False
        self.call_tool(
            "membox_mount",
            {"cart_id": cart_id, "cart_path": str(cpath), "role": role},
        )
        self._cache_pool_ts = 0.0
        return True

    def create_and_mount_cart(self, cart_id: str, briefing: str = "") -> dict[str, Any]:
        """Create a missing cartridge via Membot create_cartridge (never routing around refusals)."""
        existing = resolve_cart_file(cart_id)
        if existing and existing.exists():
            self.ensure_mounted(cart_id)
            return {"cart_id": cart_id, "ok": True, "already_exists": True, "message": "Already exists and mounted."}
        raw = self.call_tool("create_cartridge", {"name": cart_id, "briefing": briefing})
        ok = '"status": "ok"' in raw or '"status":"ok"' in raw or "draft 1" in raw.lower()
        if ok:
            self._cache_pool_ts = 0.0
            try:
                self.ensure_mounted(cart_id)
            except Exception:
                pass
        return {"cart_id": cart_id, "ok": ok, "already_exists": False, "message": raw}

    def imprint(
        self,
        *,
        cart_id: str,
        text: str,
        agent_id: str,
        tags: str,
        reasoning: str,
        origin: str = "agent",
    ) -> str:
        if not self.ensure_mounted(cart_id):
            raise RuntimeError(f"Cartridge '{cart_id}' does not exist in cartridges/ yet.")
        clean_text, red_t = _guard_redact(text)
        clean_reason, red_r = _guard_redact(reasoning)
        eff_tags = tags
        if (red_t or red_r) and "secret_redacted" not in eff_tags:
            eff_tags = f"{eff_tags},secret_redacted" if eff_tags else "secret_redacted"
        out = self.call_tool(
            "membox_imprint",
            {
                "cart_id": cart_id,
                "text": clean_text,
                "agent_id": agent_id,
                "tags": eff_tags,
                "reasoning": clean_reason,
                "origin": origin,
                "timeout_ms": 10000,
            },
        )
        self._cache_pool_ts = 0.0
        if red_t or red_r:
            out = f"{out} [SECRET_GUARD: {red_t or red_r}]"
        return out

    def get_recent_via_status(self, cart_id: str) -> dict[str, Any]:
        raw = self.call_tool("membox_status", {"cart_id": cart_id})
        total = 0
        m_pat = re.search(r"Patterns:\s*(\d+)", raw)
        if m_pat:
            total = int(m_pat.group(1))
        passages: list[dict[str, Any]] = []
        for line in raw.splitlines():
            m = re.match(r"^\s*\[([^\]]+)\]\s+(\S+)\s+(?:→|->)\s+addr=(\d+):\s*(.*)$", line)
            if m:
                passages.append(
                    {
                        "idx": int(m.group(3)),
                        "text": m.group(4).strip(),
                        "agent_id": m.group(2).strip(),
                        "written_at": m.group(1).strip(),
                        "origin": "membot-mcp",
                        "tags": ["via:membox_status"],
                        "reasoning": "Read via Membot MCP fallback (direct .cart.npz ACL restricted). Use Search above for full query hits.",
                    }
                )
        passages.reverse()
        return {
            "cart_id": cart_id,
            "exists": True,
            "via_mcp_fallback": True,
            "total": total,
            "passages": passages,
        }

    def search_membox(self, cart_id: str, query: str, top_k: int = 8) -> dict[str, Any]:
        self.ensure_mounted(cart_id, role="memport_view")
        raw = self.call_tool(
            "membox_search",
            {
                "cart_id": cart_id,
                "query": query,
                "top_k": top_k,
                "agent_id": "memport-dashboard",
            },
        )
        meta: dict[str, Any] = {}
        body = raw
        if raw.startswith("MEMBOT-META "):
            first, _, rest = raw.partition("\n")
            try:
                meta = json.loads(first[len("MEMBOT-META ") :].strip())
            except json.JSONDecodeError:
                pass
            body = rest.strip()

        # Enrich ranked search hits with full text, tags & Membot "Why Note" (reasoning) when readable!
        hits: list[dict[str, Any]] = []
        raw_results = meta.get("results") if isinstance(meta.get("results"), list) else []
        if raw_results:
            idx_map: dict[int, dict[str, Any]] = {}
            try:
                direct = read_cart_passages_direct(cart_id, limit=400)
                for p in direct.get("passages") or []:
                    idx_map[int(p["idx"])] = p
            except Exception:
                pass
            # Also parse snippet lines from body as fallback if .cart.npz ACL restricts direct read
            snip_map: dict[int, str] = {}
            for m_sn in re.finditer(r"#\d+\s+\[#(\d+)\]\s+\[[0-9.]+\]\s*(.*)", body):
                snip_map[int(m_sn.group(1))] = m_sn.group(2).strip()
            for r in raw_results:
                pid = int(r.get("id", -1))
                full_p = idx_map.get(pid) or {}
                hits.append({
                    "idx": pid,
                    "score": round(float(r.get("score") or 0.0), 3),
                    "agent_id": full_p.get("agent_id") or r.get("agent") or "",
                    "written_at": full_p.get("written_at") or r.get("written_at") or "",
                    "text": full_p.get("text") or snip_map.get(pid) or "",
                    "reasoning": full_p.get("reasoning") or "",
                    "tags": full_p.get("tags") or [],
                })
        return {"meta": meta, "raw": body, "hits": hits}


BRIDGE = MembotBridge(DEFAULT_MEMBOT_URL, api_key=DEFAULT_MEMBOT_API_KEY)


# ─────────────────────────────────────────────────────────────────────────────
# DIRECT READ-ONLY .CART.NPZ INSPECTOR
# ─────────────────────────────────────────────────────────────────────────────

_CART_READ_CACHE: dict[str, dict[str, Any]] = {}


def resolve_cart_file(cart_id: str) -> Path | None:
    if not cart_id or "/" in cart_id or "\\" in cart_id or ".." in cart_id:
        return None
    for cand in (CARTRIDGES_DIR / f"{cart_id}.cart.npz", CARTRIDGES_DIR / f"{cart_id}.npz"):
        if cand.exists():
            return cand
    return None


def list_disk_carts() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    if not CARTRIDGES_DIR.exists():
        return out
    for p in sorted(CARTRIDGES_DIR.glob("*.cart.npz")):
        cid = p.name[: -len(".cart.npz")]
        st = p.stat()
        count = None
        sealed = False
        sealed_at = ""
        seal_hash = ""
        manifest = CARTRIDGES_DIR / f"{cid}.cart_manifest.json"
        if manifest.exists():
            try:
                mdata = json.loads(manifest.read_text(encoding="utf-8"))
                count = mdata.get("count")
                sealed = bool(
                    mdata.get("sealed")
                    or mdata.get("is_sealed")
                    or mdata.get("seal_hash")
                    or mdata.get("sealed_at")
                    or str(mdata.get("status", "")).lower() == "sealed"
                )
                sealed_at = str(mdata.get("sealed_at") or "")
                seal_hash = str(mdata.get("seal_hash") or mdata.get("sha256") or "")[:16]
            except Exception:
                pass
        # Also detect optional sidecar .seal.json if Membot writes one
        seal_sidecar = CARTRIDGES_DIR / f"{cid}.seal.json"
        if seal_sidecar.exists():
            sealed = True
            try:
                sd = json.loads(seal_sidecar.read_text(encoding="utf-8"))
                sealed_at = sealed_at or str(sd.get("sealed_at") or "")
                seal_hash = seal_hash or str(sd.get("seal_hash") or sd.get("sha256") or "")[:16]
            except Exception:
                pass
        out[cid] = {
            "cart_id": cid,
            "file": p.name,
            "size_kb": round(st.st_size / 1024.0, 1),
            "mtime": datetime.fromtimestamp(st.st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "manifest_count": count,
            "sealed": sealed,
            "sealed_at": sealed_at,
            "seal_hash": seal_hash,
        }
    return out


def read_cart_passages_direct(cart_id: str, limit: int = 30, offset: int = 0) -> dict[str, Any]:
    cpath = resolve_cart_file(cart_id)
    if not cpath or not cpath.exists():
        return {"cart_id": cart_id, "exists": False, "total": 0, "passages": []}
    if np is None:
        return {"cart_id": cart_id, "exists": True, "error": "numpy not installed", "total": 0, "passages": []}

    raw_bytes: bytes | None = None
    last_exc: Exception | None = None
    for attempt in range(5):
        try:
            raw_bytes = cpath.read_bytes()
            break
        except (PermissionError, OSError) as exc:
            last_exc = exc
            time.sleep(0.06 * (attempt + 1))

    if raw_bytes is None:
        cached = _CART_READ_CACHE.get(cart_id)
        if cached:
            return {**cached, "stale": True}
        try:
            return BRIDGE.get_recent_via_status(cart_id)
        except Exception as mcp_exc:
            return {
                "cart_id": cart_id,
                "exists": True,
                "error": f"{last_exc} (MCP fallback: {mcp_exc})",
                "total": 0,
                "passages": [],
            }

    try:
        with np.load(io.BytesIO(raw_bytes), allow_pickle=True) as data:
            passages = data["passages"] if "passages" in data.files else []
            total = len(passages)
            meta_list: list[dict[str, Any]] = []
            if "per_pattern_meta" in data.files:
                raw_meta = data["per_pattern_meta"]
                try:
                    val = raw_meta.item() if getattr(raw_meta, "ndim", 0) == 0 else raw_meta
                    if isinstance(val, str) and val.strip():
                        parsed = json.loads(val)
                        if isinstance(parsed, list):
                            meta_list = parsed
                    elif isinstance(val, list):
                        meta_list = val
                except Exception:
                    pass

            indices = list(range(total - 1, -1, -1))
            sliced = indices[offset : offset + limit]
            rows = []
            for idx in sliced:
                m = meta_list[idx] if idx < len(meta_list) and isinstance(meta_list[idx], dict) else {}
                rows.append(
                    {
                        "idx": idx,
                        "text": str(passages[idx]),
                        "agent_id": m.get("agent_id", ""),
                        "written_at": m.get("written_at", ""),
                        "origin": m.get("origin", ""),
                        "tags": m.get("tags", []),
                        "reasoning": m.get("reasoning", ""),
                    }
                )
            disk_meta = list_disk_carts().get(cart_id) or {}
            is_sealed = bool(disk_meta.get("sealed")) or ("sealed" in data.files) or ("seal_hash" in data.files)
            res = {
                "cart_id": cart_id,
                "exists": True,
                "sealed": is_sealed,
                "sealed_at": disk_meta.get("sealed_at", ""),
                "seal_hash": disk_meta.get("seal_hash", ""),
                "total": total,
                "offset": offset,
                "limit": limit,
                "passages": rows,
            }
            if offset == 0:
                _CART_READ_CACHE[cart_id] = res
            return res
    except Exception as exc:
        cached = _CART_READ_CACHE.get(cart_id)
        if cached:
            return {**cached, "stale": True}
        return {"cart_id": cart_id, "exists": True, "error": str(exc), "total": 0, "passages": []}


# ─────────────────────────────────────────────────────────────────────────────
# LIVE LOCAL OLLAMA PILOT ENGINE (LAUNCHES REAL FLIGHTS FROM [TAKE OFF])
# ─────────────────────────────────────────────────────────────────────────────

_ACTIVE_FLIGHTS: dict[str, threading.Thread] = {}
_BAY_FUEL_CAPPED: dict[str, dict[str, Any]] = {}
_FLIGHTS_LOCK = threading.Lock()


def _model_slug(model: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "-", (model or DEFAULT_MODEL).replace(":", "-")).strip("-").lower()


def _gather_recent_passages_text(cart_id: str, limit: int = 8) -> str:
    data = read_cart_passages_direct(cart_id, limit=limit)
    rows = data.get("passages") or []
    # Use direct .cart.npz passages when full untruncated text is readable
    if rows and not data.get("via_mcp_fallback"):
        blocks = []
        for p in rows:
            why = (p.get("reasoning") or "").strip()
            why_line = f"\nWhy Note: {why}" if why else ""
            blocks.append(
                f"[{cart_id}#{p['idx']} | by {p.get('agent_id') or 'unknown'} | {str(p.get('written_at',''))[:19]}]{why_line}\n"
                f"{str(p.get('text',''))[:2400]}"
            )
        return "\n\n---\n\n".join(blocks)

    # Fallback when .cart.npz is ACL-restricted (via_mcp_fallback only returns 1-line previews)
    # or the cart hasn't been created on 8250 yet: pull full local deliverables / flight_log outputs.
    local_blocks: list[str] = []
    with _DB_LOCK, get_db() as conn:
        deliv_rows = conn.execute(
            "SELECT * FROM deliverables WHERE cart_id = ? ORDER BY id DESC LIMIT ?",
            (cart_id, limit),
        ).fetchall()
        if deliv_rows:
            for d in deliv_rows:
                ref = d["result_ref"] or f"{cart_id}/deliverable#{d['id']}"
                local_blocks.append(
                    f"[{ref} | by {d['agent_id'] or d['bay_id']} | {str(d['created_at'])[:19]}]\n"
                    f"{str(d['text'])[:2400]}"
                )
        else:
            bay_rows = conn.execute("SELECT bay_id FROM bays WHERE cart_id = ?", (cart_id,)).fetchall()
            bay_ids = [r["bay_id"] for r in bay_rows]
            if bay_ids:
                placeholders = ",".join("?" for _ in bay_ids)
                log_rows = conn.execute(
                    f"""
                    SELECT id, bay_id, detail, created_at
                      FROM flight_log
                     WHERE bay_id IN ({placeholders}) AND phase = 'MODEL_OUTPUT' AND detail != ''
                     ORDER BY id DESC LIMIT ?
                    """,
                    (*bay_ids, limit),
                ).fetchall()
                for lg in log_rows:
                    txt = str(lg["detail"] or "")
                    if "\nOUTPUT:\n" in txt:
                        txt = txt.split("\nOUTPUT:\n", 1)[1].strip()
                    if txt:
                        local_blocks.append(
                            f"[{cart_id} (flight_log#{lg['id']}) | by {lg['bay_id']} | {str(lg['created_at'])[:19]}]\n"
                            f"{txt[:2400]}"
                        )
    if local_blocks:
        return "\n\n---\n\n".join(local_blocks)

    if rows:
        blocks = []
        for p in rows:
            blocks.append(
                f"[{cart_id}#{p['idx']} | by {p.get('agent_id') or 'unknown'} | {str(p.get('written_at',''))[:19]}]\n"
                f"{str(p.get('text',''))[:2400]}"
            )
        return "\n\n---\n\n".join(blocks)
    return ""


def _latest_journalist_draft_text() -> tuple[str, str]:
    """Return (filename, markdown_text) of the newest newsroom-post-*.md for cumulative editing."""
    if not DRAFTS_DIR.exists():
        return "", ""
    posts = sorted(DRAFTS_DIR.glob("newsroom-post-*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not posts:
        return "", ""
    newest = posts[0]
    try:
        return newest.name, newest.read_text(encoding="utf-8", errors="replace")[:3500]
    except Exception:
        return "", ""


def _list_published_headlines(limit: int = 12) -> str:
    """Compact archive list of already-published drafts so fresh passes never rewrite old stories."""
    if not DRAFTS_DIR.exists():
        return ""
    posts = sorted(DRAFTS_DIR.glob("newsroom-post-*.md"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    lines: list[str] = []
    for p in posts:
        try:
            meta = _parse_draft_meta(p)
            lines.append(f"- \"{meta['title']}\" (file: {p.name}, date: {meta['date_day']})")
        except Exception:
            continue
    return "\n".join(lines)


def _find_requested_draft(cue_blob: str) -> tuple[str, str]:
    """Return (filename, markdown_text) ONLY when the cue explicitly targets a specific draft or asks to revise/show the previous article."""
    if not DRAFTS_DIR.exists():
        return "", ""
    m_file = re.search(r"(newsroom-post-[0-9_-]+\.md)", cue_blob)
    if m_file:
        target = DRAFTS_DIR / m_file.group(1)
        if target.exists():
            return target.name, target.read_text(encoding="utf-8", errors="replace")[:4500]
    if re.search(r"\b(revise|edit|extend|expand|polish|update|continue|show me|paste|again)\b.{0,40}\b(draft|article|post|piece|story)\b", cue_blob, flags=re.I) or re.search(r"\b(previous|last|current)\s+(draft|article|post)\b", cue_blob, flags=re.I):
        return _latest_journalist_draft_text()
    return "", ""


def _is_tower_bay(bay_id: str) -> bool:
    with _DB_LOCK, get_db() as conn:
        row = conn.execute("SELECT is_tower FROM bays WHERE bay_id = ?", (bay_id,)).fetchone()
        return bool(row and row["is_tower"])


_TOPIC_STOPWORDS = frozenset({
    "about", "after", "again", "against", "agent", "agents", "ahead", "almost", "already", "also",
    "always", "among", "another", "answer", "answers", "article", "artificial", "based", "because",
    "become", "before", "being", "between", "beyond", "bigger", "brand", "brief", "build", "building",
    "business", "change", "changes", "changing", "company", "companies", "content", "could", "create",
    "creation", "daily", "digital", "driven", "early", "edition", "emerging", "engine", "engines",
    "every", "feature", "first", "focus", "fresh", "from", "future", "global", "going", "great",
    "guide", "have", "headline", "headlines", "heres", "human", "impact", "industry", "inside",
    "intelligence", "into", "issue", "just", "keep", "know", "landscape", "large", "latest", "launch",
    "launches", "learn", "like", "local", "long", "look", "looking", "machine", "major", "make",
    "making", "market", "media", "might", "model", "models", "more", "most", "much", "navigating",
    "need", "needs", "news", "next", "open", "other", "over", "paper", "part", "people", "platform",
    "platforms", "post", "power", "product", "public", "publisher", "publishers", "publishing",
    "really", "recent", "report", "reports", "research", "review", "right", "rise", "said", "says",
    "search", "shift", "should", "show", "shows", "since", "small", "some", "state", "still", "story",
    "stories", "study", "system", "systems", "take", "takes", "tech", "technology", "than", "that",
    "their", "them", "then", "there", "these", "they", "thing", "things", "think", "this", "those",
    "three", "through", "time", "today", "tool", "tools", "towards", "trade", "trends", "under",
    "update", "using", "very", "want", "what", "when", "where", "which", "while", "will", "with",
    "without", "work", "world", "would", "year", "years", "your",
})


def _topic_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-zA-Z0-9][a-zA-Z0-9'-]{2,}", (text or "").lower())
    out: set[str] = set()
    for w in words:
        w = w.strip("'-")
        if len(w) >= 4 and w not in _TOPIC_STOPWORDS and not w.isdigit():
            out.add(w)
    return out


def _extract_recent_topic_fingerprints(hours: int = 48, limit: int = 12) -> list[dict[str, Any]]:
    """Extract distinctive topic/entity token sets from recently published drafts (48h window)."""
    if not DRAFTS_DIR.exists():
        return []
    cutoff = time.time() - max(1, hours) * 3600.0
    posts = sorted(DRAFTS_DIR.glob("newsroom-post-*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
    fps: list[dict[str, Any]] = []
    for p in posts:
        try:
            if p.stat().st_mtime < cutoff:
                continue
            txt = p.read_text(encoding="utf-8", errors="replace")[:3500]
            m_h1 = re.search(r"^#\s+(.+)$", txt, re.M)
            title = m_h1.group(1).strip() if m_h1 else p.stem
            urls = re.findall(r"https?://[^\s)\]>]+", txt)
            slug_blob = " ".join(re.sub(r"https?://[^/]+/", "", u).replace("-", " ").replace("/", " ") for u in urls[:6])
            toks = _topic_tokens(f"{title} {slug_blob}")
            if toks:
                fps.append({"file": p.name, "title": title, "tokens": toks})
            if len(fps) >= limit:
                break
        except Exception:
            continue
    return fps


def _filter_same_topic_headlines(
    headlines: list[dict[str, Any]],
    recent_fps: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split wire headlines into (fresh_topic, same_topic_dups) against 48h published stories."""
    if not recent_fps:
        return list(headlines), []
    fresh: list[dict[str, Any]] = []
    dups: list[dict[str, Any]] = []
    for h in headlines:
        url_slug = re.sub(r"https?://[^/]+/", "", str(h.get("url") or "")).replace("-", " ").replace("/", " ")
        htoks = _topic_tokens(f"{h.get('title', '')} {url_slug}")
        matched_title = ""
        if htoks:
            for fp in recent_fps:
                ftoks = fp["tokens"]
                inter = htoks & ftoks
                union = htoks | ftoks
                jacc = (len(inter) / len(union)) if union else 0.0
                if len(inter) >= 2 or jacc >= 0.35:
                    matched_title = fp["title"]
                    break
        if matched_title:
            dups.append({**h, "_dup_of": matched_title})
        else:
            fresh.append(h)
    return fresh, dups


def _execute_bay_flight(
    bay_id: str,
    mission: str = "",
    ticket_id: int | None = None,
    ollama_url: str = DEFAULT_OLLAMA_URL,
    num_predict_override: int | None = None,
    team_id: str = "",
    cycle_id: str = "",
    upgrade_on_retry: bool = False,
    controller: str = "",
    tasklist_item_id: int | None = None,
) -> None:
    t_start = time.monotonic()
    acked_cue_ids: list[int] = []
    ticket: dict[str, Any] | None = None
    eff_controller = (controller or "👤 Managing Editor").strip()[:60]
    try:
        with _DB_LOCK, get_db() as conn:
            bay_row = conn.execute("SELECT * FROM bays WHERE bay_id = ?", (bay_id,)).fetchone()
            if not bay_row:
                return
            bay = dict(bay_row)
            if bay.get("is_tower"):
                return
            bay_team_target = f"team:{bay.get('team_id')}" if bay.get("team_id") else "__no_team__"
            open_cues = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT * FROM comms
                     WHERE (to_agent = ? OR to_agent = ? OR to_agent = ? OR to_agent = 'all')
                       AND status = 'open'
                     ORDER BY id ASC LIMIT 10
                    """,
                    (bay_id, bay["agent_id"], bay_team_target),
                ).fetchall()
            ]
            if ticket_id is not None:
                trow = conn.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
                if trow:
                    ticket = dict(trow)
            for c in open_cues:
                if c["to_agent"] in (bay_id, bay["agent_id"]):
                    conn.execute("UPDATE comms SET status = 'ack', updated_at = ? WHERE id = ?", (utc_now(), c["id"]))
                    acked_cue_ids.append(int(c["id"]))
            conn.commit()

        model = bay.get("model") or DEFAULT_MODEL
        if model.startswith("external/"):
            update_bay_fields(bay_id, status="HOLDING", ticker="External harness bay — switch model to a local pilot to fly")
            append_flight_log(bay_id, "PREFLIGHT", "Bay uses external harness model; local Ollama pilot skipped.", level="WARN")
            return

        role = (bay.get("role") or "generalist").lower()
        cart_id = bay.get("cart_id") or bay_id
        agent_id = f"{_model_slug(model)}/{bay_id}"
        eff_tid = team_id or (bay.get("team_id") or "")
        bay_tools = get_bay_tools(bay)
        visible_resources = get_visible_resources_for_bay(bay_id, eff_tid) if "resources_read" in bay_tools else []
        fuel_preset, num_predict = resolve_fuel_tokens(
            None if num_predict_override else bay.get("fuel_preset"),
            num_predict_override if num_predict_override else bay.get("num_predict"),
        )

        update_bay_fields(
            bay_id,
            status="IN_FLIGHT",
            agent_id=agent_id,
            active_controller=eff_controller,
            ticker=f"Preflight: gathering carts & cues ({model} · {fuel_preset} {num_predict} tok)...",
        )
        append_flight_log(
            bay_id,
            "TAKEOFF",
            f"Flight launched with {model} (role={role}, cart={cart_id}, fuel={fuel_preset}/{num_predict}tok, controller={eff_controller}"
            + (f", team={team_id}" if team_id else "")
            + (f", step_id={tasklist_item_id}" if tasklist_item_id else "")
            + ")",
        )

        cue_lines = []
        if mission:
            cue_lines.append(f"[DIRECT LAUNCH BRIEF] {mission}")
        if ticket:
            cue_lines.append(f"[JOB TICKET #{ticket['id']} · {ticket['condition'].upper()}] {ticket['title']}\n{ticket['body']}")
        for c in open_cues:
            cue_lines.append(
                f"[COMMS #{c['id']} · {c['kind'].upper()} · {c['condition'].upper()} from {c['from_agent']}] {c['text']}"
                + (f" (ref: {c['ref']})" if c.get("ref") else "")
            )
        if not cue_lines:
            if role == "researcher":
                cue_lines.append("Scan today's live AI headlines and summarize the 4 most substantive stories with exact URLs and concrete takeaways.")
            elif role == "analyst":
                cue_lines.append("Review the latest stories in newsroom-research, rank the Top 3, connect them to industry trends, and hand off a sharp editorial angle to ai-journalist.")
            elif role == "journalist":
                cue_lines.append("Draft a thorough, engaging AI Newsroom article in Markdown grounded in newsroom-research and newsroom-analysis, citing exact URLs and Membox references.")
            else:
                cue_lines.append("Review your assigned cart and produce a crisp, actionable synthesis with next steps.")

        context_blocks: list[str] = []
        hot_topics: list[str] = [role, model, f"fuel:{fuel_preset}"]

        # Detect Discord-style Chat Room @mention replies & Ambient Room listening / Circle-Breaker turns
        m_chat_origin = re.match(r"^\[CHAT #([^\s\]]+)", mission.strip())
        is_chat_reply = bool(m_chat_origin)
        is_ambient_turn = is_chat_reply and ("AMBIENT ROOM LISTEN]" in mission or "AMBIENT CIRCLE-BREAKER]" in mission)
        chat_origin_chan = m_chat_origin.group(1).strip() if m_chat_origin else ""
        chat_wants_archive = bool(
            re.search(r"\b(recall|remember|previous|earlier|yesterday|cart|blackboard|archive|draft|article|opinion|pitch|revise|paste|show)\b", mission or "", flags=re.I)
        )

        # Load Team metadata (Shared Team Blackboard Cart + Masthead) if bay belongs to a team
        team_shared_cart = ""
        team_masthead = ""
        if eff_tid:
            with _DB_LOCK, get_db() as conn:
                tmeta = conn.execute("SELECT masthead, shared_cart_id FROM teams WHERE team_id = ?", (eff_tid,)).fetchone()
                if tmeta:
                    team_masthead = (tmeta["masthead"] or "").strip()
                    team_shared_cart = (tmeta["shared_cart_id"] or "").strip()

        # Inject recent Chat Room messages when replying inside a channel so pilots actually hear teammates!
        # Respect the latest '══ NEW TOPIC' cutoff divider & archived=0 so stale yesterday threads never bleed into fresh meetings!
        if is_chat_reply and chat_origin_chan:
            with _DB_LOCK, get_db() as conn:
                r_cut = conn.execute(
                    "SELECT COALESCE(MAX(id), 0) FROM chat_messages WHERE channel = ? AND archived = 0 AND text LIKE '══ NEW TOPIC%'",
                    (chat_origin_chan,),
                ).fetchone()
                cutoff_id = int(r_cut[0]) if r_cut else 0
                recent_chat = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT sender, sender_kind, model, text, created_at FROM chat_messages WHERE channel = ? AND archived = 0 AND id > ? ORDER BY id DESC LIMIT 10",
                        (chat_origin_chan, cutoff_id),
                    ).fetchall()
                ]
            recent_chat.reverse()
            if recent_chat:
                chat_hist = "\n".join(
                    f"[{m['created_at'][11:19]}Z] {m['sender']}" + (f" ({m['model']})" if m.get("model") else "") + f": {m['text'][:550]}"
                    for m in recent_chat
                )
                context_blocks.append(f"=== RECENT CHAT ROOM CONVERSATION (#{chat_origin_chan}) ===\n{chat_hist[:3800]}")
                hot_topics.append(f"chat:#{chat_origin_chan}")

        # Optional Shared Team Blackboard Cart read at preflight
        # In Meeting Room chat mode, only pull old Blackboard entries when explicitly asked (prevents stale topics from hijacking a fresh New Topic!)
        if team_shared_cart and "membox_read" in bay_tools and ((not is_chat_reply) or (chat_wants_archive and not is_ambient_turn)):
            sb_text = _gather_recent_passages_text(team_shared_cart, limit=2)[:2000]
            if sb_text:
                context_blocks.append(f"=== SHARED TEAM BLACKBOARD ({team_shared_cart}) ===\n{sb_text}")
                record_hot_touch(bay_id, team_shared_cart, 0, "Read shared team blackboard")
                hot_topics.append(team_shared_cart)

        # Targeted Semantic Episodic Recall via Membot membox_search (respects per-bay Memory Aperture: Laser / Balanced / Deep Dive!)
        # Skipped on casual/ambient Meeting Room banter so yesterday's threads don't drag a fresh topic backwards.
        ap_key = str(bay.get("aperture") or "balanced").strip().lower()
        ap_cfg = MEMORY_APERTURES.get(ap_key, MEMORY_APERTURES["balanced"])
        ap_top_k = int(ap_cfg["top_k"])
        if "membox_read" in bay_tools and cue_lines and ((not is_chat_reply) or (chat_wants_archive and not is_ambient_turn)):
            q_seed = re.sub(r"\[[^\]]+\]", "", " ".join(cue_lines[:2])).strip()[:160]
            if len(q_seed) >= 12 and resolve_cart_file(cart_id):
                try:
                    sr = BRIDGE.search_membox(cart_id, q_seed, top_k=ap_top_k)
                    shits = [h for h in (sr.get("hits") or []) if float(h.get("score") or 0) >= 0.42]
                    if shits:
                        recall_lines = []
                        for h in shits[:ap_top_k]:
                            why_s = f" | Why: {h['reasoning'][:140]}" if h.get("reasoning") else ""
                            recall_lines.append(
                                f"- [{cart_id}#{h['idx']} · score={h['score']} · by {h.get('agent_id') or 'agent'}{why_s}]\n  {str(h.get('text') or '')[:420]}"
                            )
                            record_hot_touch(bay_id, cart_id, int(h["idx"]), str(h.get("text") or "")[:120])
                        context_blocks.append(
                            f"=== SEMANTIC EPISODIC RECALL ({cart_id} · aperture={ap_key} · top-{len(shits)} via membox_search) ===\n"
                            + "\n".join(recall_lines)
                        )
                        append_flight_log(bay_id, "EPISODIC_RECALL", f"Semantic recall on '{cart_id}' (aperture={ap_key}, k={ap_top_k}) matched {len(shits)} passage(s) (top={shits[0]['score']})")
                        hot_topics.append(f"aperture:{ap_key}")
                except Exception:
                    pass

        # Role-specific upstream + OWN-CART continuity + PRIMARY-SOURCE READER (gated by bay_tools & team scope!)
        cue_blob = "\n".join(cue_lines)
        headlines: list[dict[str, str]] = []
        is_newsroom = eff_tid in ("", "ai-newsroom") or bay_id in ("ai-researcher", "ai-analyst", "ai-journalist")
        is_polymath = eff_tid == "polymath-lab" or bay_id.startswith("poly-")
        pub_archive = _list_published_headlines(limit=12) if is_newsroom else ""

        # In Meeting Room chat mode, keep the prompt clean and conversational (skip bulk RSS/cart dumps unless asked for a draft/article!)
        if is_chat_reply:
            wants_draft_ref = bool(re.search(r"\b(article|draft|post|revise|paste|show|headline|wire|source)\b", mission, flags=re.I))
            if wants_draft_ref:
                rev_name, rev_text = _find_requested_draft(cue_blob)
                if rev_name and rev_text:
                    context_blocks.append(f"=== REFERENCED DRAFT (drafts/{rev_name}) ===\n{rev_text[:3200]}")
            own_brief = _gather_recent_passages_text(cart_id, limit=1)[:700]
            if own_brief and wants_draft_ref:
                context_blocks.append(f"=== LIGHT MEMORY NOTE ({cart_id}) ===\n{own_brief}")
            append_flight_log(bay_id, "CHAT_MEETING", f"Entered #{chat_origin_chan} meeting room (conversational mode; bulk production wire skipped)")
        elif is_polymath:
            # Polymath Colloquium: keep the 5 domain specialists INDEPENDENT in Round 1 (anti-groupthink!),
            # and have the Project Manager / PI Synthesizer gather ALL 5 specialists' latest deliverables!
            if bay_id == "poly-pi":
                update_bay_fields(bay_id, ticker="Gathering all 5 Polymath specialists' memos & citations...")
                spec_ids = ("poly-linguist", "poly-aiml", "poly-physicist", "poly-math", "poly-music")
                memo_blocks: list[str] = []
                for sid in spec_ids:
                    txt = _gather_recent_passages_text(sid, limit=1)[:2200]
                    if txt:
                        memo_blocks.append(f"--- SPECIALIST MEMO: {sid} ---\n{txt}")
                        record_hot_touch(bay_id, sid, 0, f"PI read {sid} position memo")
                if memo_blocks:
                    context_blocks.append(
                        f"=== ALL {len(memo_blocks)} DOMAIN SPECIALIST POSITION MEMOS (SYNTHESIZE CONVERGENCE, CLASHES & FALSIFIABILITY) ===\n\n"
                        + "\n\n".join(memo_blocks)
                    )
                append_flight_log(bay_id, "MEMBOX_READ", f"PI gathered {len(memo_blocks)}/5 specialist position memos")
                hot_topics.append(f"pi-synthesis:{len(memo_blocks)}/5")
            else:
                own_p = _gather_recent_passages_text(cart_id, limit=1)[:1500]
                if own_p:
                    context_blocks.append(f"=== OWN PRIOR POSITION NOTES ({cart_id}) ===\n{own_p}")
                append_flight_log(bay_id, "MEMBOX_READ", f"Independent specialist preflight ({bay_id}, own prior={len(own_p)}c)")
        elif role == "researcher" and "rss_wire" in bay_tools and not is_chat_reply:
            eff_wire_tid = eff_tid or "ai-newsroom"
            update_bay_fields(bay_id, ticker="Fetching team RSS Wire + deduplicating seen stories...")
            q_hint = "AI LLM agent"
            headlines = fetch_live_ai_headlines(q_hint, limit=24, team_id=eff_wire_tid)
            # Autopilot / multi-pass RSS dedup:
            # 1) Prioritize unseen URLs AND 2) filter/demote different outlets covering the exact same story published in last 48h!
            is_autopilot_pass = "[AUTOPILOT PASS" in (mission or "")
            recent_topic_fps = _extract_recent_topic_fingerprints(hours=48, limit=12)
            topic_deduped_n = 0
            try:
                with _DB_LOCK, get_db() as conn:
                    seen_set = {
                        r[0]
                        for r in conn.execute("SELECT url FROM seen_urls WHERE team_id = ?", (eff_wire_tid,)).fetchall()
                    }
                unseen_hl = [h for h in headlines if h.get("url") and h["url"] not in seen_set]
                seen_hl = [h for h in headlines if h not in unseen_hl]
                fresh_unseen, dup_unseen = _filter_same_topic_headlines(unseen_hl, recent_topic_fps)
                topic_deduped_n = len(dup_unseen)
                if is_autopilot_pass and len(fresh_unseen) >= 4:
                    headlines = fresh_unseen[:16]
                elif fresh_unseen:
                    headlines = (fresh_unseen + dup_unseen + seen_hl)[:18]
                elif is_autopilot_pass and len(unseen_hl) >= 4:
                    headlines = unseen_hl[:16]
                elif unseen_hl:
                    headlines = (unseen_hl + seen_hl)[:18]
                else:
                    headlines = headlines[:18]
                # Record the top 4 prioritized stories so the next Autopilot pass skips them cleanly!
                now_seen = utc_now()
                with _DB_LOCK, get_db() as conn:
                    for h in headlines[:4]:
                        if h.get("url"):
                            conn.execute(
                                "INSERT OR IGNORE INTO seen_urls (team_id, url, first_seen_at) VALUES (?, ?, ?)",
                                (eff_wire_tid, h["url"], now_seen),
                            )
                    conn.commit()
            except Exception:
                headlines = headlines[:18]
            src_names = sorted({h.get("source", "Wire") for h in headlines})
            hl_text = "\n".join(
                f"- [{h.get('source', 'Wire')}] {h['title']} | {h['url']} ({h['created_at']}"
                + (f", {h['points']} pts, {h['comments']} comments" if h.get("points") else "")
                + (f" [SKIP: similar to '{h['_dup_of'][:50]}']" if h.get("_dup_of") else "")
                + ")"
                for h in headlines
            )
            context_blocks.append(
                f"=== LIVE RSS NEWS WIRE ({' · '.join(src_names)}) ===\n{hl_text}"
            )
            if recent_topic_fps:
                block_lines = "\n".join(
                    f"- {fp['title']} (entities: {', '.join(sorted(fp['tokens'])[:8])})"
                    for fp in recent_topic_fps[:6]
                )
                context_blocks.append(
                    f"=== 48H RECENTLY COVERED TOPICS (SAME-TOPIC ENTITY BLOCKLIST — PICK DIFFERENT STORIES!) ===\n{block_lines}"
                )
            if pub_archive:
                context_blocks.append(
                    f"=== ALREADY PUBLISHED ARTICLES (PICK FRESH, UNCOVERED STORIES — DO NOT REPEAT THESE TOPICS!) ===\n{pub_archive}"
                )
            own_prev = _gather_recent_passages_text(cart_id, limit=2)[:1500]
            if own_prev:
                context_blocks.append(
                    f"=== OWN PRIOR RESEARCH ({cart_id}, latest 2 — pick DIFFERENT stories/angles from what you already filed!) ===\n{own_prev}"
                )
            append_flight_log(bay_id, "WEB_FETCH", f"Fetched {len(headlines)} live stories across {len(src_names)} sources (topic_deduped={topic_deduped_n}, own prior={len(own_prev)}c)", detail=hl_text)
            hot_topics.extend(["rss-wire", q_hint])
        elif role == "analyst" and is_newsroom:
            update_bay_fields(bay_id, ticker="Reading latest newsroom-research + checking archive...")
            up = _gather_recent_passages_text("newsroom-research", limit=1 if cycle_id else 3)
            own_a = _gather_recent_passages_text(cart_id, limit=1)[:1400]
            if up:
                context_blocks.append(f"=== UPSTREAM CART: newsroom-research (LATEST PASS — FOCUS ON THESE NEW STORIES!) ===\n{up}")
                record_hot_touch(bay_id, "newsroom-research", 0, "Analyst read upstream leads")
                hot_topics.append("newsroom-research")
            else:
                context_blocks.append("=== UPSTREAM CART: newsroom-research ===\n(No passages yet — analyze from the direct brief/cues.)")
            if pub_archive:
                context_blocks.append(
                    f"=== ALREADY PUBLISHED ARTICLES (CHOOSE A FRESH THESIS — DO NOT REHASH THESE!) ===\n{pub_archive}"
                )
            if own_a:
                context_blocks.append(f"=== OWN PRIOR ANALYSIS ({cart_id}, latest 1 — avoid repeating prior essay angle) ===\n{own_a}")
                hot_topics.append(cart_id)
            append_flight_log(bay_id, "MEMBOX_READ", f"Loaded upstream research ({len(up)}c) + own prior analysis ({len(own_a)}c)")
        elif role == "journalist" and is_newsroom:
            update_bay_fields(bay_id, ticker="Loading fresh leads & checking revision target...")
            up_r = _gather_recent_passages_text("newsroom-research", limit=1 if cycle_id else 2)[:3500]
            up_a = _gather_recent_passages_text("newsroom-analysis", limit=1 if cycle_id else 2)[:3500]
            rev_name, rev_text = _find_requested_draft(cue_blob)
            if up_r:
                context_blocks.append(f"=== UPSTREAM CART: newsroom-research (exact source URLs for THIS article) ===\n{up_r}")
                record_hot_touch(bay_id, "newsroom-research", 0, "Journalist cited source leads")
                hot_topics.append("newsroom-research")
            if up_a:
                context_blocks.append(f"=== UPSTREAM CART: newsroom-analysis (THIS pass's thesis) ===\n{up_a}")
                record_hot_touch(bay_id, "newsroom-analysis", 0, "Journalist pulled analyst synthesis")
                hot_topics.append("newsroom-analysis")
            if rev_name and rev_text:
                context_blocks.append(
                    f"=== TARGET DRAFT TO REVISE / SHOW (drafts/{rev_name}) ===\n{rev_text}"
                )
                hot_topics.append(f"revise:{rev_name[:22]}")
            else:
                # Clean canvas for brand-new article — prevent sticky-buffer bleed-over from earlier published posts!
                if pub_archive:
                    context_blocks.append(
                        f"=== ALREADY PUBLISHED ARTICLES (CLEAN CANVAS — WRITE A BRAND-NEW BLOG POST ON TODAY'S FRESH UPSTREAM LEADS; DO NOT REWRITE THESE!) ===\n{pub_archive}"
                    )
                hot_topics.append("fresh-article")
            append_flight_log(
                bay_id,
                "MEMBOX_READ",
                f"Loaded upstream carts (research={len(up_r)}c, analysis={len(up_a)}c, mode={'revise:'+rev_name if rev_name else 'clean-canvas'})",
            )
        else:
            own = _gather_recent_passages_text(cart_id, limit=4)
            if own:
                context_blocks.append(f"=== OWN CART: {cart_id} ===\n{own}")

        # Live Weather lookup (when permitted by tool allowlist and cue asks for weather)
        if "weather" in bay_tools:
            w_loc = _extract_weather_location(cue_blob)
            if w_loc:
                try:
                    update_bay_fields(bay_id, ticker=f"Fetching live weather forecast for {w_loc}...")
                    wres = fetch_weather_forecast(w_loc, days=7)
                    context_blocks.append(f"=== LIVE WEATHER FORECAST (Open-Meteo · {wres['url']}) ===\n{wres['text']}")
                    append_flight_log(bay_id, "WEATHER_FETCH", f"Fetched 7-day forecast for {wres['location']}", detail=wres["text"])
                    hot_topics.append(f"weather:{w_loc[:20]}")
                except Exception as exc:
                    append_flight_log(bay_id, "WEATHER_WARN", f"Weather fetch failed for '{w_loc}': {exc}", level="WARN")

        # Read-Only Codebase & Git Audit Snapshot (gated by 'repo_scan' allowlist!)
        if "repo_scan" in bay_tools and not is_chat_reply:
            try:
                update_bay_fields(bay_id, ticker="Running read-only codebase & git audit (repo_scan)...")
                rscan = run_readonly_repo_scan(visible_resources, max_chars=4400)
                if rscan.get("text"):
                    context_blocks.append(
                        "=== READ-ONLY CODEBASE & GIT AUDIT SNAPSHOT (repo_scan — CITE EXACT file:line REFS!) ===\n"
                        + rscan["text"]
                    )
                    append_flight_log(
                        bay_id,
                        "REPO_SCAN",
                        f"Scanned {rscan['dir']}/ ({rscan['files']} files, {rscan['findings']} static audit signal(s))",
                        detail=rscan["text"],
                    )
                    hot_topics.append(f"repo:{rscan['dir'][:18]}")
            except Exception as exc:
                append_flight_log(bay_id, "REPO_SCAN_WARN", f"Repo scan skipped: {exc}", level="WARN")

        # Live Academic Paper Search (arXiv Atom API + OpenAlex Works API, gated by 'paper_search' allowlist!)
        if "paper_search" in bay_tools and not is_chat_reply:
            pq = _build_paper_search_query(bay_id, bay["label"], mission, cue_blob)
            if pq:
                try:
                    update_bay_fields(bay_id, ticker=f"Searching arXiv & OpenAlex: {pq[:46]}...")
                    pres = fetch_academic_papers(pq, limit=6)
                    if pres.get("text"):
                        context_blocks.append(
                            "=== VERIFIED ACADEMIC LITERATURE (arXiv + OpenAlex — CITE ONLY VERIFIED TITLES & URLs/DOIs BELOW!) ===\n"
                            + pres["text"]
                        )
                        append_flight_log(bay_id, "PAPER_SEARCH", f"Retrieved {len(pres['papers'])} verified papers from arXiv/OpenAlex", detail=pres["text"])
                        hot_topics.append("arxiv+openalex")
                except Exception as exc:
                    append_flight_log(bay_id, "PAPER_SEARCH_WARN", f"Paper search skipped: {exc}", level="WARN")

        # Live General Web Search (Wikipedia + Web/HN, gated by 'web_search' allowlist!)
        if "web_search" in bay_tools:
            ws_q = _extract_web_search_query(mission, cue_blob, role, is_chat_reply)
            if ws_q:
                try:
                    update_bay_fields(bay_id, ticker=f"Web searching: {ws_q[:48]}...")
                    ws_res = fetch_web_search(ws_q, limit=5)
                    if ws_res.get("text"):
                        context_blocks.append(f"=== LIVE WEB SEARCH RESULTS (Wikipedia + Web/HN) ===\n{ws_res['text']}")
                        append_flight_log(bay_id, "WEB_SEARCH", f"Searched '{ws_q[:48]}' ({len(ws_res['results'])} results)", detail=ws_res["text"])
                        hot_topics.append(f"search:{ws_q[:20]}")
                except Exception as exc:
                    append_flight_log(bay_id, "WEB_SEARCH_WARN", f"Web search skipped for '{ws_q[:40]}': {exc}", level="WARN")

        # Primary-Source Deep-Read (HN Item Comments + Membraine 8300 Web Reader) when permitted by tool allowlist!
        primary_excerpts: list[str] = []
        if "hn_comments" in bay_tools:
            hn_ids = list(dict.fromkeys(re.findall(r"(?:item\?id=|HN item\s+#?)(\d{6,10})", cue_blob, flags=re.I)))
            for hid in hn_ids[:2]:
                try:
                    update_bay_fields(bay_id, ticker=f"Reading HN comment thread #{hid}...")
                    hres = fetch_hn_item_comments(hid, max_comments=10)
                    primary_excerpts.append(hres["text"])
                    append_flight_log(bay_id, "PRIMARY_READ", f"Read HN item #{hid} ({hres['comments_read']} comments)", detail=hres["text"])
                    hot_topics.append(f"hn:{hid}")
                except Exception as exc:
                    append_flight_log(bay_id, "PRIMARY_WARN", f"HN item #{hid} fetch failed: {exc}", level="WARN")

        if "membraine_read" in bay_tools:
            target_urls: list[str] = []
            # Priority 1: explicit URLs mentioned in incoming orders/cues (excluding HN items already read above)
            for u in re.findall(r"https?://[^\s<>\"')]+", cue_blob):
                u_clean = u.rstrip(".,;:!?")
                if "news.ycombinator.com/item" not in u_clean and u_clean not in target_urls:
                    target_urls.append(u_clean)
            # Priority 2: visible URL resources assigned to this bay/team
            for r in visible_resources:
                if r["kind"] == "url" and r["uri"].startswith("http") and r["uri"] not in target_urls:
                    target_urls.append(r["uri"])
            # Priority 3: top 2 freshest non-HN stories from the RSS wire (for researcher)
            if role == "researcher" and len(target_urls) < 2:
                for h in headlines:
                    u = (h.get("url") or "").strip()
                    if u.startswith("http") and "news.ycombinator.com/item" not in u and u not in target_urls:
                        target_urls.append(u)
                    if len(target_urls) >= 2:
                        break

            if target_urls and MEMBRAINE.check_health():
                for u in target_urls[:2]:
                    try:
                        update_bay_fields(bay_id, ticker=f"Membraine deep-reading {u[:52]}...")
                        mres = MEMBRAINE.fetch_article(u, max_chars=2200)
                        if mres["text"]:
                            hdr = f"[PRIMARY SOURCE via Membraine | {mres['title'] or u} | {u} | threats={mres['threats_count']}]"
                            primary_excerpts.append(f"{hdr}\n{mres['text']}")
                            append_flight_log(
                                bay_id,
                                "PRIMARY_READ",
                                f"Membraine read {mres['title'] or u[:48]} ({len(mres['text'])}c, threats={mres['threats_count']})",
                                detail=f"{hdr}\n{mres['text']}",
                            )
                            hot_topics.append("membraine-read")
                    except Exception as exc:
                        append_flight_log(bay_id, "MEMBRAINE_WARN", f"Membraine fetch skipped for {u[:60]}: {exc}", level="WARN")
            elif target_urls:
                append_flight_log(bay_id, "MEMBRAINE_WARN", "Membraine 8300 offline — using RSS/wire summaries only.", level="WARN")

        if primary_excerpts:
            context_blocks.append("=== PRIMARY-SOURCE FULL EXCERPTS (Verified via Membraine 8300 / HN API) ===\n" + "\n\n---\n\n".join(primary_excerpts))

        res_ctx = _format_resources_context(visible_resources)
        if res_ctx:
            context_blocks.append(f"=== AUTHORIZED RESOURCES (Scoped to this bay/team) ===\n{res_ctx}")

        # Build honest peer tool manifest so agents never ask a teammate to use a tool they don't have
        peer_lines = []
        with _DB_LOCK, get_db() as conn:
            for prow in conn.execute("SELECT bay_id, role, tools_json FROM bays WHERE is_tower = 0 ORDER BY slot ASC").fetchall():
                pt = get_bay_tools(dict(prow))
                peer_lines.append(f"{prow['bay_id']}({prow['role']}): {', '.join(pt)}")

        # Deterministic 6-Signal Auto-Dispatch Router (Privacy Gate, Neuron Guard, GPU-Busy Parallel Offload, Upgrade-on-Retry)
        cart_disk_meta = list_disk_carts().get(cart_id) or {}
        installed_models_now = list_ollama_models()
        eff_model, dispatch_reason, was_rerouted = resolve_dispatch_model(
            bay,
            bay_tools=bay_tools,
            fuel_preset=fuel_preset,
            mission=mission,
            is_chat_reply=is_chat_reply,
            installed_models=installed_models_now,
            upgrade_on_retry=upgrade_on_retry,
            cart_sealed=bool(cart_disk_meta.get("sealed")),
        )
        if eff_model != model:
            model = eff_model
            agent_id = f"{_model_slug(model)}/{bay_id}"
            update_bay_fields(bay_id, agent_id=agent_id)
        append_flight_log(bay_id, "DISPATCH", dispatch_reason, level=("INFO" if not was_rerouted else "WARN"))

        is_cf = model.startswith("cf/")
        if not is_cf and _OLLAMA_LOCK.locked():
            update_bay_fields(bay_id, status="HOLDING", ticker=f"Holding pattern — waiting for GPU ({model})...")
            set_flight_progress(bay_id, phase="holding", pct=0, label=f"Holding pattern — waiting for GPU ({model})…", preview="")
            append_flight_log(bay_id, "HOLDING_GPU", "Waiting for single-GPU inference lock")

        poly_prompt = ""
        if is_polymath and not is_chat_reply:
            if bay_id == "poly-pi":
                poly_prompt = (
                    "POLYMATH COLLOQUIUM PI MANDATE: You are the Project Manager & Principal Investigator synthesizing 5 independent domain memos (Linguistics, AI/ML, Physics, Mathematics, Music Theory).\n"
                    "Be rigorously objective — do NOT inflate poetic metaphors into false claims of isomorphism. Clearly distinguish where real mathematical/empirical alignment exists vs. where the analogy breaks down.\n"
                    "Format your deliverable cleanly as a Markdown Working Paper Pre-Abstract with these exact sections:\n"
                    "1. # Proposed Working Paper Title\n"
                    "2. ## Structured Abstract (250–350 words: Motivation, Core Embedding Hypothesis, Key Fault Lines, Proposed Formalism, Expected Contribution)\n"
                    "3. ## Cross-Disciplinary Convergence vs. Irreconcilable Clashes (concise Markdown table across all 5 disciplines)\n"
                    "4. ## 3 Concrete Falsifiable Research Questions & Experimental Tests\n"
                    "5. ## Verified Bibliography (ONLY cite papers whose exact title and arXiv/DOI URL appeared in the memos or VERIFIED ACADEMIC LITERATURE block; mark any unretrieved reference [NEEDS CITATION]).\n"
                )
            else:
                poly_prompt = (
                    f"POLYMATH COLLOQUIUM SPECIALIST MANDATE ({bay['label']}): You are a rigorous peer-reviewing scientist evaluating the hypothesis that Math, Physics, Language, and Music are projection surfaces of a shared hyperdimensional embedding manifold.\n"
                    "ANTI-SYCOPHANCY RULE: Do NOT act as a cheerleader! Stress-test the idea honestly from your discipline's deepest formalisms.\n"
                    "Structure your Position Memo with these 4 required sections:\n"
                    "1. ## Real Formal Bridges in My Discipline (exact mathematical/computational structures & prior art)\n"
                    "2. ## Where the Embedding Analogy BREAKS DOWN (hard counterexamples, metric cliffs, disanalogies)\n"
                    "3. ## Concrete Morphism or Falsifiable Test (what formal or empirical test separates true structure from metaphor?)\n"
                    "4. ## Verified Citations (ONLY cite papers whose exact title & URL/DOI appear in VERIFIED ACADEMIC LITERATURE; NEVER invent DOIs or authors — tag anything from memory as [NEEDS VERIFICATION]).\n"
                )

        system_prompt = (
            f"You are {bay['label']} (bay_id={bay_id}, role={role}, model={model}) operating inside "
            f"Memport Air Traffic Control over Membot persistent memory.\n"
            + (f"TEAM PUBLICATION MASTHEAD: {team_masthead}\n" if team_masthead else "")
            + poly_prompt
            + f"YOUR AUTHORIZED TOOLS: {', '.join(bay_tools)}.\n"
            f"PEER CAPABILITIES: {' | '.join(peer_lines)}. Only ask a peer to fetch URLs or HN comments if they actually hold membraine_read/hn_comments!\n"
            f"Honor any [ENCOURAGE] cues (go deeper on current vector) and [ELABORATE] cues (broaden sideways).\n"
            f"Be concise, factual, grounded in the provided sources/carts, and never fabricate URLs or unseen comment threads.\n"
            f"HYPERLINK RULE: Whenever you name a project, company, repo, or news story whose exact URL appears in your provided sources/carts, "
            f"format its first mention as a clickable Markdown hyperlink like [Project Name](exact_url) — and include a short 'Sources' link list at the bottom for articles/drafts. Only link exact URLs present in context.\n"
            f"Note your output budget is {num_predict} tokens (preset={fuel_preset}) — pace your response to finish cleanly with a full conclusion.\n"
            + (
                f"MEETING ROOM MODE (#{chat_origin_chan}): You are in the team's editorial watercooler / meeting room chatting with the Managing Editor and teammates — NOT filing a formal production report, RSS summary, or draft.\n"
                f"Read what your teammates said above, stay strictly on the conversation topic, speak with your own distinct voice ({role}, model={model}), push back on clichés or weak ideas constructively, remix/build on good points, and NEVER copy-paste a teammate's exact suggestions or dump unrelated headlines/URLs!\n"
                f"Do not add HANDOFF_TO unless explicitly asked.\n"
                if is_chat_reply
                else (
                    f"If you want to hand off or ask a follow-up question to another worker bay, end with one optional line:\n"
                    f"HANDOFF_TO: <bay_id> | <one-sentence question or handoff note>\n"
                    f"If you need to directly alert or ask the human Managing Editor (pop-up DM in their My Desk inbox), include one optional line:\n"
                    f"DM_USER: <concise direct message or question>"
                )
            )
        )
        user_prompt = (
            f"Current UTC time: {utc_now()}\n\n"
            f"=== ORDERS, TICKETS & STEERING CUES ===\n" + "\n\n".join(cue_lines) + "\n\n"
            + ("\n\n".join(context_blocks) + "\n\n" if context_blocks else "")
            + ("Reply cleanly in the chat room now:" if is_chat_reply else "Produce your high-signal deliverable now:")
        )

        chat_num_ctx = 4096 if is_chat_reply else (12288 if bay_id == "poly-pi" else 8192)
        wants_full_article = is_chat_reply and bool(re.search(r"\b(article|draft|post|full|again|paste|show)\b", mission, flags=re.I))
        eff_predict = min(num_predict, 2048 if wants_full_article else 1200) if is_chat_reply else num_predict
        flight_timeout = max(420, int(eff_predict * 0.25))

        # Provider Fallback Cascade (v0.8.4) + Secret Guard Cloud Airlock (v0.9.5)!
        prompt_has_secret = _has_secret_credential(user_prompt) or _has_secret_credential(system_prompt)
        privacy_locked_now = (
            bool(bay.get("local_only"))
            or ("repo_scan" in bay_tools)
            or bool(cart_disk_meta.get("sealed"))
            or prompt_has_secret
            or bool(re.search(r"\b(user[\s_-]?only|pii|hipaa|confidential|private[\s_-]?key|secret)\b", mission or "", re.I))
        )
        if prompt_has_secret and model.startswith("cf/"):
            loc_fb = build_fallback_cascade(model, installed_models=installed_models_now, cf_exhausted=True, privacy_locked=True)
            if loc_fb:
                old_m = model
                model = loc_fb[0]
                agent_id = f"{_model_slug(model)}/{bay_id}"
                update_bay_fields(bay_id, agent_id=agent_id)
                system_prompt = system_prompt.replace(f"model={old_m}", f"model={model}")
                append_flight_log(
                    bay_id,
                    "SECRET_REDACTED",
                    f"🛡️ Secret Guard detected live credential in prompt — hard-locked off Cloudflare ({old_m} → local {model})!",
                    level="WARN",
                )
        orig_model = model
        failover_note = ""
        tried_models: list[str] = []
        response_text, thinking_text, meta = "", "", {}
        last_exc: Exception | None = None
        cf_exhausted_now = False

        for attempt_idx in range(3):
            tried_models.append(model)
            is_cf = model.startswith("cf/")
            try:
                if is_cf:
                    update_bay_fields(bay_id, status="IN_FLIGHT", ticker=f"Parallel cloud flight ({model} · {fuel_preset} {eff_predict} tok)...")
                    set_flight_progress(bay_id, phase="loading", pct=0, label=f"Cloudflare flight ({model})…", preview="")
                    response_text, thinking_text, meta = call_cloudflare_pilot(
                        user_prompt,
                        model=model,
                        system=system_prompt,
                        num_predict=eff_predict,
                        timeout=120,
                    )
                else:
                    if _OLLAMA_LOCK.locked():
                        update_bay_fields(bay_id, status="HOLDING", ticker=f"Holding pattern — waiting for GPU ({model})...")
                        set_flight_progress(bay_id, phase="holding", pct=0, label=f"Holding pattern — waiting for GPU ({model})…", preview="")
                    update_bay_fields(bay_id, status="IN_FLIGHT", ticker=f"Thinking & generating ({model} · {fuel_preset} {eff_predict} tok)...")
                    response_text, thinking_text, meta = call_ollama_pilot(
                        user_prompt,
                        model=model,
                        system=system_prompt,
                        ollama_url=ollama_url,
                        num_ctx=chat_num_ctx,
                        num_predict=eff_predict,
                        timeout=flight_timeout,
                        progress_cb=lambda info: set_flight_progress(bay_id, **info),
                    )
                if not response_text:
                    raise RuntimeError(
                        f"{model} returned empty response (done_reason={meta.get('done_reason')}, thinking={meta.get('thinking_chars', 0)}c)"
                    )
                last_exc = None
                break
            except Exception as run_exc:
                last_exc = run_exc
                if isinstance(run_exc, CloudflareQuotaError):
                    cf_exhausted_now = True
                cascade = [
                    m
                    for m in build_fallback_cascade(
                        model,
                        installed_models=installed_models_now,
                        cf_exhausted=cf_exhausted_now,
                        privacy_locked=privacy_locked_now,
                    )
                    if m not in tried_models
                ]
                if not cascade or attempt_idx >= 2:
                    raise
                next_model = cascade[0]
                fail_reason = str(run_exc)[:220]
                append_flight_log(
                    bay_id,
                    "FALLBACK_SWITCH",
                    f"⚡ Mid-flight failover: {model} → {next_model} (100% context preserved) · cause: {fail_reason}",
                    level="WARN",
                )
                update_bay_fields(
                    bay_id,
                    status="IN_FLIGHT",
                    ticker=f"⚡ Failover: {model.replace('cf/@cf/', 'cf/')} → {next_model} (context preserved)...",
                )
                set_flight_progress(
                    bay_id,
                    phase="loading",
                    pct=0,
                    label=f"⚡ Failover → {next_model} (context preserved)…",
                    preview="",
                )
                failover_note = f"⚡ Model failover: {orig_model} → {next_model} ({'CF quota/429' if cf_exhausted_now else 'provider error'}; 100% context preserved)"
                model = next_model
                agent_id = f"{_model_slug(model)}/{bay_id}"
                update_bay_fields(bay_id, agent_id=agent_id)
                system_prompt = system_prompt.replace(f"model={tried_models[-1]}", f"model={model}")
        if last_exc is not None:
            raise last_exc
        if failover_note:
            meta["failover"] = failover_note

        # If an Ambient Room turn was stopped by ✋ Time Out!, discard cleanly!
        if is_ambient_turn and chat_origin_chan in _AMBIENT_ABORTED_CHANNELS:
            clear_flight_progress(bay_id)
            update_bay_fields(bay_id, status="LANDED", ticker=f"✋ Time Out called in #{chat_origin_chan} — stood down")
            append_flight_log(bay_id, "AMBIENT_TIMEOUT", f"Discarded ambient reply in #{chat_origin_chan} due to Managing Editor Time Out.", level="WARN")
            return

        # Respectful [PASS] autonomy in Ambient Room mode: stay silent, save chips, zero chat clutter!
        if is_ambient_turn and re.fullmatch(r"[\[\(\*\s]*PASS[\]\)\*\s\.!]*", response_text.strip(), flags=re.I):
            clear_flight_progress(bay_id)
            _record_ambient_turn(chat_origin_chan, bay_id, passed=True)
            update_bay_fields(bay_id, status="LANDED", ticker=f"Ambient [PASS] in #{chat_origin_chan} (chip saved)")
            append_flight_log(bay_id, "AMBIENT_PASS", f"Read #{chat_origin_chan} and chose [PASS] — nothing new to add, speaking chip saved.")
            return

        # If this Job Ticket was killed or reopened mid-flight from its card, discard output cleanly!
        if ticket_id is not None and ticket_id in _CANCELLED_TICKETS:
            _CANCELLED_TICKETS.discard(ticket_id)
            clear_flight_progress(bay_id)
            update_bay_fields(bay_id, status="LANDED", ticker=f"Ticket #{ticket_id} cancelled/reopened mid-flight by ATC")
            append_flight_log(bay_id, "TICKET_KILLED", f"Ticket #{ticket_id} was killed or reassigned mid-flight — discarded output without imprinting.", level="WARN")
            return

        thought_snip = (thinking_text[:320] + "...") if len(thinking_text) > 320 else thinking_text
        update_bay_fields(
            bay_id,
            last_thought=thought_snip,
            hot_json=json.dumps(hot_topics[:6], ensure_ascii=False),
            ticker=f"Generated {len(response_text)} chars in {meta.get('elapsed_sec')}s — saving...",
        )
        append_flight_log(
            bay_id,
            "MODEL_OUTPUT",
            f"{model} finished in {meta.get('elapsed_sec')}s ({meta.get('eval_count')} tok, fuel={fuel_preset}/{num_predict}, thinking={meta.get('thinking_chars')}c)"
            + (f" · {meta['failover']}" if meta.get("failover") else ""),
            detail=(f"THOUGHT:\n{thinking_text[:1500]}\n\nOUTPUT:\n{response_text[:8000]}" if thinking_text else response_text[:8000]),
        )
        if meta.get("done_reason") == "length":
            next_fp = _next_fuel_preset(fuel_preset)
            _BAY_FUEL_CAPPED[bay_id] = {
                "fuel_preset": fuel_preset,
                "num_predict": num_predict,
                "next_preset": next_fp,
                "next_tokens": FUEL_PRESETS.get(next_fp, 3072),
                "last_mission": (mission or "")[:1800],
                "at": utc_now(),
            }
            append_flight_log(
                bay_id,
                "FUEL_CAP",
                f"Hit token ceiling ({num_predict} tok). Click ⛽ Refuel & Retry to bump to {next_fp} ({FUEL_PRESETS.get(next_fp, 3072)} tok).",
                level="WARN",
            )
        else:
            _BAY_FUEL_CAPPED.pop(bay_id, None)

        # Extract optional HANDOFF_TO and DM_USER lines
        handoff_target = ""
        handoff_msg = ""
        dm_user_msgs: list[str] = []
        clean_lines = []
        for line in response_text.splitlines():
            m_ho = re.match(r"^\s*HANDOFF_TO:\s*([a-zA-Z0-9._-]+)\s*\|\s*(.+)$", line)
            m_dm = re.match(r"^\s*DM_USER:\s*(.+)$", line)
            if m_ho:
                handoff_target = m_ho.group(1).strip()
                handoff_msg = m_ho.group(2).strip()
            elif m_dm:
                dm_user_msgs.append(m_dm.group(1).strip())
            else:
                clean_lines.append(line)
        # Strip stray trailing [PASS] marker when the agent actually wrote real prose above it
        deliverable = re.sub(r"(?:\r?\n)+\s*[\[\(\*]*PASS[\]\)\*]*\.?\s*$", "", "\n".join(clean_lines).strip(), flags=re.I).strip()
        for dm_txt in dm_user_msgs[:3]:
            post_chat_message(
                "dm-managing-editor",
                bay["label"],
                dm_txt,
                sender_kind="dm",
                model=model,
                ref=f"bay:{bay_id}",
            )
            append_flight_log(bay_id, "DM_USER", f"Sent direct pop-up DM to Managing Editor: {dm_txt[:120]}")

        # Imprint deliverable to Membot cart (production flights only — keep casual Chat/Ambient banter in SQLite chat_messages so production carts stay high-SNR!)
        result_ref = ""
        cpath = resolve_cart_file(cart_id)
        if is_chat_reply:
            append_flight_log(bay_id, "CHAT_HYGIENE", f"Skipped production cart imprint for casual #{chat_origin_chan} chat turn (kept in SQLite chat history).")
        elif cpath and cpath.exists():
            try:
                imp_out = BRIDGE.imprint(
                    cart_id=cart_id,
                    text=deliverable[:7500],
                    agent_id=agent_id,
                    tags=f"memport,{role},bay:{bay_id},model:{_model_slug(model)}",
                    reasoning=f"Live Proto-Memport flight deliverable from {bay['label']} ({model}).",
                    origin="agent",
                )
                m_addr = re.search(r"local_addr=(\d+)", imp_out)
                addr = int(m_addr.group(1)) if m_addr else 0
                result_ref = f"{cart_id}#{addr}"
                record_hot_touch(bay_id, cart_id, addr, deliverable[:140])
                append_flight_log(bay_id, "MEMBOX_IMPRINT", f"Imprinted to {result_ref} ({agent_id})", detail=imp_out)
            except Exception as imp_exc:
                append_flight_log(bay_id, "MEMBOX_WARN", f"Imprint skipped: {imp_exc}", level="WARN")
        else:
            append_flight_log(
                bay_id,
                "MEMBOX_WARN",
                f"Cart '{cart_id}' not created yet on 8250 (output saved to flight log / drafts).",
                level="WARN",
            )

        # Optional Shared Team Blackboard Cart mirror (when configured on this team!)
        if team_shared_cart and not is_chat_reply and "membox_write" in bay_tools:
            sb_path = resolve_cart_file(team_shared_cart)
            if sb_path and sb_path.exists():
                try:
                    sb_text = f"[{bay['label']} ({bay_id}) · {model} · {utc_now()}]\n{deliverable[:4000]}"
                    sb_out = BRIDGE.imprint(
                        cart_id=team_shared_cart,
                        text=sb_text,
                        agent_id=agent_id,
                        tags=f"memport,team:{eff_tid},blackboard,{role}",
                        reasoning=f"Shared Team Blackboard entry mirrored from {bay['label']} flight.",
                        origin="agent",
                    )
                    m_sb = re.search(r"local_addr=(\d+)", sb_out)
                    sb_addr = int(m_sb.group(1)) if m_sb else 0
                    record_hot_touch(bay_id, team_shared_cart, sb_addr, deliverable[:120])
                    append_flight_log(bay_id, "TEAM_BLACKBOARD", f"Mirrored summary to shared cart {team_shared_cart}#{sb_addr}")
                except Exception as sb_exc:
                    append_flight_log(bay_id, "TEAM_BLACKBOARD_WARN", f"Shared cart mirror skipped: {sb_exc}", level="WARN")

        # Bays with draft_export automatically save a timestamped Markdown draft (+ .email.html) — skip for quick chat Q&A!
        if ("draft_export" in bay_tools or role == "journalist" or bay_id in ("ai-journalist", "poly-pi")) and not is_chat_reply:
            stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
            if is_polymath:
                fname = f"polymath-abstract-{stamp}.md"
            elif is_newsroom:
                fname = f"newsroom-post-{stamp}.md"
            else:
                fname = f"{eff_tid or bay_id}-draft-{stamp}.md"
            draft_path = DRAFTS_DIR / fname
            hero_md = ""
            # Optional Flux.1 Schnell editorial header illustration when cf_image_gen is checked on this bay!
            if "cf_image_gen" in bay_tools and cf_configured() and not bool(bay.get("local_only")):
                n_now = get_daily_neuron_usage()
                if float(n_now.get("pct") or 0) < int(n_now.get("soft_cap_pct") or 90):
                    first_h = next((ln.lstrip("#").strip() for ln in deliverable.splitlines() if ln.strip().startswith("#")), "") or fname
                    img_prompt = (
                        f"Clean editorial magazine header illustration for an article titled '{first_h[:140]}'. "
                        f"Minimalist modern digital art, crisp geometric lighting, no text or watermarks, high aesthetic quality."
                    )
                    try:
                        img_res = call_cloudflare_image(img_prompt, slug=first_h[:28])
                        hero_md = f"![Editorial illustration: {first_h[:80]}]({img_res['url']})\n\n"
                        append_flight_log(
                            bay_id,
                            "CF_IMAGE_GEN",
                            f"Generated Flux.1 header {img_res['filename']} ({round(img_res['bytes']/1024, 1)} KB in {img_res['elapsed_sec']}s, ~{img_res['neurons_est']}n)",
                        )
                    except Exception as img_exc:
                        append_flight_log(bay_id, "CF_IMAGE_WARN", f"Header image skipped: {img_exc}", level="WARN")
            safe_deliverable, red_d = _guard_redact(deliverable)
            if red_d:
                append_flight_log(bay_id, "SECRET_REDACTED", f"🛡️ Secret Guard scrubbed draft export ({red_d})", level="WARN")
            draft_path.write_text(
                f"<!-- Generated by {agent_id} via Proto-Memport ({utc_now()}) -->\n\n{hero_md}{safe_deliverable}\n",
                encoding="utf-8",
            )
            result_ref = result_ref or f"memport-proto/drafts/{draft_path.name}"
            append_flight_log(bay_id, "DRAFT_SAVED", f"Saved Draft: {draft_path.name}")
            if MD_TO_EMAIL and MD_TO_EMAIL.exists():
                try:
                    subprocess.run(
                        [sys.executable, str(MD_TO_EMAIL), str(draft_path)],
                        check=False,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=15,
                    )
                except Exception:
                    pass

        # Resolve acknowledged cues, complete claimed ticket, save deliverable, and post any handoff/reply
        now = utc_now()
        with _DB_LOCK, get_db() as conn:
            conn.execute(
                """
                INSERT INTO deliverables (bay_id, cart_id, agent_id, model, result_ref, text, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (bay_id, cart_id, agent_id, model, result_ref, deliverable[:12000], now),
            )
            for c in open_cues:
                if c["to_agent"] in (bay_id, bay["agent_id"]):
                    conn.execute("UPDATE comms SET status = 'resolved', updated_at = ? WHERE id = ?", (now, c["id"]))
            if ticket:
                conn.execute(
                    "UPDATE tickets SET status = 'done', result_ref = ?, summary = ?, updated_at = ? WHERE id = ? AND status = 'claimed'",
                    (result_ref, deliverable[:240], now, ticket["id"]),
                )
            # Post a summary reply to Comms Bus so Managing Editor sees the landing
            conn.execute(
                """
                INSERT INTO comms (from_agent, to_agent, kind, condition, text, ref, status, created_at, updated_at)
                VALUES (?, 'managing-editor', 'reply', 'blue', ?, ?, 'open', ?, ?)
                """,
                (
                    bay_id,
                    f"Landed ({meta.get('elapsed_sec')}s, {model}): {deliverable[:260]}{'...' if len(deliverable) > 260 else ''}",
                    result_ref,
                    now,
                    now,
                ),
            )
            if handoff_target and handoff_msg:
                conn.execute(
                    """
                    INSERT INTO comms (from_agent, to_agent, kind, condition, text, ref, status, created_at, updated_at)
                    VALUES (?, ?, 'handoff', 'yellow', ?, ?, 'open', ?, ?)
                    """,
                    (bay_id, handoff_target, handoff_msg, result_ref, now, now),
                )
            conn.execute(
                """
                UPDATE bays
                   SET status = 'LANDED',
                       ticker = ?,
                       runs_count = runs_count + 1,
                       last_run_sec = ?,
                       updated_at = ?
                 WHERE bay_id = ?
                """,
                (
                    f"Landed ({meta.get('elapsed_sec')}s · {model})" + (f" → {result_ref}" if result_ref else ""),
                    round(time.monotonic() - t_start, 2),
                    now,
                    bay_id,
                ),
            )
            conn.commit()
        if handoff_target and handoff_msg:
            append_flight_log(bay_id, "HANDOFF", f"Posted handoff to {handoff_target}: {handoff_msg}")

        # Build sleek CC-13 inline collapsible tool & thinking pills from this flight's step trail!
        _PILL_MAP = {
            "EPISODIC_RECALL": ("🧠", "Membot Recall"),
            "WEB_FETCH": ("📰", "RSS / Wire Fetch"),
            "PRIMARY_READ": ("🌐", "Membraine Read"),
            "WEATHER_FETCH": ("🌤", "Live Weather"),
            "REPO_SCAN": ("🔍", "Repo Scan"),
            "PAPER_SEARCH": ("📚", "Paper Search"),
            "CF_IMAGE_GEN": ("🎨", "Flux Image Gen"),
            "FALLBACK_SWITCH": ("⚡", "Model Failover"),
            "SECRET_REDACTED": ("🛡️", "Secret Guard"),
            "MEMBOX_IMPRINT": ("💾", "Membot Imprint"),
        }
        chat_pills: list[dict[str, str]] = []
        try:
            for st_item in get_latest_flight_trail(bay_id):
                ph = str(st_item.get("phase") or "")
                if ph in _PILL_MAP:
                    ico, lbl = _PILL_MAP[ph]
                    chat_pills.append({
                        "icon": ico,
                        "label": lbl,
                        "summary": str(st_item.get("message") or "")[:140],
                        "detail": str(st_item.get("detail") or "")[:900],
                    })
        except Exception:
            pass
        chat_meta: dict[str, Any] = {
            "elapsed_sec": meta.get("elapsed_sec"),
            "tokens": meta.get("eval_count"),
            "controller": eff_controller,
            "failover": meta.get("failover", ""),
            "thinking": thinking_text[:1800] if thinking_text else "",
            "pills": chat_pills[:6],
        }

        # Mirror reply / landing summary cleanly into the exact Discord-style Team Chat Room channel
        chat_chan = chat_origin_chan or (team_id or (bay.get("team_id") or "")).strip() or "job-board"
        chat_cap = 4500 if is_chat_reply else 900
        safe_chat_body, _ = _guard_redact(deliverable)
        chat_snip = safe_chat_body[:chat_cap] + (f"\n\n*(truncated at {chat_cap} chars — open Cart or Drafts for full text)*" if len(safe_chat_body) > chat_cap else "")
        posted_mid = post_chat_message(
            chat_chan,
            bay["label"],
            f"{chat_snip}" + (f"\n\n*→ Handoff to `@{handoff_target}`: {handoff_msg}*" if handoff_target and handoff_msg else ""),
            sender_kind="agent",
            model=model,
            ref=result_ref,
            meta=chat_meta,
        )
        if is_ambient_turn and chat_origin_chan:
            _record_ambient_turn(chat_origin_chan, bay_id, latest_msg_id=posted_mid, passed=False)
        elif is_chat_reply and chat_origin_chan:
            _advance_ambient_cursor(chat_origin_chan, bay_id, posted_mid)

        # Deterministic Team Relay continuation (skip on casual Chat @mentions or Tasklist-driven steps!)
        if tasklist_item_id is not None:
            _complete_tasklist_item(
                tasklist_item_id,
                result_ref=result_ref or f"{bay_id}:landed",
                notes=f"Completed by {bay_id} ({model}) in {round(time.monotonic() - t_start, 2)}s",
            )
        eff_team_id = team_id or (bay.get("team_id") or "")
        if eff_team_id and not is_chat_reply and tasklist_item_id is None:
            _advance_team_relay(
                finished_bay_id=bay_id,
                team_id=eff_team_id,
                cycle_id=cycle_id,
                handoff_target=handoff_target,
                handoff_msg=handoff_msg,
                result_ref=result_ref,
                ollama_url=ollama_url,
            )
    except Exception as exc:
        # Automatic error recovery: roll back acknowledged cues & incomplete ticket to 'open' so nothing is lost on retry!
        rolled_back = 0
        try:
            rb_now = utc_now()
            with _DB_LOCK, get_db() as conn:
                for cid in acked_cue_ids:
                    cur = conn.execute(
                        "UPDATE comms SET status = 'open', updated_at = ? WHERE id = ? AND status = 'ack'",
                        (rb_now, cid),
                    )
                    rolled_back += cur.rowcount
                if ticket:
                    conn.execute(
                        "UPDATE tickets SET status = 'open', claimed_by = '', updated_at = ? WHERE id = ? AND status = 'claimed'",
                        (rb_now, ticket["id"]),
                    )
                if tasklist_item_id is not None:
                    conn.execute(
                        "UPDATE tasklist_items SET status = 'error', notes = ?, updated_at = ? WHERE id = ?",
                        (f"Flight error on {bay_id}: {str(exc)[:220]}", rb_now, tasklist_item_id),
                    )
                conn.commit()
        except Exception:
            pass
        rb_note = f" ({rolled_back} cue{'s' if rolled_back != 1 else ''} restored to open — click [↻ Retry])" if rolled_back else ""
        update_bay_fields(bay_id, status="ERROR", ticker=f"Flight error: {str(exc)[:100]}{rb_note}")
        append_flight_log(bay_id, "ERROR", f"{exc}{rb_note}", level="ERROR")
        # If this bay errored during an active team cycle, release the team from stuck RUNNING state!
        eff_err_tid = team_id or (bay.get("team_id") if "bay" in locals() and isinstance(bay, dict) else "")
        if eff_err_tid:
            try:
                with _DB_LOCK, get_db() as conn:
                    conn.execute(
                        "UPDATE teams SET status = 'IDLE', pending_bay_id = '', active_cycle_id = '', updated_at = ? WHERE team_id = ? AND status IN ('RUNNING', 'HOLDING')",
                        (utc_now(), eff_err_tid),
                    )
                    conn.commit()
            except Exception:
                pass
        # Phase 1 Mayday Recovery Ticket (v0.9.0): spawn a scoped RED ticket so any healthy teammate can grab the baton!
        mayday_tid = 0
        try:
            is_amb_err = bool("is_ambient_turn" in locals() and is_ambient_turn)
            if not is_amb_err:
                m_now = utc_now()
                m_role = (bay.get("role") if "bay" in locals() and isinstance(bay, dict) else "any") or "any"
                m_cart = (bay.get("cart_id") if "bay" in locals() and isinstance(bay, dict) else bay_id) or bay_id
                m_body = (
                    f"[MAYDAY RECOVERY · EXCLUDE_BAY:{bay_id}]\n"
                    f"Failed Bay: {bay_id} (team={eff_err_tid or 'solo'}, cart={m_cart})\n"
                    f"Error: {str(exc)[:280]}\n"
                    f"Original Mission:\n{(mission or '(default stage deliverable)')[:900]}"
                )
                with _DB_LOCK, get_db() as conn:
                    cur_m = conn.execute(
                        """
                        INSERT INTO tickets (title, body, capability, condition, status, created_by, claimed_by, result_ref, created_at, updated_at)
                        VALUES (?, ?, ?, 'red', 'open', 'Mayday Recovery', '', ?, ?, ?)
                        """,
                        (f"🚑 [MAYDAY] Recover failed flight for {bay_id}", m_body, m_role, m_cart, m_now, m_now),
                    )
                    mayday_tid = int(cur_m.lastrowid or 0)
                    conn.commit()
                append_flight_log(bay_id, "MAYDAY_TICKET", f"Spawned Recovery Job Ticket #{mayday_tid} so a healthy teammate can pick up the baton.", level="WARN")
        except Exception:
            pass
        try:
            err_chan = (
                (chat_origin_chan if "chat_origin_chan" in locals() and chat_origin_chan else "")
                or eff_err_tid
                or "ai-newsroom"
            )
            avail = list_ollama_models(ollama_url)
            sugg = " / ".join(avail[:2]) if avail else "an installed Ollama model"
            md_note = f" Spawned **Recovery Job Ticket #{mayday_tid}** so any healthy teammate can pick up the task!" if mayday_tid else ""
            post_chat_message(
                err_chan,
                "Flight Control",
                f"🚑 **[MAYDAY] {bay_id}** hit a flight error: `{str(exc)[:180]}` — click **↻ Retry Flight** on its bay card (or switch to `{sugg}` in its floating palette `❐`!).{md_note}",
                sender_kind="system",
            )
        except Exception:
            pass
    finally:
        _FLIGHT_PROGRESS.pop(bay_id, None)
        with _FLIGHTS_LOCK:
            _ACTIVE_FLIGHTS.pop(bay_id, None)


def _advance_team_relay(
    *,
    finished_bay_id: str,
    team_id: str,
    cycle_id: str,
    handoff_target: str,
    handoff_msg: str,
    result_ref: str,
    ollama_url: str,
) -> None:
    """Deterministically advance a Team cycle in AUTO/AUTOPILOT mode with Hold-at-Gate & bounded follow-ups."""
    now = utc_now()
    next_bay_id = ""
    relay_reason = ""
    gated_hold = False
    cycle_completed = False
    team_label = team_id
    ap_post_action: tuple[str, int, int, str] | None = None

    with _DB_LOCK, get_db() as conn:
        trow = conn.execute("SELECT * FROM teams WHERE team_id = ?", (team_id,)).fetchone()
        if not trow:
            return
        team = dict(trow)
        team_label = team["label"]
        mode = (team.get("mode") or "manual").lower()
        if mode == "manual":
            return
        # If triggered from an explicit cycle, verify cycle is still active; if standalone bay takeoff in AUTO, start implicit pass
        active_cid = team.get("active_cycle_id") or ""
        if cycle_id and active_cid != cycle_id:
            return
        if not active_cid:
            # Implicit 1-pass relay when operator clicks [Take Off] on Stage 1 while team is in AUTO
            try:
                stages_chk = json.loads(team.get("stage_order_json") or "[]")
            except Exception:
                stages_chk = []
            if not stages_chk or stages_chk[0] != finished_bay_id:
                return
            active_cid = f"cyc-{int(time.time())}"
            conn.execute(
                "UPDATE teams SET active_cycle_id = ?, cycle_hops = 0, status = 'RUNNING', updated_at = ? WHERE team_id = ?",
                (active_cid, now, team_id),
            )
            cycle_id = active_cid
            team["cycle_hops"] = 0

        if _GLOBAL_HOLD.is_set():
            conn.execute(
                "UPDATE teams SET status = 'HOLDING', updated_at = ? WHERE team_id = ?",
                (now, team_id),
            )
            conn.commit()
            return

        try:
            stages: list[str] = json.loads(team.get("stage_order_json") or "[]")
        except Exception:
            stages = []
        if finished_bay_id not in stages:
            return
        cur_idx = stages.index(finished_bay_id)
        hops = int(team.get("cycle_hops") or 0)
        max_hops = int(team.get("max_followups") or 2)

        # Allow bounded backward/sideways follow-up only when hops < max_followups; otherwise advance deterministically
        if (
            handoff_target
            and handoff_target in stages
            and handoff_target != finished_bay_id
            and stages.index(handoff_target) <= cur_idx
            and hops < max_hops
        ):
            next_bay_id = handoff_target
            hops += 1
            relay_reason = f"bounded follow-up ({hops}/{max_hops})"
            conn.execute(
                "UPDATE teams SET cycle_hops = ?, updated_at = ? WHERE team_id = ?",
                (hops, now, team_id),
            )
        elif cur_idx + 1 < len(stages):
            next_bay_id = stages[cur_idx + 1]
            relay_reason = f"stage {cur_idx + 2}/{len(stages)}"
        else:
            # Final stage completed -> check bounded multi-pass AUTOPILOT vs single-pass AUTO!
            cycle_completed = True
            ap_runs = max(1, int(team.get("autopilot_runs") or 3))
            ap_done = int(team.get("autopilot_done") or 0) + 1
            ap_continue = (mode == "autopilot") and (ap_done < ap_runs) and (not _GLOBAL_HOLD.is_set())
            ap_brief = (team.get("last_brief") or "").strip()
            conn.execute(
                "UPDATE comms SET status = 'resolved', updated_at = ? WHERE to_agent = ? AND status = 'open'",
                (now, f"team:{team_id}"),
            )
            # Safety: automatically disengage AUTOPILOT -> AUTO once final pass completes,
            # while keeping status=COMPLETED and locked_by intact until the principal clicks [Ack & Release]!
            next_mode = "auto" if (mode == "autopilot" and not ap_continue) else mode
            conn.execute(
                """
                UPDATE teams
                   SET status = ?, mode = ?, active_cycle_id = '', pending_bay_id = '',
                       autopilot_done = ?, updated_at = ?
                 WHERE team_id = ?
                """,
                ("RUNNING" if ap_continue else "COMPLETED", next_mode, ap_done if mode == "autopilot" else 0, now, team_id),
            )
            conn.execute(
                """
                INSERT INTO comms (from_agent, to_agent, kind, condition, text, ref, status, created_at, updated_at)
                VALUES (?, 'managing-editor', 'reply', 'blue', ?, ?, 'open', ?, ?)
                """,
                (
                    f"team:{team_id}",
                    (
                        f"✈️ Autopilot Pass {ap_done}/{ap_runs} complete ({' → '.join(stages)}) — launching Pass {ap_done + 1}/{ap_runs} for the next distinct article!"
                        if ap_continue
                        else (
                            f"🏁 Autopilot finished all {ap_done}/{ap_runs} passes ({' → '.join(stages)}). Parked at LANDED — open Drafts & Docs to read your articles!"
                            if mode == "autopilot"
                            else f"Team '{team_label}' completed 1 full pass ({' → '.join(stages)}). Parked at LANDED — ready for your review or [Launch Team] again."
                        )
                    ),
                    result_ref,
                    now,
                    now,
                ),
            )
            conn.commit()
            if ap_continue:
                ap_post_action = ("continue", ap_done, ap_runs, ap_brief)
            elif mode == "autopilot":
                ap_post_action = ("done", ap_done, ap_runs, ap_brief)

        if not cycle_completed:
            # Check Hold-at-Gate on next_bay_id
            nrow = conn.execute("SELECT * FROM bays WHERE bay_id = ?", (next_bay_id,)).fetchone()
            if not nrow or nrow["is_tower"]:
                return
            if nrow["hold_gate"]:
                gated_hold = True
                conn.execute(
                    "UPDATE teams SET status = 'HOLDING', pending_bay_id = ?, updated_at = ? WHERE team_id = ?",
                    (next_bay_id, now, team_id),
                )
                conn.execute(
                    "UPDATE bays SET status = 'HOLDING', ticker = ?, updated_at = ? WHERE bay_id = ?",
                    (f"Held at Gate ({team_label}) — awaiting ATC clearance", now, next_bay_id),
                )
                conn.execute(
                    """
                    INSERT INTO comms (from_agent, to_agent, kind, condition, text, ref, status, created_at, updated_at)
                    VALUES (?, 'managing-editor', 'question', 'yellow', ?, ?, 'open', ?, ?)
                    """,
                    (
                        f"team:{team_id}",
                        f"Gate checkpoint reached before '{next_bay_id}' ({relay_reason}). Review upstream output and click [Clear Gate & Resume].",
                        result_ref,
                        now,
                        now,
                    ),
                )
                conn.commit()
            else:
                # Ensure deterministic handoff cue exists for next_bay_id if the model didn't target it
                if handoff_target != next_bay_id:
                    conn.execute(
                        """
                        INSERT INTO comms (from_agent, to_agent, kind, condition, text, ref, status, created_at, updated_at)
                        VALUES (?, ?, 'handoff', 'yellow', ?, ?, 'open', ?, ?)
                        """,
                        (
                            finished_bay_id,
                            next_bay_id,
                            f"[AUTO RELAY · {team_label} · {relay_reason}] Upstream '{finished_bay_id}' landed — proceed with your stage deliverable.",
                            result_ref,
                            now,
                            now,
                        ),
                    )
                conn.execute(
                    "UPDATE teams SET status = 'RUNNING', pending_bay_id = '', updated_at = ? WHERE team_id = ?",
                    (now, team_id),
                )
                conn.commit()

    if gated_hold:
        append_flight_log(next_bay_id, "GATE_HOLD", f"Paused at Hold-at-Gate checkpoint ({team_label}, {relay_reason})", level="WARN")
        return

    if ap_post_action:
        act, ap_done, ap_runs, ap_brief = ap_post_action
        if act == "continue":
            post_chat_message(
                team_id,
                "Flight Control",
                f"┄┄ ✈️ **Autopilot Pass {ap_done}/{ap_runs} complete!** Fresh draft saved (`{result_ref or 'drafts'}`). Launching **Pass {ap_done + 1}/{ap_runs}** for a brand-new, uncovered story… ┄┄",
                sender_kind="system",
                ref=result_ref,
            )
            next_brief = (
                f"[AUTOPILOT PASS {ap_done + 1}/{ap_runs}] Pick a DIFFERENT, uncovered AI story/angle not yet in Already Published Articles! "
                + (f"Editorial direction: {ap_brief}" if ap_brief else "Produce a fresh, crisp blog post with verified hyperlinks.")
            )
            threading.Timer(
                2.5,
                launch_team_cycle,
                args=(team_id,),
                kwargs={"brief": next_brief, "ollama_url": ollama_url, "keep_autopilot_count": True},
            ).start()
        elif act == "done":
            post_chat_message(
                team_id,
                "Flight Control",
                f"🏁 **Autopilot finished all {ap_done}/{ap_runs} articles!** Autopilot disengaged to `AUTO` for safety — click **✓ Ack & Release** on the green-haloed team card once you've reviewed **Drafts & Docs** to free the crew.",
                sender_kind="system",
                ref=result_ref,
            )
        return

    if next_bay_id and not cycle_completed:
        append_flight_log(finished_bay_id, "TEAM_RELAY", f"Auto-advancing {team_label} → {next_bay_id} ({relay_reason})")
        launch_bay_flight(next_bay_id, team_id=team_id, cycle_id=cycle_id, ollama_url=ollama_url)


_CLEARANCE_HOOKS: list[Any] = []


def register_clearance_hook(hook_fn: Any) -> None:
    """Register a pre-flight governance hook (e.g. Hestia) returning ('allow'|'deny'|'escalate', reason)."""
    if callable(hook_fn) and hook_fn not in _CLEARANCE_HOOKS:
        _CLEARANCE_HOOKS.append(hook_fn)


def _log_clearance(
    bay_id: str,
    controller: str,
    trigger: str,
    decision: str,
    reason: str,
    *,
    gate_armed: bool = False,
    clear_gate_used: bool = False,
) -> None:
    try:
        with _DB_LOCK, get_db() as conn:
            conn.execute(
                """
                INSERT INTO clearance_log (bay_id, controller, trigger, decision, reason, gate_armed, clear_gate_used, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (bay_id, controller[:60], trigger[:40], decision, reason[:300], 1 if gate_armed else 0, 1 if clear_gate_used else 0, utc_now()),
            )
            conn.commit()
    except Exception:
        pass


def evaluate_preflight_clearance(
    bay_id: str,
    *,
    mission: str = "",
    controller: str = "",
    caller_role: str = "operator",
    trigger: str = "manual",
    clear_gate: bool = False,
    confirm_tower: bool = False,
    override_hold: bool = False,
) -> tuple[str, str]:
    """Unified pre-flight governance gate (allow / deny / escalate) run inside launch_bay_flight() for EVERY launch path."""
    # Defense-in-depth: non-operator tokens can NEVER clear Hold-at-Gate, override Master HOLD ALL, or dispatch Tower bays.
    eff_role = (caller_role or "agent").strip().lower()
    if eff_role != "operator":
        clear_gate = False
        override_hold = False
        confirm_tower = False

    is_tower = False
    gate_armed = False
    bay_dict: dict[str, Any] = {"bay_id": bay_id}
    try:
        with _DB_LOCK, get_db() as conn:
            brow = conn.execute("SELECT * FROM bays WHERE bay_id = ?", (bay_id,)).fetchone()
            if not brow:
                _log_clearance(bay_id, controller, trigger, "deny", f"Unknown bay '{bay_id}'")
                return "deny", f"Bay '{bay_id}' not found."
            bay_dict = dict(brow)
            is_tower = bool(brow["is_tower"])
            gate_armed = bool(brow["hold_gate"])
    except Exception as exc:
        _log_clearance(bay_id, controller, trigger, "deny", f"Clearance DB error: {exc}")
        return "deny", f"Pre-flight clearance check failed: {exc}"

    if is_tower and not confirm_tower:
        msg = f"Controller's Chair ('{bay_id}') is minding the store — pass confirm_tower=true as an operator if you really want to dispatch the ATC on this task."
        _log_clearance(bay_id, controller, trigger, "escalate", msg, gate_armed=gate_armed)
        return "escalate", msg

    if _GLOBAL_HOLD.is_set() and not override_hold:
        msg = "Master HOLD ALL is active — release HOLD ALL in the ATC bar to clear takeoffs."
        _log_clearance(bay_id, controller, trigger, "deny", msg, gate_armed=gate_armed)
        return "deny", msg

    if gate_armed and not clear_gate:
        msg = f"🚦 Hold-at-Gate is armed on bay '{bay_id}' ({trigger}, role={eff_role}) — explicit human operator clearance (clear_gate=true with operator token) required before takeoff."
        try:
            with _DB_LOCK, get_db() as conn:
                conn.execute(
                    "UPDATE bays SET status = 'HOLDING', ticker = ?, updated_at = ? WHERE bay_id = ? AND status != 'IN_FLIGHT'",
                    (f"Held at Gate ({trigger}) — awaiting operator clearance", utc_now(), bay_id),
                )
                conn.commit()
        except Exception:
            pass
        append_flight_log(bay_id, "GATE_HOLD", msg, level="WARN")
        _log_clearance(bay_id, controller, trigger, "escalate", msg, gate_armed=True, clear_gate_used=False)
        return "escalate", msg

    # External governance hooks (e.g., Hestia pre-flight policy engine)
    for hook in list(_CLEARANCE_HOOKS):
        try:
            h_dec, h_reason = hook(
                bay=bay_dict,
                mission=mission,
                controller=controller,
                trigger=trigger,
                clear_gate=clear_gate,
            )
            h_dec = str(h_dec or "deny").strip().lower()
            if h_dec not in ("allow", "deny", "escalate"):
                h_dec = "deny"
            if h_dec != "allow":
                msg = str(h_reason or f"Blocked by pre-flight governance hook ({h_dec}).")
                append_flight_log(bay_id, "CLEARANCE_" + h_dec.upper(), msg, level="WARN")
                _log_clearance(bay_id, controller, trigger, h_dec, msg, gate_armed=gate_armed, clear_gate_used=clear_gate)
                return h_dec, msg
        except Exception as exc:
            msg = f"Pre-flight governance hook failed closed: {exc}"
            _log_clearance(bay_id, controller, trigger, "deny", msg, gate_armed=gate_armed, clear_gate_used=clear_gate)
            return "deny", msg

    allow_reason = f"Gate explicitly cleared by operator ({controller})" if (gate_armed and clear_gate) else f"Pre-flight clearance granted (role={eff_role})"
    _log_clearance(bay_id, controller, trigger, "allow", allow_reason, gate_armed=gate_armed, clear_gate_used=clear_gate)
    return "allow", allow_reason


def launch_bay_flight(
    bay_id: str,
    mission: str = "",
    ticket_id: int | None = None,
    ollama_url: str = DEFAULT_OLLAMA_URL,
    num_predict_override: int | None = None,
    team_id: str = "",
    cycle_id: str = "",
    override_hold: bool = False,
    confirm_tower: bool = False,
    upgrade_on_retry: bool = False,
    controller: str = "",
    caller_role: str = "operator",
    tasklist_item_id: int | None = None,
    clear_gate: bool = False,
    trigger: str = "manual",
) -> tuple[bool, str]:
    eff_ctrl = (controller or f"👤 {MEMPORT_AUTH_PRINCIPAL}").strip()[:60]
    decision, reason = evaluate_preflight_clearance(
        bay_id,
        mission=mission,
        controller=eff_ctrl,
        caller_role=caller_role,
        trigger=trigger,
        clear_gate=clear_gate,
        confirm_tower=confirm_tower,
        override_hold=override_hold,
    )
    if decision != "allow":
        return False, reason
    with _FLIGHTS_LOCK:
        existing = _ACTIVE_FLIGHTS.get(bay_id)
        if existing and existing.is_alive():
            cur_ctrl = ""
            try:
                with _DB_LOCK, get_db() as conn:
                    r_c = conn.execute("SELECT active_controller FROM bays WHERE bay_id = ?", (bay_id,)).fetchone()
                    cur_ctrl = (r_c["active_controller"] or "") if r_c else ""
            except Exception:
                pass
            if cur_ctrl and cur_ctrl != eff_ctrl:
                return False, f"Collision Guard: Bay '{bay_id}' is currently IN_FLIGHT under {cur_ctrl} — queue a steering note or wait for landing."
            return False, f"Bay '{bay_id}' is already IN_FLIGHT ({cur_ctrl or eff_ctrl})."
        t = threading.Thread(
            target=_execute_bay_flight,
            args=(bay_id, mission, ticket_id, ollama_url, num_predict_override, team_id, cycle_id, upgrade_on_retry, eff_ctrl, tasklist_item_id),
            daemon=True,
            name=f"pilot-{bay_id}",
        )
        _ACTIVE_FLIGHTS[bay_id] = t
        t.start()
    return True, f"Bay '{bay_id}' cleared for takeoff ({eff_ctrl})!"


def launch_team_cycle(
    team_id: str,
    brief: str = "",
    num_predict_override: int | None = None,
    ollama_url: str = DEFAULT_OLLAMA_URL,
    keep_autopilot_count: bool = False,
    principal: str = "Managing Editor",
    caller_role: str = "operator",
) -> tuple[bool, str]:
    if _GLOBAL_HOLD.is_set():
        return False, "Master HOLD ALL is active — release HOLD ALL before launching a team."
    now = utc_now()
    cycle_id = f"cyc-{int(time.time())}"
    eff_principal = (principal or "Managing Editor").strip()[:60]
    with _DB_LOCK, get_db() as conn:
        trow = conn.execute("SELECT * FROM teams WHERE team_id = ?", (team_id,)).fetchone()
        if not trow:
            return False, f"Team '{team_id}' not found."
        team = dict(trow)
        if int(team.get("parked") or 0):
            return False, f"Team '{team['label']}' is parked in the Team Hangar — roll it out onto the tarmac first!"
        # Multiplayer Principal Task-Lock: prevent another principal from hijacking a running or awaiting-ack team!
        cur_lock = (team.get("locked_by") or "").strip()
        if (
            not keep_autopilot_count
            and cur_lock
            and cur_lock.lower() != eff_principal.lower()
            and team.get("status") in ("RUNNING", "HOLDING", "COMPLETED")
        ):
            return False, f"Team '{team['label']}' is task-locked by '{cur_lock}' ({team['status']}) — wait until they Ack & Release it."
        try:
            stages = json.loads(team.get("stage_order_json") or "[]")
        except Exception:
            stages = []
        if not stages:
            return False, f"Team '{team_id}' has no assigned stages."
        first_bay = stages[0]
        if keep_autopilot_count:
            conn.execute(
                """
                UPDATE teams
                   SET active_cycle_id = ?, cycle_hops = 0, pending_bay_id = '',
                       status = 'RUNNING', updated_at = ?
                 WHERE team_id = ?
                """,
                (cycle_id, now, team_id),
            )
        else:
            conn.execute(
                """
                UPDATE teams
                   SET active_cycle_id = ?, cycle_hops = 0, pending_bay_id = '',
                       autopilot_done = 0, status = 'RUNNING', locked_by = ?, last_brief = ?, updated_at = ?
                 WHERE team_id = ?
                """,
                (cycle_id, eff_principal, brief[:400], now, team_id),
            )
        if brief:
            conn.execute(
                """
                INSERT INTO comms (from_agent, to_agent, kind, condition, text, ref, status, created_at, updated_at)
                VALUES ('managing-editor', ?, 'order', 'green', ?, ?, 'open', ?, ?)
                """,
                (first_bay, f"[TEAM BRIEF · {team['label']}] {brief}", f"team:{team_id}", now, now),
            )
        conn.commit()
    ok, msg = launch_bay_flight(
        first_bay,
        mission=brief,
        ollama_url=ollama_url,
        num_predict_override=num_predict_override,
        team_id=team_id,
        cycle_id=cycle_id,
        controller=eff_principal,
        caller_role=caller_role,
        trigger="team_launch",
    )
    if not ok:
        with _DB_LOCK, get_db() as conn:
            conn.execute("UPDATE teams SET status = 'IDLE', active_cycle_id = '', updated_at = ? WHERE team_id = ?", (utc_now(), team_id))
            conn.commit()
        return False, msg
    return True, f"Team '{team['label']}' launched ({team['mode'].upper()} · Stage 1: {first_bay})!"


def resume_team_gate(team_id: str, ollama_url: str = DEFAULT_OLLAMA_URL, controller: str = "") -> tuple[bool, str]:
    if _GLOBAL_HOLD.is_set():
        return False, "Master HOLD ALL is active — release HOLD ALL first."
    now = utc_now()
    with _DB_LOCK, get_db() as conn:
        trow = conn.execute("SELECT * FROM teams WHERE team_id = ?", (team_id,)).fetchone()
        if not trow:
            return False, f"Team '{team_id}' not found."
        team = dict(trow)
        pending = (team.get("pending_bay_id") or "").strip()
        cid = (team.get("active_cycle_id") or "").strip() or f"cyc-{int(time.time())}"
        if not pending:
            return False, f"Team '{team['label']}' is not waiting at a gate."
        conn.execute(
            "UPDATE teams SET status = 'RUNNING', pending_bay_id = '', active_cycle_id = ?, updated_at = ? WHERE team_id = ?",
            (cid, now, team_id),
        )
        conn.commit()
    eff_ctrl = (controller or f"👤 {MEMPORT_AUTH_PRINCIPAL}").strip()[:60]
    append_flight_log(pending, "GATE_CLEARED", f"Operator ({eff_ctrl}) cleared Hold-at-Gate for {team['label']}")
    return launch_bay_flight(pending, team_id=team_id, cycle_id=cid, ollama_url=ollama_url, controller=eff_ctrl, caller_role="operator", clear_gate=True, trigger="gate_clear")


def _auto_claim_loop(ollama_url: str = DEFAULT_OLLAMA_URL) -> None:
    """Gentle background dispatcher: lets idle non-tower bays with auto_claim=1 self-claim open Job Tickets."""
    while True:
        time.sleep(4.0)
        if _GLOBAL_HOLD.is_set():
            continue
        try:
            claimed_pairs: list[tuple[str, int]] = []
            with _DB_LOCK, get_db() as conn:
                open_tickets = [
                    dict(r)
                    for r in conn.execute("SELECT * FROM tickets WHERE status = 'open' ORDER BY id ASC").fetchall()
                ]
                if not open_tickets:
                    continue
                open_tickets.sort(key=lambda t: (CONDITION_RANK.get(t["condition"], 9), t["id"]))
                locked_teams = {
                    r["team_id"]
                    for r in conn.execute(
                        "SELECT team_id FROM teams WHERE locked_by != '' AND status IN ('RUNNING', 'HOLDING', 'COMPLETED')"
                    ).fetchall()
                }
                idle_bays = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT * FROM bays WHERE is_tower = 0 AND auto_claim = 1 AND status IN ('READY', 'LANDED') ORDER BY slot ASC"
                    ).fetchall()
                    if (r["team_id"] or "") not in locked_teams
                ]
                for t in open_tickets:
                    req_cap = (t["capability"] or "any").strip().lower()
                    for b in idle_bays:
                        if b["bay_id"] in _ACTIVE_FLIGHTS:
                            continue
                        if str(b.get("model", "")).startswith("external/"):
                            continue
                        if f"EXCLUDE_BAY:{b['bay_id']}" in str(t.get("body") or ""):
                            continue
                        caps = {c.strip().lower() for c in (b.get("capabilities") or "").split(",") if c.strip()}
                        if req_cap in ("any", "general") or req_cap in caps or req_cap == (b.get("role") or "").lower():
                            cur = conn.execute(
                                "UPDATE tickets SET status = 'claimed', claimed_by = ?, updated_at = ? WHERE id = ? AND status = 'open'",
                                (b["bay_id"], utc_now(), t["id"]),
                            )
                            if cur.rowcount == 1:
                                claimed_pairs.append((b["bay_id"], t["id"]))
                                idle_bays.remove(b)
                            break
                conn.commit()
            for bid, tid in claimed_pairs:
                append_flight_log(bid, "AUTO_CLAIM", f"Self-claimed Job Ticket #{tid}")
                launch_bay_flight(bid, ticket_id=tid, ollama_url=ollama_url, controller="⚙ Auto-Claim", trigger="auto_claim")
        except Exception:
            pass


def _check_and_record_new_wire_urls(team_id: str) -> int:
    """Change-detection gate for scheduled AUTOPILOT sweeps: returns count of unseen wire URLs."""
    items = fetch_live_ai_headlines("AI LLM agent", limit=16, team_id=team_id)
    urls = [h["url"] for h in items if h.get("url")]
    if not urls:
        return 0
    now = utc_now()
    new_count = 0
    with _DB_LOCK, get_db() as conn:
        for u in urls:
            cur = conn.execute(
                "INSERT OR IGNORE INTO seen_urls (team_id, url, first_seen_at) VALUES (?, ?, ?)",
                (team_id, u, now),
            )
            if cur.rowcount == 1:
                new_count += 1
        conn.commit()
    return new_count


def get_ambient_config(channel: str) -> dict[str, Any]:
    chan = (channel or "ai-newsroom").strip() or "ai-newsroom"
    defaults: dict[str, Any] = {
        "channel": chan,
        "enabled": False,
        "ambient_mode": "off",  # 'off' | 'on' | 'auto_delay_1m'
        "chips_enabled": False,
        "chips_per_window": 3,
        "window_min": 15,
        "poll_sec": 12,
        "max_consec_agent_turns": 12,
        "max_agent_replies_since_human": 2,
        "consec_agent_turns": 0,
        "cooldown_until_ts": 0.0,
    }
    try:
        with _DB_LOCK, get_db() as conn:
            row = conn.execute("SELECT v FROM kv_settings WHERE k = ?", (f"ambient_cfg:{chan}",)).fetchone()
        if row and row["v"]:
            parsed = json.loads(row["v"])
            if isinstance(parsed, dict):
                defaults.update(parsed)
                defaults["channel"] = chan
                if "ambient_mode" not in parsed:
                    defaults["ambient_mode"] = "on" if defaults.get("enabled") else "off"
    except Exception:
        pass
    return defaults


def save_ambient_config(channel: str, updates: dict[str, Any]) -> dict[str, Any]:
    chan = (channel or "ai-newsroom").strip() or "ai-newsroom"
    cfg = get_ambient_config(chan)
    if "ambient_mode" in updates and updates["ambient_mode"] is not None:
        am = str(updates["ambient_mode"]).strip().lower()
        if am in ("off", "on", "auto_delay_1m"):
            cfg["ambient_mode"] = am
            cfg["enabled"] = am != "off"
            cfg["cooldown_until_ts"] = 0.0
            if cfg["enabled"]:
                _AMBIENT_ABORTED_CHANNELS.discard(chan)
                cfg["consec_agent_turns"] = 0
    elif "enabled" in updates:
        cfg["enabled"] = bool(updates["enabled"])
        cfg["ambient_mode"] = "on" if cfg["enabled"] else "off"
        cfg["cooldown_until_ts"] = 0.0
        if cfg["enabled"]:
            _AMBIENT_ABORTED_CHANNELS.discard(chan)
            cfg["consec_agent_turns"] = 0
    if "chips_enabled" in updates:
        cfg["chips_enabled"] = bool(updates["chips_enabled"])
    if "chips_per_window" in updates and updates["chips_per_window"] is not None:
        cfg["chips_per_window"] = max(1, min(20, int(updates["chips_per_window"])))
    if "window_min" in updates and updates["window_min"] is not None:
        cfg["window_min"] = max(1, min(120, int(updates["window_min"])))
    if "poll_sec" in updates and updates["poll_sec"] is not None:
        cfg["poll_sec"] = max(6, min(120, int(updates["poll_sec"])))
    if "max_consec_agent_turns" in updates and updates["max_consec_agent_turns"] is not None:
        cfg["max_consec_agent_turns"] = max(2, min(40, int(updates["max_consec_agent_turns"])))
    if "max_agent_replies_since_human" in updates and updates["max_agent_replies_since_human"] is not None:
        cfg["max_agent_replies_since_human"] = max(1, min(8, int(updates["max_agent_replies_since_human"])))
    if "consec_agent_turns" in updates and updates["consec_agent_turns"] is not None:
        cfg["consec_agent_turns"] = max(0, int(updates["consec_agent_turns"]))
    if "cooldown_until_ts" in updates and updates["cooldown_until_ts"] is not None:
        cfg["cooldown_until_ts"] = float(updates["cooldown_until_ts"])
    with _DB_LOCK, get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO kv_settings (k, v, updated_at) VALUES (?, ?, ?)",
            (f"ambient_cfg:{chan}", json.dumps(cfg), utc_now()),
        )
        conn.commit()
    return cfg


def _advance_ambient_cursor(channel: str, bay_id: str, msg_id: int) -> None:
    now = utc_now()
    with _DB_LOCK, get_db() as conn:
        row = conn.execute(
            "SELECT last_seen_msg_id, chip_timestamps_json, pass_count FROM ambient_state WHERE channel = ? AND bay_id = ?",
            (channel, bay_id),
        ).fetchone()
        prev_id = int(row["last_seen_msg_id"]) if row else 0
        chips_j = row["chip_timestamps_json"] if row else "[]"
        passes = int(row["pass_count"]) if row else 0
        conn.execute(
            """
            INSERT OR REPLACE INTO ambient_state (channel, bay_id, last_seen_msg_id, chip_timestamps_json, pass_count, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (channel, bay_id, max(prev_id, int(msg_id)), chips_j, passes, now),
        )
        conn.commit()


def _record_ambient_turn(channel: str, bay_id: str, latest_msg_id: int | None = None, passed: bool = False) -> None:
    cfg = get_ambient_config(channel)
    win_sec = int(cfg.get("window_min", 15)) * 60
    now_ts = time.time()
    now_iso = utc_now()
    with _DB_LOCK, get_db() as conn:
        if latest_msg_id is None:
            r_max = conn.execute("SELECT COALESCE(MAX(id), 0) FROM chat_messages WHERE channel = ?", (channel,)).fetchone()
            latest_msg_id = int(r_max[0]) if r_max else 0
        row = conn.execute(
            "SELECT last_seen_msg_id, chip_timestamps_json, pass_count FROM ambient_state WHERE channel = ? AND bay_id = ?",
            (channel, bay_id),
        ).fetchone()
        prev_id = int(row["last_seen_msg_id"]) if row else 0
        passes = int(row["pass_count"]) if row else 0
        try:
            stamps = [float(x) for x in json.loads((row["chip_timestamps_json"] if row else "[]") or "[]")]
        except Exception:
            stamps = []
        stamps = [ts for ts in stamps if (now_ts - ts) <= win_sec]
        if passed:
            passes += 1
        else:
            stamps.append(now_ts)
        conn.execute(
            """
            INSERT OR REPLACE INTO ambient_state (channel, bay_id, last_seen_msg_id, chip_timestamps_json, pass_count, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (channel, bay_id, max(prev_id, int(latest_msg_id)), json.dumps(stamps), passes, now_iso),
        )
        conn.commit()
    if not passed:
        save_ambient_config(channel, {"consec_agent_turns": int(cfg.get("consec_agent_turns", 0)) + 1})


def get_ambient_channel_status(channel: str) -> dict[str, Any]:
    chan = (channel or "ai-newsroom").strip() or "ai-newsroom"
    cfg = get_ambient_config(chan)
    win_sec = int(cfg.get("window_min", 15)) * 60
    max_chips = int(cfg.get("chips_per_window", 3))
    now_ts = time.time()
    agents_status: list[dict[str, Any]] = []
    with _DB_LOCK, get_db() as conn:
        r_max = conn.execute("SELECT COALESCE(MAX(id), 0) FROM chat_messages WHERE channel = ?", (chan,)).fetchone()
        latest_id = int(r_max[0]) if r_max else 0
        trow = conn.execute("SELECT stage_order_json, parked FROM teams WHERE team_id = ?", (chan,)).fetchone()
        bays_rows = {r["bay_id"]: dict(r) for r in conn.execute("SELECT bay_id, label, status, model FROM bays WHERE is_tower = 0").fetchall()}
        st_rows = {
            r["bay_id"]: dict(r)
            for r in conn.execute("SELECT * FROM ambient_state WHERE channel = ?", (chan,)).fetchall()
        }
    stage_ids: list[str] = []
    if trow and not int(trow["parked"] or 0):
        try:
            stage_ids = [b for b in json.loads(trow["stage_order_json"] or "[]") if b in bays_rows]
        except Exception:
            stage_ids = []
    for bid in stage_ids:
        sr = st_rows.get(bid) or {}
        try:
            stamps = [float(x) for x in json.loads(sr.get("chip_timestamps_json") or "[]") if (now_ts - float(x)) <= win_sec]
        except Exception:
            stamps = []
        agents_status.append({
            "bay_id": bid,
            "label": bays_rows[bid]["label"],
            "chips_used": len(stamps),
            "chips_left": max(0, max_chips - len(stamps)),
            "chips_max": max_chips,
            "pass_count": int(sr.get("pass_count") or 0),
            "last_seen_msg_id": int(sr.get("last_seen_msg_id") or 0),
        })
    cd_until = float(cfg.get("cooldown_until_ts") or 0.0)
    cooldown_remaining_sec = max(0, int(round(cd_until - now_ts))) if cd_until > now_ts else 0
    return {
        **cfg,
        "latest_msg_id": latest_id,
        "cooldown_remaining_sec": cooldown_remaining_sec,
        "agents": agents_status,
        "total_passes": sum(a["pass_count"] for a in agents_status),
    }


def _ambient_room_loop(ollama_url: str = DEFAULT_OLLAMA_URL) -> None:
    """Quiet SQLite-cursor Ambient Room listener (0 GPU / 0 neurons when quiet; 1 sequential speaker at a time; supports [PASS] & Speaking Chips)."""
    time.sleep(5.0)
    while True:
        try:
            time.sleep(4.0)
            if _GLOBAL_HOLD.is_set():
                continue
            with _DB_LOCK, get_db() as conn:
                cfg_rows = conn.execute("SELECT k, v FROM kv_settings WHERE k LIKE 'ambient_cfg:%'").fetchall()
            for row in cfg_rows:
                try:
                    cfg = json.loads(row["v"] or "{}")
                except Exception:
                    continue
                if not cfg.get("enabled"):
                    continue
                chan = str(cfg.get("channel") or row["k"].split(":", 1)[1]).strip()
                if not chan or chan in _AMBIENT_ABORTED_CHANNELS:
                    continue
                poll_sec = max(6, int(cfg.get("poll_sec", 12)))
                now_m = time.monotonic()
                if now_m - _AMBIENT_LAST_TICK.get(chan, 0.0) < poll_sec:
                    continue
                _AMBIENT_LAST_TICK[chan] = now_m

                st = get_ambient_channel_status(chan)
                agents = st.get("agents") or []
                if not agents:
                    continue

                # Anti-Furby safety fuse: either pause cleanly ('on') OR enter a 60s auto-reset cooldown ('auto_delay_1m')!
                consec = int(st.get("consec_agent_turns", 0))
                max_consec = int(st.get("max_consec_agent_turns", 12))
                amode = str(st.get("ambient_mode") or ("on" if st.get("enabled") else "off"))
                cd_until = float(st.get("cooldown_until_ts") or 0.0)
                now_wall = time.time()
                if cd_until > 0:
                    if now_wall < cd_until:
                        continue
                    # 1-minute cooldown finished -> reset fuse and resume listening!
                    save_ambient_config(chan, {"consec_agent_turns": 0, "cooldown_until_ts": 0.0})
                    consec = 0
                if consec >= max_consec:
                    if amode == "auto_delay_1m":
                        save_ambient_config(chan, {"cooldown_until_ts": now_wall + 60.0})
                        post_chat_message(
                            chan,
                            "Flight Control",
                            f"⏳ **Ambient Room Auto-Delay (1m)** — reached `{consec}/{max_consec}` turns; taking a 60s breather before auto-resetting the fuse (click **✋ Time Out!** anytime to hard-stop).",
                            sender_kind="system",
                        )
                    else:
                        save_ambient_config(chan, {"ambient_mode": "off"})
                        post_chat_message(
                            chan,
                            "Flight Control",
                            f"✋ **Ambient Room Auto-Paused** after `{consec}/{max_consec}` consecutive agent turns without a human check-in (anti-Furby safety fuse!). Reply in chat or click **🟢 Ambient** to resume.",
                            sender_kind="system",
                        )
                    continue

                # Wait if any bay in this team is currently flying or holding (one speaker at a time!)
                with _DB_LOCK, get_db() as conn:
                    busy_rows = conn.execute(
                        "SELECT bay_id, status, role FROM bays WHERE is_tower = 0 AND bay_id IN ({})".format(",".join("?" for _ in agents)),
                        [a["bay_id"] for a in agents],
                    ).fetchall()
                    last_msg = conn.execute(
                        "SELECT id, sender, sender_kind FROM chat_messages WHERE channel = ? AND archived = 0 ORDER BY id DESC LIMIT 1",
                        (chan,),
                    ).fetchone()
                    last_human = conn.execute(
                        "SELECT COALESCE(MAX(id), 0) FROM chat_messages WHERE channel = ? AND archived = 0 AND (sender_kind = 'human' OR text LIKE '══ NEW TOPIC%')",
                        (chan,),
                    ).fetchone()
                    last_human_id = int(last_human[0]) if last_human else 0
                    since_human_rows = conn.execute(
                        "SELECT sender FROM chat_messages WHERE channel = ? AND archived = 0 AND sender_kind = 'agent' AND id > ?",
                        (chan, last_human_id),
                    ).fetchall()
                if not last_msg:
                    continue
                role_by_bay = {r["bay_id"]: (r["role"] or "generalist").lower() for r in busy_rows}
                spoken_counts: dict[str, int] = {}
                for sr in since_human_rows:
                    nm = str(sr["sender"] or "")
                    spoken_counts[nm] = spoken_counts.get(nm, 0) + 1
                latest_id = int(last_msg["id"])
                latest_sender = str(last_msg["sender"] or "")
                any_busy = any(
                    r["status"] in ("IN_FLIGHT", "HOLDING")
                    or (r["bay_id"] in _ACTIVE_FLIGHTS and _ACTIVE_FLIGHTS[r["bay_id"]].is_alive())
                    for r in busy_rows
                )
                if any_busy:
                    continue

                # Anti-Ping-Pong Cap (v0.8.5): each agent may speak at most max_per_agent times (default 2) since the last human message / New Topic!
                max_per_agent = max(1, int(st.get("max_agent_replies_since_human") or 2))
                chips_on = bool(st.get("chips_enabled"))
                capped_agents = [a for a in agents if spoken_counts.get(a["label"], 0) >= max_per_agent]
                eligible = [
                    a for a in agents
                    if a["last_seen_msg_id"] < latest_id
                    and a["label"] != latest_sender
                    and spoken_counts.get(a["label"], 0) < max_per_agent
                    and ((not chips_on) or a["chips_left"] > 0)
                ]
                if not eligible:
                    # If 2+ teammates hit their volley cap and unread messages exist, silently settle the floor (0 tokens/neurons!)
                    any_unread = any(a["last_seen_msg_id"] < latest_id for a in agents)
                    if any_unread and len(capped_agents) >= 2:
                        now_iso = utc_now()
                        with _DB_LOCK, get_db() as conn:
                            for a in agents:
                                conn.execute(
                                    """
                                    INSERT INTO ambient_state (channel, bay_id, last_seen_msg_id, chip_timestamps_json, pass_count, updated_at)
                                    VALUES (?, ?, ?, '[]', 0, ?)
                                    ON CONFLICT(channel, bay_id)
                                    DO UPDATE SET last_seen_msg_id = MAX(last_seen_msg_id, excluded.last_seen_msg_id),
                                                  updated_at = excluded.updated_at
                                    """,
                                    (chan, a["bay_id"], latest_id, now_iso),
                                )
                            conn.commit()
                        if str(last_msg["sender_kind"] or "") == "agent":
                            names_s = ", ".join(a["bay_id"] for a in capped_agents)
                            post_chat_message(
                                chan,
                                "Flight Control",
                                f"🛑 **Anti-Ping-Pong Settled** (`{names_s}` each reached `{max_per_agent}` volleys without human input). Room is quiet (`0` tokens/neurons) until you reply or click **🧹 New Topic**!",
                                sender_kind="system",
                            )
                    continue
                # Pick whoever is furthest behind in the room conversation
                eligible.sort(key=lambda a: (a["last_seen_msg_id"], spoken_counts.get(a["label"], 0), a["chips_used"]))
                pick = eligible[0]
                my_turns = spoken_counts.get(pick["label"], 0)
                my_role = role_by_bay.get(pick["bay_id"], "generalist")
                beat_lens = {
                    "researcher": "YOUR BEAT LENS (Researcher): Verify whether claims/numbers are actually grounded in primary sources and call out concrete evidence gaps — do NOT pad with generic policy wish-lists.",
                    "analyst": "YOUR BEAT LENS (Analyst): Hunt for the non-obvious structural tension, trade-off, or contrarian counterargument everyone else missed.",
                    "journalist": "YOUR BEAT LENS (Journalist): Protect the reader! Push to CUT scope and sharpen the angle instead of bolting on more subtopics, and call out dull/cliché titles.",
                }.get(my_role, "YOUR BEAT LENS: Contribute only sharp, concrete, non-redundant substance.")
                chip_note = (
                    f"SPEAKING BUDGET: You have {pick['chips_left']}/{pick['chips_max']} speaking chips left in this {st['window_min']}-minute window. "
                    if chips_on
                    else ""
                )
                # 3rd-Party Circle-Breaker Role (v0.8.5): if 2+ teammates already hit their volley cap, let the 3rd colleague call out circling!
                if len(capped_agents) >= 2:
                    volley_names = ", ".join(a["label"] for a in capped_agents)
                    amb_mission = (
                        f"[CHAT #{chan} AMBIENT CIRCLE-BREAKER] Your teammates ({volley_names}) just traded {max_per_agent} volleys each without Managing Editor input and have been auto-capped to prevent ping-ponging. "
                        f"You have ONE moderator/tie-breaker turn as a sharp colleague in a real newsroom meeting. {beat_lens}\n"
                        f"RULES:\n"
                        f"1. If they are going in circles or repeating themselves, call it out warmly in 2–3 crisp sentences (e.g., 'Hey team, we're circling — let's focus on X or ask the Managing Editor to rule on Y').\n"
                        f"2. If a concrete next action is needed (like running `/launch` to fetch fresh wire stories instead of rehashing old chat), say so directly.\n"
                        f"3. Do NOT repeat their arguments or say 'Why I agree'. If the discussion is already cleanly settled, reply ONLY `[PASS]`."
                    )
                else:
                    amb_mission = (
                        f"[CHAT #{chan} AMBIENT ROOM LISTEN] New message(s) landed in #{chan}. "
                        f"TURN SELF-AWARENESS: You have spoken {my_turns}/{max_per_agent} time(s) since the Managing Editor's last message (hard anti-ping-pong cap = {max_per_agent}). "
                        f"{chip_note}{beat_lens}\n"
                        f"DELTA-ONLY 'WHY' RULE (Non-draconian, high-signal etiquette):\n"
                        f"1. If you agree with teammates, you MUST state a BRAND-NEW concrete reason, risk, or angle nobody has raised yet ('Why I agree: ...').\n"
                        f"2. NEVER agree twice in the same sequence just to second consensus — if you already backed this idea and no one posed a new challenge/question for your beat, reply ONLY `[PASS]`.\n"
                        f"3. Do NOT repeat the article title, do NOT emit `[ELABORATE]`/`[ENCOURAGE]` tags, and do NOT pile on kitchen-sink subtopics.\n"
                        f"4. If the point is naturally settled, reply with ONLY `[PASS]` (exact token, no other words) as a respectful nod."
                    )
                launch_bay_flight(pick["bay_id"], mission=amb_mission, ollama_url=ollama_url, controller="🤖 Ambient Room", trigger="ambient_room")
        except Exception:
            pass


def parse_tasklist_steps(
    steps_text: str = "",
    raw_items: list[dict[str, Any]] | None = None,
    team_stage_order: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Parse structured or multi-line assignment steps ('@ai-researcher: ...' or '[gate] @ai-journalist: ...')."""
    parsed: list[dict[str, Any]] = []
    if isinstance(raw_items, list) and raw_items:
        for idx, it in enumerate(raw_items, 1):
            if not isinstance(it, dict):
                continue
            title = str(it.get("title") or "").strip()
            if not title:
                continue
            parsed.append({
                "seq": int(it.get("seq") or idx),
                "title": title[:2400],
                "assigned_bay": str(it.get("assigned_bay") or "any").strip().lstrip("@") or "any",
                "depends_on_seq": max(0, int(it.get("depends_on_seq") or 0)),
                "hold_gate": 1 if it.get("hold_gate") else 0,
            })
        return parsed

    seq = 0
    for raw_ln in (steps_text or "").splitlines():
        ln = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", raw_ln).strip()
        if not ln:
            continue
        seq += 1
        hold_gate = 0
        if re.search(r"\[gate\]", ln, re.I):
            hold_gate = 1
            ln = re.sub(r"\[gate\]", "", ln, flags=re.I).strip()
        dep_seq = 0
        m_dep = re.search(r"\[after\s*#?(\d+)\]", ln, re.I)
        if m_dep:
            dep_seq = int(m_dep.group(1))
            ln = re.sub(r"\[after\s*#?\d+\]", "", ln, flags=re.I).strip()
        elif seq > 1 and not re.search(r"\[parallel\]", ln, re.I):
            dep_seq = seq - 1
        ln = re.sub(r"\[parallel\]", "", ln, flags=re.I).strip()

        assigned = "any"
        m_asg = re.match(r"^@([a-zA-Z0-9._-]+)\s*[:\-–—]?\s*(.+)$", ln)
        if m_asg:
            assigned = m_asg.group(1).strip()
            ln = m_asg.group(2).strip()
        elif team_stage_order and seq <= len(team_stage_order):
            assigned = team_stage_order[seq - 1]
        if ln:
            parsed.append({
                "seq": seq,
                "title": ln[:2400],
                "assigned_bay": assigned,
                "depends_on_seq": dep_seq,
                "hold_gate": hold_gate,
            })
    return parsed


def list_tasklists_payload(team_id: str = "", limit: int = 25) -> list[dict[str, Any]]:
    with _DB_LOCK, get_db() as conn:
        if team_id:
            tls = [dict(r) for r in conn.execute("SELECT * FROM tasklists WHERE team_id = ? ORDER BY priority ASC, id DESC LIMIT ?", (team_id, limit)).fetchall()]
        else:
            tls = [dict(r) for r in conn.execute("SELECT * FROM tasklists ORDER BY CASE status WHEN 'active' THEN 0 WHEN 'stashed' THEN 1 WHEN 'paused' THEN 2 ELSE 3 END, priority ASC, id DESC LIMIT ?", (limit,)).fetchall()]
        if not tls:
            return []
        ids = [int(t["id"]) for t in tls]
        placeholders = ",".join("?" for _ in ids)
        items_by_tl: dict[int, list[dict[str, Any]]] = {}
        for ir in conn.execute(f"SELECT * FROM tasklist_items WHERE tasklist_id IN ({placeholders}) ORDER BY seq ASC, id ASC", ids).fetchall():
            d = dict(ir)
            items_by_tl.setdefault(int(d["tasklist_id"]), []).append(d)
    out = []
    for t in tls:
        t_items = items_by_tl.get(int(t["id"]), [])
        done_n = sum(1 for x in t_items if x["status"] == "done")
        out.append({
            **t,
            "is_htp": bool(t.get("is_htp")),
            "items": t_items,
            "total_steps": len(t_items),
            "done_steps": done_n,
        })
    return out


def create_tasklist(
    team_id: str,
    title: str,
    *,
    steps_text: str = "",
    raw_items: list[dict[str, Any]] | None = None,
    priority: int = 1,
    is_htp: bool = False,
    created_by: str = "Managing Editor",
    auto_start: bool = True,
) -> dict[str, Any]:
    now = utc_now()
    stage_order: list[str] = []
    if team_id:
        with _DB_LOCK, get_db() as conn:
            tr = conn.execute("SELECT stage_order_json FROM teams WHERE team_id = ?", (team_id,)).fetchone()
            if tr:
                try:
                    stage_order = json.loads(tr["stage_order_json"] or "[]")
                except Exception:
                    stage_order = []
    steps = parse_tasklist_steps(steps_text=steps_text, raw_items=raw_items, team_stage_order=stage_order)
    if not steps:
        raise ValueError("Tasklist needs at least one step.")
    status = "active" if auto_start else "paused"
    with _DB_LOCK, get_db() as conn:
        cur = conn.execute(
            """
            INSERT INTO tasklists (team_id, title, status, priority, is_htp, stashed_brief, created_by, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, '', ?, ?, ?)
            """,
            (team_id, title.strip()[:160], status, int(priority), 1 if is_htp else 0, (created_by or "Managing Editor")[:60], now, now),
        )
        tl_id = int(cur.lastrowid or 0)
        for st in steps:
            conn.execute(
                """
                INSERT INTO tasklist_items (tasklist_id, seq, title, assigned_bay, depends_on_seq, hold_gate, status, result_ref, notes, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 'pending', '', '', ?)
                """,
                (tl_id, st["seq"], st["title"], st["assigned_bay"], st["depends_on_seq"], st["hold_gate"], now),
            )
        conn.commit()
    return next((x for x in list_tasklists_payload(limit=30) if x["id"] == tl_id), {"id": tl_id, "title": title, "status": status})


def trigger_hold_the_presses(
    team_id: str,
    brief: str,
    *,
    steps_text: str = "",
    raw_items: list[dict[str, Any]] | None = None,
    created_by: str = "Managing Editor",
) -> dict[str, Any]:
    """Preemptive Hold the Presses! Stash current team work into Pending/Stash, launch Priority-0 breaking tasklist."""
    now = utc_now()
    stashed_count = 0
    stage_order: list[str] = []
    team_label = team_id
    with _DB_LOCK, get_db() as conn:
        tr = conn.execute("SELECT * FROM teams WHERE team_id = ?", (team_id,)).fetchone()
        if not tr:
            raise ValueError(f"Team '{team_id}' not found.")
        team = dict(tr)
        if int(team.get("parked") or 0):
            raise ValueError(f"Team '{team['label']}' is parked in the Team Hangar — roll it out first!")
        team_label = team["label"]
        try:
            stage_order = json.loads(team.get("stage_order_json") or "[]")
        except Exception:
            stage_order = []

        # 1. Stash any currently active/paused tasklists for this team
        cur_s = conn.execute(
            "UPDATE tasklists SET status = 'stashed', updated_at = ? WHERE team_id = ? AND status IN ('active', 'paused')",
            (now, team_id),
        )
        stashed_count += cur_s.rowcount
        conn.execute(
            """
            UPDATE tasklist_items SET status = 'stashed', updated_at = ?
             WHERE tasklist_id IN (SELECT id FROM tasklists WHERE team_id = ? AND status = 'stashed')
               AND status IN ('pending', 'waiting_gate')
            """,
            (now, team_id),
        )

        # 2. If the team had an in-progress ad-hoc cycle, snapshot it into a stashed tasklist too so nothing is lost!
        if team.get("status") in ("RUNNING", "HOLDING") and (team.get("last_brief") or "").strip():
            cur_sb = conn.execute(
                """
                INSERT INTO tasklists (team_id, title, status, priority, is_htp, stashed_brief, created_by, created_at, updated_at)
                VALUES (?, ?, 'stashed', 1, 0, ?, ?, ?, ?)
                """,
                (team_id, f"📥 Stashed Cycle: {(team.get('last_brief') or '')[:90]}", team.get("last_brief") or "", created_by[:60], now, now),
            )
            sb_tl_id = int(cur_sb.lastrowid or 0)
            for idx, bid in enumerate(stage_order, 1):
                conn.execute(
                    """
                    INSERT INTO tasklist_items (tasklist_id, seq, title, assigned_bay, depends_on_seq, hold_gate, status, result_ref, notes, updated_at)
                    VALUES (?, ?, ?, ?, ?, 0, 'stashed', '', 'Auto-stashed by Hold the Presses!', ?)
                    """,
                    (sb_tl_id, idx, f"Resume {bid}: {(team.get('last_brief') or '')[:260]}", bid, idx - 1, now),
                )
            stashed_count += 1
            conn.execute(
                "UPDATE teams SET status = 'IDLE', pending_bay_id = '', active_cycle_id = '', locked_by = '', updated_at = ? WHERE team_id = ?",
                (now, team_id),
            )
        conn.commit()

    # Pause Ambient chatter cleanly so HTP gets 100% of the runway
    _AMBIENT_ABORTED_CHANNELS.add(team_id)
    save_ambient_config(team_id, {"ambient_mode": "off", "consec_agent_turns": 0, "cooldown_until_ts": 0.0})

    # Build rapid-response HTP steps (custom if provided, else chained across team stages)
    eff_items = raw_items
    if not eff_items and not (steps_text or "").strip():
        eff_items = [
            {
                "seq": idx,
                "title": f"[HOLD THE PRESSES — BREAKING] {brief.strip()[:300]}",
                "assigned_bay": bid,
                "depends_on_seq": idx - 1,
                "hold_gate": 0,
            }
            for idx, bid in enumerate(stage_order or ["any"], 1)
        ]

    htp_tl = create_tasklist(
        team_id=team_id,
        title=f"🚨 HOLD THE PRESSES: {brief.strip()[:95]}",
        steps_text=steps_text,
        raw_items=eff_items,
        priority=0,
        is_htp=True,
        created_by=created_by,
        auto_start=True,
    )
    post_chat_message(
        team_id,
        "Flight Control",
        f"🚨 **HOLD THE PRESSES! ({team_label})** — Breaking priority tasklist **#{htp_tl['id']}** launched by **{created_by}**: _{brief.strip()[:220]}_\n"
        + (f"📥 Stashed `{stashed_count}` prior task(s) into the Pending/Stash folder — crew will automatically return to stashed work once HTP finishes (unless cleared)." if stashed_count else "Runway cleared immediately for breaking priority!"),
        sender_kind="system",
    )
    return {"ok": True, "tasklist": htp_tl, "stashed_count": stashed_count}


def resume_stashed_work(team_id: str) -> dict[str, Any]:
    now = utc_now()
    resumed_ids: list[int] = []
    with _DB_LOCK, get_db() as conn:
        rows = conn.execute(
            "SELECT id, title FROM tasklists WHERE team_id = ? AND status = 'stashed' ORDER BY id ASC",
            (team_id,),
        ).fetchall()
        for r in rows:
            resumed_ids.append(int(r["id"]))
        if resumed_ids:
            placeholders = ",".join("?" for _ in resumed_ids)
            conn.execute(f"UPDATE tasklists SET status = 'active', updated_at = ? WHERE id IN ({placeholders})", [now] + resumed_ids)
            conn.execute(f"UPDATE tasklist_items SET status = 'pending', updated_at = ? WHERE tasklist_id IN ({placeholders}) AND status = 'stashed'", [now] + resumed_ids)
            conn.commit()
    if resumed_ids:
        post_chat_message(
            team_id,
            "Flight Control",
            f"▶ **Resumed Stashed Work** (`{len(resumed_ids)}` tasklist{'s' if len(resumed_ids) != 1 else ''} popped back onto the active runway!).",
            sender_kind="system",
        )
    return {"ok": True, "team_id": team_id, "resumed_ids": resumed_ids}


def discard_stashed_work(team_id: str) -> dict[str, Any]:
    now = utc_now()
    with _DB_LOCK, get_db() as conn:
        cur = conn.execute(
            "UPDATE tasklists SET status = 'cancelled', updated_at = ? WHERE team_id = ? AND status = 'stashed'",
            (now, team_id),
        )
        cleared = cur.rowcount
        conn.execute(
            "UPDATE tasklist_items SET status = 'cancelled', updated_at = ? WHERE tasklist_id IN (SELECT id FROM tasklists WHERE team_id = ? AND status = 'cancelled') AND status = 'stashed'",
            (now, team_id),
        )
        conn.commit()
    if cleared:
        post_chat_message(
            team_id,
            "Flight Control",
            f"🗑 **Cleared Stash Folder** (`{cleared}` stashed tasklist{'s' if cleared != 1 else ''} discarded by controller).",
            sender_kind="system",
        )
    return {"ok": True, "team_id": team_id, "cleared": cleared}


def _complete_tasklist_item(item_id: int, *, result_ref: str = "", notes: str = "") -> None:
    now = utc_now()
    completed_tl: dict[str, Any] | None = None
    auto_pop_tid = ""
    with _DB_LOCK, get_db() as conn:
        irow = conn.execute("SELECT * FROM tasklist_items WHERE id = ?", (item_id,)).fetchone()
        if not irow:
            return
        tl_id = int(irow["tasklist_id"])
        conn.execute(
            "UPDATE tasklist_items SET status = 'done', result_ref = ?, notes = ?, updated_at = ? WHERE id = ?",
            (result_ref[:200], notes[:300], now, item_id),
        )
        rem = conn.execute(
            "SELECT COUNT(*) FROM tasklist_items WHERE tasklist_id = ? AND status NOT IN ('done', 'cancelled')",
            (tl_id,),
        ).fetchone()[0]
        if rem == 0:
            conn.execute("UPDATE tasklists SET status = 'completed', updated_at = ? WHERE id = ?", (now, tl_id))
            trow = conn.execute("SELECT * FROM tasklists WHERE id = ?", (tl_id,)).fetchone()
            if trow:
                completed_tl = dict(trow)
                if int(completed_tl.get("is_htp") or 0) and completed_tl.get("team_id"):
                    has_stash = conn.execute(
                        "SELECT COUNT(*) FROM tasklists WHERE team_id = ? AND status = 'stashed'",
                        (completed_tl["team_id"],),
                    ).fetchone()[0]
                    if has_stash:
                        auto_pop_tid = str(completed_tl["team_id"])
        conn.commit()
    if completed_tl:
        chan = completed_tl.get("team_id") or "ai-newsroom"
        badge = "🚨 **HOLD THE PRESSES Complete!**" if int(completed_tl.get("is_htp") or 0) else "✅ **Tasklist Complete!**"
        post_chat_message(
            chan,
            "Flight Control",
            f"{badge} Tasklist **#{completed_tl['id']}** (`{completed_tl['title']}`) finished all steps!",
            sender_kind="system",
        )
    if auto_pop_tid:
        resume_stashed_work(auto_pop_tid)


def _tasklist_runner_loop(ollama_url: str = DEFAULT_OLLAMA_URL) -> None:
    """Gentle 4s SQLite runner for 📋 Team Tasklists & 🚨 Hold the Presses! (0 GPU / 0 neurons when idle)."""
    while True:
        time.sleep(4.0)
        if _GLOBAL_HOLD.is_set():
            continue
        try:
            launches: list[tuple[str, str, str, int, str]] = []
            gate_notices: list[tuple[str, str]] = []
            now = utc_now()
            with _DB_LOCK, get_db() as conn:
                active_tls = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT * FROM tasklists WHERE status = 'active' ORDER BY priority ASC, id ASC"
                    ).fetchall()
                ]
                if not active_tls:
                    continue
                # If a team has an active Priority-0 HTP tasklist, skip its normal Priority-1 tasklists
                htp_teams = {t["team_id"] for t in active_tls if int(t.get("is_htp") or 0) and t.get("team_id")}
                idle_bays = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT bay_id, team_id, status, model FROM bays WHERE is_tower = 0 AND status IN ('READY', 'LANDED') ORDER BY slot ASC"
                    ).fetchall()
                    if not str(r["model"] or "").startswith("external/")
                    and not (r["bay_id"] in _ACTIVE_FLIGHTS and _ACTIVE_FLIGHTS[r["bay_id"]].is_alive())
                ]
                idle_by_id = {b["bay_id"]: b for b in idle_bays}
                claimed_bays_this_tick: set[str] = set()

                for tl in active_tls:
                    tid = tl.get("team_id") or ""
                    is_htp = bool(tl.get("is_htp"))
                    if (not is_htp) and tid and tid in htp_teams:
                        continue
                    items = [
                        dict(r)
                        for r in conn.execute(
                            "SELECT * FROM tasklist_items WHERE tasklist_id = ? ORDER BY seq ASC, id ASC",
                            (tl["id"],),
                        ).fetchall()
                    ]
                    done_seqs = {int(x["seq"]) for x in items if x["status"] == "done"}
                    for it in items:
                        if it["status"] != "pending":
                            continue
                        dep = int(it.get("depends_on_seq") or 0)
                        if dep > 0 and dep not in done_seqs:
                            continue
                        if int(it.get("hold_gate") or 0) == 1:
                            conn.execute(
                                "UPDATE tasklist_items SET status = 'waiting_gate', updated_at = ? WHERE id = ? AND status = 'pending'",
                                (now, it["id"]),
                            )
                            gate_notices.append((tid or "ai-newsroom", f"🚦 **Tasklist #{tl['id']} Step {it['seq']} Held at Gate:** `{it['title'][:120]}` — click **Clear Gate** in 📋 Tasklists to launch!"))
                            continue
                        asg = (it.get("assigned_bay") or "any").strip()
                        target_bay = ""
                        if asg and asg.lower() != "any":
                            if asg in idle_by_id and asg not in claimed_bays_this_tick:
                                target_bay = asg
                        else:
                            for b in idle_bays:
                                if b["bay_id"] in claimed_bays_this_tick:
                                    continue
                                if (not tid) or (b.get("team_id") == tid):
                                    target_bay = b["bay_id"]
                                    break
                        if not target_bay:
                            continue
                        # Respect bay-level Hold-at-Gate unless this step was explicitly gate-cleared (hold_gate == -1)!
                        step_gate_cleared = int(it.get("hold_gate") or 0) == -1
                        b_gate_row = conn.execute("SELECT hold_gate FROM bays WHERE bay_id = ?", (target_bay,)).fetchone()
                        if b_gate_row and int(b_gate_row["hold_gate"] or 0) and not step_gate_cleared:
                            conn.execute(
                                "UPDATE tasklist_items SET status = 'waiting_gate', updated_at = ? WHERE id = ? AND status = 'pending'",
                                (now, it["id"]),
                            )
                            gate_notices.append((tid or "ai-newsroom", f"🚦 **Tasklist #{tl['id']} Step {it['seq']} Held at Bay Gate (`{target_bay}`):** `{it['title'][:120]}` — click **Clear Gate** in 📋 Tasklists to launch!"))
                            continue
                        cur_u = conn.execute(
                            "UPDATE tasklist_items SET status = 'in_flight', assigned_bay = ?, updated_at = ? WHERE id = ? AND status = 'pending'",
                            (target_bay, now, it["id"]),
                        )
                        if cur_u.rowcount == 1:
                            claimed_bays_this_tick.add(target_bay)
                            ctrl = "🚨 Hold the Presses" if is_htp else f"📋 Tasklist #{tl['id']}"
                            step_mission = f"[TASKLIST #{tl['id']} · STEP {it['seq']}/{len(items)} · {tl['title']}]\nAssignment: {it['title']}"
                            launches.append((target_bay, step_mission, tid, int(it["id"]), ctrl, step_gate_cleared))
                conn.commit()
            for ch, msg in gate_notices:
                post_chat_message(ch, "Flight Control", msg, sender_kind="system")
            for bid, sm, tid, item_id, ctrl, step_gate_cleared in launches:
                ok, err_m = launch_bay_flight(
                    bid,
                    mission=sm,
                    team_id=tid,
                    ollama_url=ollama_url,
                    controller=ctrl,
                    tasklist_item_id=item_id,
                    clear_gate=step_gate_cleared,
                    trigger="tasklist",
                )
                if not ok:
                    with _DB_LOCK, get_db() as conn:
                        conn.execute(
                            "UPDATE tasklist_items SET status = 'pending', notes = ?, updated_at = ? WHERE id = ? AND status = 'in_flight'",
                            (f"Deferred: {err_m[:140]}", utc_now(), item_id),
                        )
                        conn.commit()
        except Exception:
            pass


def _scheduler_loop(ollama_url: str = DEFAULT_OLLAMA_URL) -> None:
    """Built-in pure-stdlib Flight Scheduler (interval / daily / one-shot) with change-detection stand-down gate."""
    while True:
        time.sleep(20.0)
        if _GLOBAL_HOLD.is_set():
            continue
        try:
            now_utc = datetime.now(timezone.utc)
            now_local = datetime.now()
            now_iso = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
            today_local = now_local.strftime("%Y-%m-%d")
            hhmm_local = now_local.strftime("%H:%M")

            due_jobs: list[dict[str, Any]] = []
            with _DB_LOCK, get_db() as conn:
                scheds = [dict(r) for r in conn.execute("SELECT * FROM schedules WHERE enabled = 1 ORDER BY id ASC").fetchall()]
            for s in scheds:
                st = (s.get("schedule_type") or "interval").lower()
                last_run = s.get("last_run_at") or ""
                is_due = False
                if st == "interval":
                    mins = max(5, int(s.get("interval_min") or 120))
                    if not last_run:
                        is_due = False  # Don't fire immediately on creation; wait 1 interval or manual trigger
                        with _DB_LOCK, get_db() as conn:
                            conn.execute("UPDATE schedules SET last_run_at = ?, last_status = 'ARMED' WHERE id = ?", (now_iso, s["id"]))
                            conn.commit()
                    else:
                        try:
                            prev_dt = datetime.strptime(last_run[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
                            if (now_utc - prev_dt).total_seconds() >= mins * 60:
                                is_due = True
                        except Exception:
                            pass
                elif st == "daily":
                    target_hhmm = (s.get("daily_hhmm") or "06:00").strip()
                    already_today = last_run.startswith(today_local)
                    if hhmm_local == target_hhmm and not already_today:
                        is_due = True
                elif st == "once":
                    target_at = (s.get("once_at") or "").strip().replace("T", " ")[:16]
                    now_local_min = now_local.strftime("%Y-%m-%d %H:%M")
                    if target_at and now_local_min >= target_at and not last_run:
                        is_due = True
                if is_due:
                    due_jobs.append(s)

            for job in due_jobs:
                tid = job["team_id"]
                disable_after = (job.get("schedule_type") == "once")
                if job.get("skip_if_unchanged"):
                    new_n = _check_and_record_new_wire_urls(tid)
                    if new_n == 0:
                        with _DB_LOCK, get_db() as conn:
                            conn.execute(
                                "UPDATE schedules SET last_run_at = ?, last_status = ?, enabled = ? WHERE id = ?",
                                (today_local + "T" + hhmm_local if job["schedule_type"] == "daily" else now_iso, "STOOD_DOWN (nothing new)", 0 if disable_after else 1, job["id"]),
                            )
                            conn.commit()
                        post_chat_message(
                            tid,
                            "Flight Scheduler",
                            f"🕒 Scheduled sweep **{job['label']}**: 0 new stories on the wire — standing down to save GPU!",
                            sender_kind="system",
                        )
                        continue
                ok, msg = launch_team_cycle(tid, brief=job.get("brief") or "", ollama_url=ollama_url)
                with _DB_LOCK, get_db() as conn:
                    conn.execute(
                        "UPDATE schedules SET last_run_at = ?, last_status = ?, enabled = ? WHERE id = ?",
                        (today_local + "T" + hhmm_local if job["schedule_type"] == "daily" else now_iso, f"{'LAUNCHED' if ok else 'SKIPPED'}: {msg[:80]}", 0 if disable_after else 1, job["id"]),
                    )
                    conn.commit()
                post_chat_message(tid, "Flight Scheduler", f"🕒 Fired schedule **{job['label']}** → {msg}", sender_kind="system")
        except Exception:
            pass


# ─────────────────────────────────────────────────────────────────────────────
# LIVE TRANSCRIPT TAILER + MARKDOWN DRAFT READER
# ─────────────────────────────────────────────────────────────────────────────

def tail_transcript(conv_id: str, limit: int = 25) -> dict[str, Any]:
    if not conv_id:
        return {"conv_id": "", "exists": False, "events": []}
    target_dir = None
    if BRAIN_DIR.exists():
        exact = BRAIN_DIR / conv_id
        if exact.is_dir():
            target_dir = exact
        else:
            for child in BRAIN_DIR.iterdir():
                if child.is_dir() and child.name.startswith(conv_id):
                    target_dir = child
                    break
    if not target_dir:
        return {"conv_id": conv_id, "exists": False, "events": []}
    tp = target_dir / ".system_generated" / "logs" / "transcript.jsonl"
    if not tp.exists():
        return {"conv_id": target_dir.name, "exists": False, "events": []}

    rows = []
    for line in tp.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue

    tail = rows[-limit:]
    events = []
    for r in tail:
        events.append(
            {
                "step_index": r.get("step_index"),
                "type": r.get("type", ""),
                "created_at": r.get("created_at", ""),
                "model": r.get("model", ""),
                "tool_calls": [tc.get("name", "") for tc in (r.get("tool_calls") or []) if isinstance(tc, dict)],
                "thinking": (r.get("thinking") or "").strip()[:320],
                "content": (r.get("content") or "").strip()[:600],
                "error": (r.get("error") or "").strip()[:300],
            }
        )
    return {
        "conv_id": target_dir.name,
        "exists": True,
        "total_steps": len(rows),
        "events": list(reversed(events)),
    }


def _parse_draft_meta(path: Path, text: str | None = None) -> dict[str, Any]:
    raw = text if text is not None else path.read_text(encoding="utf-8", errors="replace")[:1500]
    author = ""
    bay_id = ""
    generated_at = ""
    m_gen = re.search(r"<!--\s*Generated by\s+([^\s]+)\s+via\s+Proto-Memport\s*\(([^)]+)\)\s*-->", raw)
    if m_gen:
        author = m_gen.group(1).strip()
        generated_at = m_gen.group(2).strip()
        bay_id = author.split("/", 1)[1] if "/" in author else author
    title = path.stem
    for line in raw.splitlines():
        s = line.strip()
        if s.startswith("# "):
            title = s[2:].strip()
            break
    st = path.stat()
    local_dt = datetime.fromtimestamp(st.st_mtime)
    return {
        "title": title,
        "author": author,
        "bay_id": bay_id,
        "generated_at": generated_at or datetime.fromtimestamp(st.st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "date_day": local_dt.strftime("%Y-%m-%d"),
        "local_time": local_dt.strftime("%Y-%m-%d %I:%M %p"),
        "is_post": path.parent == DRAFTS_DIR,
    }


def get_draft_meta_map() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    try:
        with _DB_LOCK, get_db() as conn:
            for r in conn.execute("SELECT * FROM draft_meta").fetchall():
                out[r["rel_path"]] = dict(r)
    except Exception:
        pass
    return out


def set_draft_editorial_status(rel_path: str, status: str, notes: str = "") -> dict[str, Any]:
    st = (status or "draft").strip().lower()
    if st not in DRAFT_STATUSES:
        raise ValueError(f"Invalid editorial status '{st}'. Choose from: {', '.join(DRAFT_STATUSES)}")
    clean_rel = rel_path.replace("\\", "/").lstrip("/")
    info = read_draft_file(clean_rel)
    if not info:
        raise ValueError(f"Draft not found: {rel_path}")
    now = utc_now()
    final_rel = ""
    if st in ("final", "published"):
        final_dir = DRAFTS_DIR / "final"
        final_dir.mkdir(parents=True, exist_ok=True)
        src_name = Path(info["rel_path"]).name
        dest_md = final_dir / src_name
        safe_md, _ = _guard_redact(info.get("markdown") or "")
        dest_md.write_text(safe_md, encoding="utf-8")
        final_rel = _rel_draft_path(dest_md)
        if MD_TO_EMAIL and MD_TO_EMAIL.exists():
            try:
                subprocess.run(
                    [sys.executable, str(MD_TO_EMAIL), str(dest_md)],
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=15,
                )
            except Exception:
                pass
    with _DB_LOCK, get_db() as conn:
        existing = conn.execute("SELECT final_path FROM draft_meta WHERE rel_path = ?", (info["rel_path"],)).fetchone()
        keep_final = final_rel or (existing["final_path"] if existing else "")
        conn.execute(
            """
            INSERT INTO draft_meta (rel_path, status, notes, final_path, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(rel_path)
            DO UPDATE SET status = excluded.status,
                          notes = CASE WHEN excluded.notes != '' THEN excluded.notes ELSE draft_meta.notes END,
                          final_path = excluded.final_path,
                          updated_at = excluded.updated_at
            """,
            (info["rel_path"], st, (notes or "").strip()[:400], keep_final, now),
        )
        conn.commit()
    return {"ok": True, "rel_path": info["rel_path"], "status": st, "final_path": keep_final, "updated_at": now}


def export_chat_markdown(channel: str, *, include_archived: bool = False) -> dict[str, Any]:
    chan = (channel or "ai-newsroom").strip() or "ai-newsroom"
    with _DB_LOCK, get_db() as conn:
        if include_archived:
            rows = [dict(r) for r in conn.execute("SELECT * FROM chat_messages WHERE channel = ? ORDER BY id ASC", (chan,)).fetchall()]
        else:
            rows = [dict(r) for r in conn.execute("SELECT * FROM chat_messages WHERE channel = ? AND archived = 0 ORDER BY id ASC", (chan,)).fetchall()]
    arch_dir = DRAFTS_DIR / "chat-archives"
    arch_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    safe_c = re.sub(r"[^a-zA-Z0-9._-]+", "-", chan).strip("-") or "chat"
    fname = f"chat-{safe_c}-{stamp}.md"
    lines = [
        f"# Memport Chat Archive — #{chan}",
        f"*Exported: {utc_now()} · Messages: {len(rows)}*",
        "",
        "---",
        "",
    ]
    for r in rows:
        mdl = f" (`{r['model']}`)" if r.get("model") else ""
        ref = f" · ref `{r['ref']}`" if r.get("ref") else ""
        lines.append(f"### {r['sender']}{mdl} — `{r['created_at']}`{ref}")
        lines.append("")
        safe_txt, _ = _guard_redact(str(r.get("text") or ""))
        lines.append(safe_txt)
        lines.append("")
    md_out = "\n".join(lines)
    out_path = arch_dir / fname
    out_path.write_text(md_out, encoding="utf-8")
    rel = _rel_draft_path(out_path)
    return {"ok": True, "channel": chan, "count": len(rows), "filename": fname, "rel_path": rel, "markdown": md_out}


def list_draft_files() -> list[dict[str, Any]]:
    DRAFTS_DIR.mkdir(parents=True, exist_ok=True)
    bay_to_team: dict[str, str] = {}
    meta_map = get_draft_meta_map()
    try:
        with _DB_LOCK, get_db() as conn:
            for r in conn.execute("SELECT bay_id, team_id FROM bays").fetchall():
                bay_to_team[r["bay_id"]] = r["team_id"] or ""
    except Exception:
        pass
    files: list[Path] = []
    files.extend(sorted(DRAFTS_DIR.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True))
    for doc_name in sorted(ALLOWED_SHARED_DOCS):
        dp = HERE / doc_name
        if dp.exists() and dp.is_file() and dp not in files:
            files.append(dp)
    out = []
    for p in files[:45]:
        st = p.stat()
        rel = _rel_draft_path(p)
        meta = _parse_draft_meta(p)
        bid = meta["bay_id"]
        tid = bay_to_team.get(bid, "")
        if not tid and meta["is_post"]:
            if p.name.startswith("newsroom-"):
                tid = "ai-newsroom"
            elif p.name.startswith("polymath-"):
                tid = "polymath-lab"
        dm = meta_map.get(rel) or {}
        ed_status = dm.get("status") or "draft"
        out.append(
            {
                "name": p.name,
                "rel_path": rel,
                "title": meta["title"],
                "author": meta["author"],
                "bay_id": bid,
                "team_id": tid,
                "generated_at": meta["generated_at"],
                "date_day": meta["date_day"],
                "local_time": meta["local_time"],
                "is_post": meta["is_post"],
                "editorial_status": ed_status,
                "editorial_notes": dm.get("notes") or "",
                "final_path": dm.get("final_path") or "",
                "size_kb": round(st.st_size / 1024.0, 1),
                "mtime": datetime.fromtimestamp(st.st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "has_email_html": p.with_suffix(".email.html").exists(),
            }
        )
    return out


def _rel_draft_path(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(TESTBED_DIR.resolve())).replace("\\", "/")
    except ValueError:
        pass
    try:
        return "drafts/" + str(p.resolve().relative_to(DRAFTS_DIR.resolve())).replace("\\", "/")
    except ValueError:
        pass
    try:
        return str(p.resolve().relative_to(HERE.resolve())).replace("\\", "/")
    except ValueError:
        return p.name


def _resolve_draft_path(rel_path: str, *, writable_only: bool = False) -> Path | None:
    """Strictly confine draft reads/writes to Markdown (.md) files inside DRAFTS_DIR (plus explicit ALLOWED_SHARED_DOCS for read-only)."""
    clean = (rel_path or "").replace("\\", "/").lstrip("/")
    if not clean or ".." in clean or "\x00" in clean:
        return None
    parts = [seg for seg in clean.split("/") if seg]
    # Unconditionally reject dotfiles or hidden path segments (.env, .git, .env.local, etc.)
    if not parts or any(seg.startswith(".") for seg in parts):
        return None
    stripped = clean[len("memport-proto/"):] if clean.startswith("memport-proto/") else clean
    stripped_drafts = stripped[len("drafts/"):] if stripped.startswith("drafts/") else stripped

    # 1. Primary path: strictly inside DRAFTS_DIR and strictly .md
    cand_draft = (DRAFTS_DIR / stripped_drafts).resolve()
    try:
        cand_draft.relative_to(DRAFTS_DIR.resolve())
        if cand_draft.exists() and cand_draft.is_file() and cand_draft.suffix.lower() == ".md":
            return cand_draft
    except ValueError:
        pass

    if writable_only:
        return None

    # 2. Read-only fallback: ONLY explicit allowlisted shared Markdown docs inside HERE
    if stripped in ALLOWED_SHARED_DOCS:
        cand_doc = (HERE / stripped).resolve()
        try:
            cand_doc.relative_to(HERE.resolve())
            if cand_doc.exists() and cand_doc.is_file() and cand_doc.suffix.lower() == ".md":
                return cand_doc
        except ValueError:
            pass
    return None


def _is_editable_draft(full: Path) -> bool:
    if full.suffix.lower() != ".md":
        return False
    try:
        full.resolve().relative_to(DRAFTS_DIR.resolve())
        return True
    except ValueError:
        return False


def read_draft_file(rel_path: str) -> dict[str, Any] | None:
    clean = rel_path.replace("\\", "/").lstrip("/")
    full = _resolve_draft_path(clean, writable_only=False)
    if not full:
        return None
    text = full.read_text(encoding="utf-8", errors="replace")
    meta = _parse_draft_meta(full, text)
    dm = get_draft_meta_map().get(clean) or {}
    return {
        "name": full.name,
        "rel_path": clean,
        "title": meta["title"],
        "author": meta["author"],
        "generated_at": meta["generated_at"],
        "date_day": meta["date_day"],
        "local_time": meta["local_time"],
        "is_post": meta["is_post"],
        "editable": _is_editable_draft(full),
        "editorial_status": dm.get("status") or "draft",
        "editorial_notes": dm.get("notes") or "",
        "final_path": dm.get("final_path") or "",
        "has_email_html": full.with_suffix(".email.html").exists(),
        "markdown": text,
        "html": render_simple_markdown(text),
    }


def save_draft_file(rel_path: str, markdown: str) -> dict[str, Any]:
    clean = (rel_path or "").replace("\\", "/").lstrip("/")
    full = _resolve_draft_path(clean, writable_only=True)
    if not full:
        raise ValueError("Only existing Markdown (.md) files inside drafts/ can be saved here.")
    safe_md, red_summary = _guard_redact(markdown or "")
    full.write_text(safe_md, encoding="utf-8")
    if MD_TO_EMAIL and MD_TO_EMAIL.exists():
        try:
            subprocess.run(
                [sys.executable, str(MD_TO_EMAIL), str(full)],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
            )
        except Exception:
            pass
    dm = get_draft_meta_map().get(clean) or {}
    ed_status = dm.get("status") or "draft"
    final_synced = ""
    if ed_status in ("final", "published"):
        final_dir = DRAFTS_DIR / "final"
        final_dir.mkdir(parents=True, exist_ok=True)
        dest_md = final_dir / full.name
        dest_md.write_text(safe_md, encoding="utf-8")
        final_synced = _rel_draft_path(dest_md)
        if MD_TO_EMAIL and MD_TO_EMAIL.exists():
            try:
                subprocess.run(
                    [sys.executable, str(MD_TO_EMAIL), str(dest_md)],
                    check=False,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=15,
                )
            except Exception:
                pass
    words = len(re.findall(r"\S+", safe_md))
    return {
        "ok": True,
        "rel_path": clean,
        "word_count": words,
        "redacted_summary": red_summary,
        "final_synced": final_synced,
        "has_email_html": full.with_suffix(".email.html").exists(),
        "markdown": safe_md,
        "html": render_simple_markdown(safe_md),
        "updated_at": utc_now(),
    }


def detect_local_editors() -> list[dict[str, Any]]:
    def _first_existing(cands: list[str]) -> str:
        for c in cands:
            if not c:
                continue
            p = Path(os.path.expandvars(c))
            if p.is_file():
                return str(p)
        return ""

    npp_path = _first_existing([
        shutil.which("notepad++") or "",
        r"C:\Program Files\Notepad++\notepad++.exe",
        r"C:\Program Files (x86)\Notepad++\notepad++.exe",
    ])
    vscode_path = _first_existing([
        shutil.which("code") or "",
        r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe",
        r"C:\Program Files\Microsoft VS Code\Code.exe",
    ])
    out: list[dict[str, Any]] = [
        {
            "id": "system",
            "label": "System Default (.md app)",
            "path": "",
            "available": True,
            "hint": "Opens with your OS default application for Markdown files",
        },
        {
            "id": "notepad++",
            "label": "Notepad++",
            "path": npp_path,
            "available": bool(npp_path),
            "hint": npp_path or "Not found in default Program Files directories",
        },
        {
            "id": "vscode",
            "label": "VS Code",
            "path": vscode_path,
            "available": bool(vscode_path),
            "hint": vscode_path or "Not found on PATH or default install folder",
        },
    ]
    if os.name == "nt":
        np_exe = _first_existing([shutil.which("notepad.exe") or "", r"C:\Windows\System32\notepad.exe"])
        out.append({
            "id": "notepad",
            "label": "Windows Notepad",
            "path": np_exe,
            "available": bool(np_exe),
            "hint": np_exe or "Built-in Windows text editor",
        })
    return out


def get_editor_settings() -> dict[str, Any]:
    mode = ""
    try:
        with _DB_LOCK, get_db() as conn:
            row = conn.execute("SELECT v FROM kv_settings WHERE k = 'draft_editor_mode'").fetchone()
            if row:
                raw_m = (row["v"] or "").strip().lower()
                mode = raw_m if raw_m in ALLOWED_EXTERNAL_EDITORS else ""
    except Exception:
        pass
    return {
        "mode": mode,
        "editors": detect_local_editors(),
    }


def save_editor_settings(mode: str) -> dict[str, Any]:
    clean_mode = (mode or "").strip().lower()
    if clean_mode and clean_mode not in ALLOWED_EXTERNAL_EDITORS:
        raise ValueError(f"Unsupported editor '{clean_mode}'. Allowed server-side editors: {', '.join(sorted(ALLOWED_EXTERNAL_EDITORS))}.")
    now = utc_now()
    with _DB_LOCK, get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO kv_settings (k, v, updated_at) VALUES ('draft_editor_mode', ?, ?)",
            (clean_mode, now),
        )
        conn.commit()
    return {"ok": True, **get_editor_settings()}


def open_draft_external(
    rel_path: str,
    *,
    mode: str = "",
    remember: bool = False,
) -> dict[str, Any]:
    clean = (rel_path or "").replace("\\", "/").lstrip("/")
    full = _resolve_draft_path(clean, writable_only=False)
    if not full or full.suffix.lower() != ".md":
        raise ValueError("Markdown draft not found.")
    cfg = get_editor_settings()
    eff_mode = (mode or "").strip().lower() or cfg["mode"]
    if not eff_mode:
        return {"ok": False, "needs_choice": True, "rel_path": clean, **cfg}
    if eff_mode not in ALLOWED_EXTERNAL_EDITORS:
        raise ValueError(f"Editor '{eff_mode}' is not on the server-side allowlist ({', '.join(sorted(ALLOWED_EXTERNAL_EDITORS))}).")
    editors_by_id = {e["id"]: e for e in cfg["editors"]}
    if eff_mode == "system":
        if os.name == "nt":
            os.startfile(str(full))
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(full)], close_fds=True)
        else:
            subprocess.Popen(["xdg-open", str(full)], close_fds=True)
        chosen_label = "System Default"
    elif eff_mode in editors_by_id:
        ed = editors_by_id[eff_mode]
        exe = ed.get("path") or ""
        if not exe or not Path(exe).is_file():
            raise ValueError(f"{ed['label']} was not found on this machine. Please pick another editor.")
        subprocess.Popen([exe, str(full)], close_fds=True)
        chosen_label = ed["label"]
    else:
        raise ValueError(f"Unknown editor mode: {eff_mode}")
    if remember:
        save_editor_settings(eff_mode)
    return {
        "ok": True,
        "rel_path": clean,
        "mode": eff_mode,
        "editor_label": chosen_label,
        "file_path": str(full),
    }


def build_rss_feed_xml(team_id: str = "ai-newsroom", base_url: str = "http://127.0.0.1:8350") -> str:
    """Broadcast completed Newsroom drafts as a valid RSS 2.0 XML feed."""
    DRAFTS_DIR.mkdir(parents=True, exist_ok=True)
    masthead = ""
    try:
        with _DB_LOCK, get_db() as conn:
            trow = conn.execute("SELECT masthead, label FROM teams WHERE team_id = ?", (team_id,)).fetchone()
            if trow:
                masthead = (trow["masthead"] or "").strip() or f"Memport Broadcast · {trow['label']}"
    except Exception:
        pass
    posts = sorted(DRAFTS_DIR.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)[:20]
    rss = ET.Element("rss", version="2.0")
    ch = ET.SubElement(rss, "channel")
    ET.SubElement(ch, "title").text = masthead or f"Memport Broadcast · {team_id}"
    ET.SubElement(ch, "link").text = base_url
    ET.SubElement(ch, "description").text = "Live AI Newsroom articles generated by Memport local pilots over Membot persistent cartridges."
    ET.SubElement(ch, "lastBuildDate").text = format_datetime(datetime.now(timezone.utc))
    for p in posts:
        text = p.read_text(encoding="utf-8", errors="replace")
        meta = _parse_draft_meta(p, text)
        rel = str(p.relative_to(TESTBED_DIR)).replace("\\", "/")
        item = ET.SubElement(ch, "item")
        ET.SubElement(item, "title").text = meta["title"]
        ET.SubElement(item, "link").text = f"{base_url}/api/drafts?path={urllib.parse.quote(rel)}"
        ET.SubElement(item, "guid").text = f"memport:{rel}"
        if meta["author"]:
            ET.SubElement(item, "author").text = meta["author"]
        pub_dt = datetime.fromtimestamp(p.stat().st_mtime, timezone.utc)
        ET.SubElement(item, "pubDate").text = format_datetime(pub_dt)
        ET.SubElement(item, "description").text = render_simple_markdown(text)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(rss, encoding="unicode")


_SAFE_HTML_TAGS: frozenset[str] = frozenset({
    "p", "br", "hr", "h1", "h2", "h3", "h4", "h5", "h6",
    "strong", "b", "em", "i", "u", "s", "del", "ins",
    "code", "pre", "blockquote", "ul", "ol", "li",
    "table", "thead", "tbody", "tfoot", "tr", "th", "td",
    "a", "img", "span", "div", "sup", "sub", "dl", "dt", "dd",
})
_VOID_HTML_TAGS: frozenset[str] = frozenset({"br", "hr", "img"})
_DROP_CONTENT_HTML_TAGS: frozenset[str] = frozenset({
    "script", "style", "iframe", "object", "embed", "svg", "math",
    "template", "noscript", "form", "textarea", "title", "head",
})


def _is_safe_href(val: str) -> str:
    s = re.sub(r"[\x00-\x20\x7f]+", "", (val or "")).strip()
    low = s.lower()
    if low.startswith("https://") or low.startswith("http://"):
        return s
    return ""


def _is_safe_img_src(val: str) -> str:
    """Only allow local Memport /drafts/ images (blocks arbitrary https: image beacons from LLM/RSS drafts)."""
    s = re.sub(r"[\x00-\x20\x7f]+", "", (val or "")).strip()
    if s.startswith("/drafts/") and ".." not in s and "\\" not in s:
        return s
    return ""


class _SafeMarkdownHTMLSanitizer(HTMLParser):
    """Strict allowlist HTML sanitizer blocking stored XSS from LLM/RSS/web-derived Markdown drafts."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._drop_stack: list[str] = []
        self._open_stack: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = (tag or "").lower()
        if t in _DROP_CONTENT_HTML_TAGS:
            self._drop_stack.append(t)
            return
        if self._drop_stack or t not in _SAFE_HTML_TAGS:
            return
        attr_map = {(k or "").lower(): (v or "") for k, v in attrs if k}
        clean_attrs: list[str] = []
        if t == "a":
            href = _is_safe_href(attr_map.get("href", ""))
            if href:
                clean_attrs.append(f'href="{html.escape(href, quote=True)}"')
                clean_attrs.append('target="_blank"')
                clean_attrs.append('rel="noopener noreferrer"')
            title = attr_map.get("title", "").strip()
            if title:
                clean_attrs.append(f'title="{html.escape(title[:200], quote=True)}"')
        elif t == "img":
            src = _is_safe_img_src(attr_map.get("src", ""))
            if not src:
                return
            clean_attrs.append(f'src="{html.escape(src, quote=True)}"')
            alt = attr_map.get("alt", "").strip()
            clean_attrs.append(f'alt="{html.escape(alt[:300], quote=True)}"')
            title = attr_map.get("title", "").strip()
            if title:
                clean_attrs.append(f'title="{html.escape(title[:200], quote=True)}"')
        elif t in ("th", "td"):
            for span_k in ("colspan", "rowspan"):
                sv = attr_map.get(span_k, "").strip()
                if sv.isdigit() and 1 <= int(sv) <= 20:
                    clean_attrs.append(f'{span_k}="{sv}"')
            align = attr_map.get("align", "").strip().lower()
            if align in ("left", "center", "right"):
                clean_attrs.append(f'align="{align}"')

        attr_str = (" " + " ".join(clean_attrs)) if clean_attrs else ""
        if t in _VOID_HTML_TAGS:
            self.parts.append(f"<{t}{attr_str} />")
        else:
            self._open_stack.append(t)
            self.parts.append(f"<{t}{attr_str}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = (tag or "").lower()
        if t in _DROP_CONTENT_HTML_TAGS:
            return
        self.handle_starttag(tag, attrs)
        if t not in _VOID_HTML_TAGS and self._open_stack and self._open_stack[-1] == t:
            self._open_stack.pop()
            self.parts.append(f"</{t}>")

    def handle_endtag(self, tag: str) -> None:
        t = (tag or "").lower()
        if self._drop_stack:
            if t == self._drop_stack[-1]:
                self._drop_stack.pop()
            elif t in self._drop_stack:
                while self._drop_stack and self._drop_stack[-1] != t:
                    self._drop_stack.pop()
                if self._drop_stack:
                    self._drop_stack.pop()
            return
        if t not in _SAFE_HTML_TAGS or t in _VOID_HTML_TAGS:
            return
        if t in self._open_stack:
            while self._open_stack:
                top = self._open_stack.pop()
                self.parts.append(f"</{top}>")
                if top == t:
                    break

    def handle_data(self, data: str) -> None:
        if self._drop_stack:
            return
        self.parts.append(html.escape(data, quote=False))

    def handle_comment(self, data: str) -> None:
        return

    def get_html(self) -> str:
        while self._open_stack:
            self.parts.append(f"</{self._open_stack.pop()}>")
        return "".join(self.parts)


def sanitize_rendered_html(raw_html: str) -> str:
    parser = _SafeMarkdownHTMLSanitizer()
    parser.feed(raw_html or "")
    parser.close()
    return parser.get_html()


def render_simple_markdown(md: str) -> str:
    try:
        import markdown as md_lib  # type: ignore

        raw_html = md_lib.markdown(md, extensions=["tables", "fenced_code", "sane_lists"])
        return sanitize_rendered_html(raw_html)
    except ImportError:
        return f"<pre>{html.escape(md)}</pre>"


# ─────────────────────────────────────────────────────────────────────────────
# TEAM HANGARS (WHOLE-TEAM PARK / ROLL OUT / ATOMIC SWAP — v0.6.5)
# ─────────────────────────────────────────────────────────────────────────────

MAX_WORKER_BAYS = 10


def _next_open_slots(conn: sqlite3.Connection, count: int) -> list[int]:
    used = {
        int(r[0])
        for r in conn.execute("SELECT slot FROM bays WHERE is_tower = 0").fetchall()
        if r[0] is not None
    }
    slots = [s for s in range(1, MAX_WORKER_BAYS + 1) if s not in used]
    nxt = max(used, default=MAX_WORKER_BAYS) + 1
    while len(slots) < count:
        slots.append(nxt)
        nxt += 1
    return slots[:count]


def _blueprint_pilot_lookup() -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for bp in MISSION_BLUEPRINTS:
        for p in bp.get("pilots") or []:
            out[p["bay_id"]] = p
    return out


def _team_stage_order(team_row: dict[str, Any]) -> list[str]:
    try:
        stages = json.loads(team_row.get("stage_order_json") or "[]")
        if isinstance(stages, list):
            return [str(x).strip() for x in stages if str(x).strip()]
    except Exception:
        pass
    return []


def _park_team_in_conn(conn: sqlite3.Connection, team_id: str, now: str) -> tuple[bool, str, dict[str, Any]]:
    trow = conn.execute("SELECT * FROM teams WHERE team_id = ?", (team_id,)).fetchone()
    if not trow:
        return False, f"Team '{team_id}' not found.", {}
    t = dict(trow)
    if int(t.get("parked") or 0):
        return False, f"Team '{t['label']}' is already parked in the Team Hangar.", {}
    if t.get("status") in ("RUNNING", "HOLDING"):
        return False, f"Cannot park '{t['label']}' while status is {t['status']} — Stop or finish the active pass first.", {}
    locked_by = (t.get("locked_by") or "").strip()
    if locked_by:
        return False, f"Cannot park '{t['label']}' while task-locked by '{locked_by}' — click ✓ Ack & Release first.", {}

    stages = _team_stage_order(t)
    member_rows = [
        dict(r)
        for r in conn.execute(
            "SELECT * FROM bays WHERE is_tower = 0 AND team_id = ? ORDER BY slot ASC, bay_id ASC",
            (team_id,),
        ).fetchall()
    ]
    member_map = {m["bay_id"]: m for m in member_rows}
    # Also capture any stage_order bay still sitting on tarmac
    for pid in stages:
        if pid not in member_map:
            r = conn.execute("SELECT * FROM bays WHERE is_tower = 0 AND bay_id = ?", (pid,)).fetchone()
            if r:
                member_map[pid] = dict(r)

    flying = [b["bay_id"] for b in member_map.values() if b.get("status") == "IN_FLIGHT"]
    if flying:
        return False, f"Cannot park '{t['label']}' while bay(s) {', '.join(flying)} are IN_FLIGHT.", {}

    ordered_ids = [pid for pid in stages if pid in member_map] + [
        bid for bid in member_map.keys() if bid not in stages
    ]
    if not ordered_ids and not stages:
        return False, f"Team '{t['label']}' has no bays to park.", {}

    # Preserve canonical stage order if team had active members beyond stage_order_json
    final_stages = stages if stages else ordered_ids
    for bid in ordered_ids:
        b = member_map[bid]
        mdl = b.get("model") or DEFAULT_MODEL
        conn.execute(
            """
            INSERT OR REPLACE INTO hangar
              (pilot_id, label, role, capabilities, cart_id, model, aircraft_class,
               fuel_preset, num_predict, tools_json, description, created_at, hold_gate, auto_claim)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                b["bay_id"],
                b["label"],
                b["role"],
                b.get("capabilities", "general"),
                b["cart_id"],
                mdl,
                classify_aircraft(mdl)["badge"],
                b.get("fuel_preset", "standard"),
                int(b.get("num_predict") or 1536),
                b.get("tools_json") or "[]",
                f"Parked with team '{team_id}' (cart {b['cart_id']} preserved).",
                now,
                int(b.get("hold_gate") or 0),
                int(b.get("auto_claim") or 0),
            ),
        )
        conn.execute("DELETE FROM bays WHERE bay_id = ? AND is_tower = 0", (bid,))

    conn.execute(
        """
        UPDATE teams
        SET parked = 1, status = 'PARKED', stage_order_json = ?,
            active_cycle_id = '', pending_bay_id = '', updated_at = ?
        WHERE team_id = ?
        """,
        (json.dumps(final_stages), now, team_id),
    )
    msg = f"🏠 Parked team '{t['label']}' in Team Hangar ({len(ordered_ids)} tarmac bay(s) freed; carts & rules preserved)."
    return True, msg, {"team_id": team_id, "label": t["label"], "parked_bays": ordered_ids}


def _validate_swap_out_teams_in_conn(
    conn: sqlite3.Connection,
    swap_out_team_ids: list[str],
    incoming_team_id: str,
    incoming_pilot_ids: set[str],
) -> tuple[bool, str, list[dict[str, Any]], int]:
    """Validate every requested swap-out team and count unique tarmac bays they will free."""
    seen: set[str] = set()
    swap_teams: list[dict[str, Any]] = []
    freed_bays: set[str] = set()
    for raw_sid in swap_out_team_ids:
        sid = str(raw_sid or "").strip()
        if not sid or sid == incoming_team_id or sid in seen:
            continue
        seen.add(sid)
        srow = conn.execute("SELECT * FROM teams WHERE team_id = ?", (sid,)).fetchone()
        if not srow:
            return False, f"Swap-out team '{sid}' not found.", [], 0
        st = dict(srow)
        if int(st.get("parked") or 0):
            return False, f"Swap-out team '{st['label']}' is already parked in the Team Hangar.", [], 0
        if st.get("status") in ("RUNNING", "HOLDING"):
            return False, f"Cannot swap out '{st['label']}' while it is {st['status']}.", [], 0
        if (st.get("locked_by") or "").strip():
            return False, f"Cannot swap out '{st['label']}' while task-locked by '{st['locked_by']}' — Ack & Release first.", [], 0
        s_members = [
            dict(r)
            for r in conn.execute("SELECT bay_id, status FROM bays WHERE is_tower = 0 AND team_id = ?", (sid,)).fetchall()
        ]
        flying = [m["bay_id"] for m in s_members if m.get("status") == "IN_FLIGHT"]
        if flying:
            return False, f"Cannot swap out '{st['label']}' while {', '.join(flying)} are IN_FLIGHT.", [], 0
        for m in s_members:
            if m["bay_id"] not in incoming_pilot_ids:
                freed_bays.add(m["bay_id"])
        swap_teams.append(st)
    return True, "", swap_teams, len(freed_bays)


def _rollout_team_in_conn(
    conn: sqlite3.Connection,
    team_id: str,
    swap_out_team_ids: list[str],
    installed_models: list[str],
    now: str,
) -> tuple[bool, str, dict[str, Any]]:
    trow = conn.execute("SELECT * FROM teams WHERE team_id = ?", (team_id,)).fetchone()
    if not trow:
        return False, f"Team '{team_id}' not found.", {}
    t = dict(trow)
    stages = _team_stage_order(t)
    if not stages:
        return False, f"Team '{t['label']}' has no recorded stage pilots to roll out.", {}

    active_bays = {
        r[0]
        for r in conn.execute("SELECT bay_id FROM bays WHERE is_tower = 0").fetchall()
    }
    needed_new = [pid for pid in stages if pid not in active_bays]
    cur_count = len(active_bays)
    free_now = max(0, MAX_WORKER_BAYS - cur_count)

    ok_sw, err_sw, swap_teams, freed_by_swaps = _validate_swap_out_teams_in_conn(
        conn, swap_out_team_ids, team_id, set(stages)
    )
    if not ok_sw:
        return False, err_sw, {}

    free_after = free_now + freed_by_swaps
    if free_after < len(needed_new):
        deficit = len(needed_new) - free_after
        if swap_teams:
            sw_names = ", ".join(st["label"] for st in swap_teams)
            return (
                False,
                f"Won't fit: '{t['label']}' needs {len(needed_new)} tarmac bay(s), and parking [{sw_names}] only frees {freed_by_swaps} ({free_after}/{len(needed_new)} available). Park {deficit} more bay(s) or pick another idle team.",
                {"needed": len(needed_new), "free_after": free_after},
            )
        return (
            False,
            f"Won't fit: '{t['label']}' needs {len(needed_new)} tarmac bay(s), but only {free_now}/{MAX_WORKER_BAYS} free ({cur_count}/{MAX_WORKER_BAYS} used). Pick an idle team to swap out or park {deficit} bay(s) first!",
            {"needed": len(needed_new), "free_now": free_now},
        )

    # Atomic swap: park selected active team(s) first
    parked_summaries: list[dict[str, Any]] = []
    for st in swap_teams:
        ok_p, err_p, info_p = _park_team_in_conn(conn, st["team_id"], now)
        if not ok_p:
            return False, err_p, {}
        parked_summaries.append(info_p)

    # Load all missing pilots for this team from Hangar (or Blueprint fallback)
    bp_pilots = _blueprint_pilot_lookup()
    fallback_m = installed_models[0] if installed_models else DEFAULT_MODEL
    open_slots = _next_open_slots(conn, len(needed_new))
    slot_iter = iter(open_slots)
    loaded_bays: list[str] = []

    for pid in stages:
        if conn.execute("SELECT 1 FROM bays WHERE bay_id = ? AND is_tower = 0", (pid,)).fetchone():
            conn.execute("UPDATE bays SET team_id = ?, updated_at = ? WHERE bay_id = ? AND is_tower = 0", (team_id, now, pid))
            continue
        hrow = conn.execute("SELECT * FROM hangar WHERE pilot_id = ?", (pid,)).fetchone()
        slot = next(slot_iter)
        if hrow:
            h = dict(hrow)
            mdl = h.get("model") or fallback_m
            if not mdl.startswith("cf/") and not mdl.startswith("external/") and installed_models and mdl not in installed_models:
                mdl = fallback_m
            fp, npt = resolve_fuel_tokens(h.get("fuel_preset"), h.get("num_predict"))
            aid = f"{_model_slug(mdl)}/{pid}" if not mdl.startswith("external/") else pid
            hold_g = int(h.get("hold_gate") or 0)
            auto_c = int(h.get("auto_claim") or 0)
            gate_tag = " · 🚦 Hold at Gate ARMED" if hold_g else ""
            conn.execute(
                """
                INSERT INTO bays
                  (bay_id, slot, label, role, capabilities, cart_id, agent_id, model, conv_id,
                   status, ticker, last_thought, auto_claim, runs_count, last_run_sec, hot_json,
                   team_id, is_tower, hold_gate, fuel_preset, num_predict, tools_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', 'READY', ?, '', ?, 0, 0.0, '[]', ?, 0, ?, ?, ?, ?, ?)
                """,
                (
                    pid, slot, h["label"], h["role"], h.get("capabilities") or "general",
                    h["cart_id"], aid, mdl,
                    f"Rolled out from Team Hangar ({mdl}{gate_tag})",
                    auto_c, team_id, hold_g, fp, npt, h.get("tools_json") or "[]", now,
                ),
            )
            loaded_bays.append(pid)
        elif pid in bp_pilots:
            p = bp_pilots[pid]
            mdl = p["model"] if (not installed_models or p["model"] in installed_models) else fallback_m
            fp, npt = resolve_fuel_tokens(p.get("fuel_preset", "standard"), None)
            aid = f"{_model_slug(mdl)}/{pid}"
            hold_g = 1 if p.get("hold_gate") else 0
            auto_c = 1 if p.get("auto_claim") else 0
            gate_tag = " · 🚦 Hold at Gate ARMED" if hold_g else ""
            conn.execute(
                """
                INSERT INTO bays
                  (bay_id, slot, label, role, capabilities, cart_id, agent_id, model, conv_id,
                   status, ticker, last_thought, auto_claim, runs_count, last_run_sec, hot_json,
                   team_id, is_tower, hold_gate, fuel_preset, num_predict, tools_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', 'READY', ?, '', ?, 0, 0.0, '[]', ?, 0, ?, ?, ?, ?, ?)
                """,
                (
                    pid, slot, p["label"], p["role"], f"{p['role']},general",
                    p["cart_id"], aid, mdl,
                    f"Rolled out from Team Hangar ({mdl}{gate_tag})",
                    auto_c, team_id, hold_g, fp, npt, json.dumps(p.get("tools") or []), now,
                ),
            )
            loaded_bays.append(pid)
        else:
            # Minimal safe fallback if a custom pilot was deleted from hangar
            aid = f"{_model_slug(fallback_m)}/{pid}"
            conn.execute(
                """
                INSERT INTO bays
                  (bay_id, slot, label, role, capabilities, cart_id, agent_id, model, conv_id,
                   status, ticker, last_thought, auto_claim, runs_count, last_run_sec, hot_json,
                   team_id, is_tower, hold_gate, fuel_preset, num_predict, tools_json, updated_at)
                VALUES (?, ?, ?, 'generalist', 'general', ?, ?, ?, '', 'READY', ?, '', 0, 0, 0.0, '[]', ?, 0, 0, 'standard', 1536, ?, ?)
                """,
                (
                    pid, slot, pid, f"bay-{pid}", aid, fallback_m,
                    f"Rolled out from Team Hangar ({fallback_m})",
                    team_id, json.dumps(DEFAULT_TOOLS_BY_ROLE["generalist"]), now,
                ),
            )
            loaded_bays.append(pid)

    conn.execute(
        "UPDATE teams SET parked = 0, status = 'IDLE', updated_at = ? WHERE team_id = ?",
        (now, team_id),
    )
    swap_note = (
        f" (swapped out {', '.join(p['label'] for p in parked_summaries)})"
        if parked_summaries
        else ""
    )
    msg = f"🛫 Rolled out '{t['label']}' onto the tarmac ({len(loaded_bays)} bay(s) active){swap_note}!"
    return True, msg, {
        "team_id": team_id,
        "label": t["label"],
        "loaded_bays": loaded_bays,
        "swapped_out": parked_summaries,
    }


# ─────────────────────────────────────────────────────────────────────────────
# STATE SNAPSHOT & HTTP HANDLER
# ─────────────────────────────────────────────────────────────────────────────

def build_state_snapshot(force_membot: bool = False) -> dict[str, Any]:
    pool, membot_err = BRIDGE.get_membox_pool(force=force_membot)
    disk_carts = list_disk_carts()
    models = list_ollama_models()

    with _DB_LOCK, get_db() as conn:
        bay_rows = [dict(r) for r in conn.execute("SELECT * FROM bays ORDER BY is_tower DESC, slot ASC, bay_id ASC").fetchall()]
        team_rows = [dict(r) for r in conn.execute("SELECT * FROM teams ORDER BY team_id ASC").fetchall()]
        feed_rows = [dict(r) for r in conn.execute("SELECT * FROM team_feeds ORDER BY id ASC").fetchall()]
        resource_rows = [dict(r) for r in conn.execute("SELECT * FROM resources ORDER BY id ASC").fetchall()]
        hangar_rows = [dict(r) for r in conn.execute("SELECT * FROM hangar ORDER BY pilot_id ASC").fetchall()]
        schedule_rows = [dict(r) for r in conn.execute("SELECT * FROM schedules ORDER BY id DESC").fetchall()]
        comm_rows = [dict(r) for r in conn.execute("SELECT * FROM comms ORDER BY id DESC LIMIT 80").fetchall()]
        ticket_rows = [dict(r) for r in conn.execute("SELECT * FROM tickets ORDER BY id DESC LIMIT 50").fetchall()]
        hot_rows = [
            dict(r)
            for r in conn.execute("SELECT * FROM hot_stack ORDER BY hits DESC, last_hit_at DESC LIMIT 60").fetchall()
        ]
        log_rows = [
            dict(r)
            for r in conn.execute("SELECT * FROM flight_log ORDER BY id DESC LIMIT 120").fetchall()
        ]

    hot_by_bay: dict[str, list[dict[str, Any]]] = {}
    for h in hot_rows:
        hot_by_bay.setdefault(h["bay_id"], []).append(h)

    logs_by_bay: dict[str, list[dict[str, Any]]] = {}
    for lg in log_rows:
        lst = logs_by_bay.setdefault(lg["bay_id"], [])
        if len(lst) < 8:
            lst.append(lg)

    open_counts: dict[str, int] = {}
    for c in comm_rows:
        if c["status"] == "open":
            open_counts[c["to_agent"]] = open_counts.get(c["to_agent"], 0) + 1

    known_carts: set[str] = set()
    tower_bays: list[dict[str, Any]] = []
    worker_bays: list[dict[str, Any]] = []
    missing_carts: list[dict[str, Any]] = []

    for b in bay_rows:
        cid = b["cart_id"]
        known_carts.add(cid)
        m_info = pool.get(cid)
        d_info = disk_carts.get(cid)
        n_patterns = (
            m_info["n_patterns"]
            if m_info
            else (d_info["manifest_count"] if d_info and d_info.get("manifest_count") is not None else 0)
        )
        try:
            hot_topics = json.loads(b.get("hot_json") or "[]")
        except Exception:
            hot_topics = []
        is_tower = bool(b.get("is_tower", 0))
        is_flying = b["bay_id"] in _ACTIVE_FLIGHTS and _ACTIVE_FLIGHTS[b["bay_id"]].is_alive()
        cues_n = open_counts.get(b["bay_id"], 0) + open_counts.get(b["agent_id"], 0)
        cart_exists = bool(d_info or m_info)
        fp, np_tok = resolve_fuel_tokens(b.get("fuel_preset"), b.get("num_predict"))
        item = {
            "bay_id": b["bay_id"],
            "slot": b["slot"],
            "label": b["label"],
            "role": b["role"],
            "capabilities": b.get("capabilities", "general"),
            "cart_id": cid,
            "agent_id": b["agent_id"],
            "model": b.get("model", DEFAULT_MODEL),
            "conv_id": b["conv_id"],
            "team_id": b.get("team_id", ""),
            "is_tower": is_tower,
            "hold_gate": bool(b.get("hold_gate", 0)),
            "local_only": bool(b.get("local_only", 0)),
            "auto_dispatch": bool(b.get("auto_dispatch", 1)),
            "active_controller": b.get("active_controller", ""),
            "aperture": b.get("aperture", "balanced") or "balanced",
            "fuel_preset": fp,
            "num_predict": np_tok,
            "fuel_capped": _BAY_FUEL_CAPPED.get(b["bay_id"]) if not is_flying else None,
            "aircraft": classify_aircraft(b.get("model", DEFAULT_MODEL)),
            "tools": get_bay_tools(b),
            "status": b["status"],
            "ticker": b["ticker"],
            "last_thought": b.get("last_thought", ""),
            "auto_claim": bool(b.get("auto_claim", 0)),
            "runs_count": int(b.get("runs_count", 0)),
            "last_run_sec": float(b.get("last_run_sec", 0.0)),
            "is_local_pilot": (not is_tower) and (not str(b.get("model", "")).startswith("external/")),
            "is_flying": is_flying,
            "progress": _FLIGHT_PROGRESS.get(b["bay_id"]) if is_flying else None,
            "updated_at": b["updated_at"],
            "cart_exists": cart_exists,
            "cart_mounted": bool(m_info),
            "cart_sealed": bool(d_info.get("sealed")) if d_info else False,
            "cart_sealed_at": (d_info.get("sealed_at") or "") if d_info else "",
            "n_patterns": n_patterns,
            "lock_holder": m_info["lock_holder"] if m_info else "(unmounted)",
            "size_kb": d_info["size_kb"] if d_info else 0.0,
            "open_cues": cues_n,
            "queued_cues": cues_n if is_flying else 0,
            "hot_topics": hot_topics,
            "hot_stack": hot_by_bay.get(b["bay_id"], [])[:6],
            "recent_logs": logs_by_bay.get(b["bay_id"], []),
        }
        if is_tower:
            tower_bays.append(item)
        else:
            worker_bays.append(item)
            if not cart_exists and cid:
                missing_carts.append({"bay_id": b["bay_id"], "label": b["label"], "cart_id": cid, "role": b["role"]})

    db_worker_count = len(worker_bays)
    # Hide carts that belong to parked Hangar pilots or team shared blackboards from passive "Solo / Discovered Carts"
    for hr in hangar_rows:
        hcid = (hr.get("cart_id") or "").strip()
        if hcid:
            known_carts.add(hcid)
    for tr in team_rows:
        sc = (tr.get("shared_cart_id") or "").strip()
        if sc:
            known_carts.add(sc)

    next_slot = max((b["slot"] for b in worker_bays), default=0) + 1
    for cid, d_info in sorted(disk_carts.items()):
        if cid in known_carts or len(worker_bays) >= 10:
            continue
        m_info = pool.get(cid)
        n_patterns = (
            m_info["n_patterns"]
            if m_info
            else (d_info["manifest_count"] if d_info and d_info.get("manifest_count") is not None else 0)
        )
        worker_bays.append(
            {
                "bay_id": cid,
                "slot": next_slot,
                "label": cid,
                "role": (m_info["role"] if m_info and m_info.get("role") else "specialist_cart"),
                "capabilities": "general",
                "cart_id": cid,
                "agent_id": cid,
                "model": "external/antigravity",
                "conv_id": "",
                "team_id": "",
                "is_tower": False,
                "hold_gate": False,
                "fuel_preset": "standard",
                "num_predict": 1536,
                "tools": DEFAULT_TOOLS_BY_ROLE["generalist"],
                "status": "LANDED",
                "ticker": f"Auto-discovered cart ({n_patterns} patterns, {d_info['size_kb']} KB)",
                "last_thought": "",
                "auto_claim": False,
                "runs_count": 0,
                "last_run_sec": 0.0,
                "is_local_pilot": False,
                "is_flying": False,
                "updated_at": d_info["mtime"],
                "cart_exists": True,
                "cart_mounted": bool(m_info),
                "n_patterns": n_patterns,
                "lock_holder": m_info["lock_holder"] if m_info else "(unmounted)",
                "size_kb": d_info["size_kb"],
                "open_cues": open_counts.get(cid, 0),
                "queued_cues": 0,
                "hot_topics": [],
                "hot_stack": hot_by_bay.get(cid, [])[:6],
                "recent_logs": logs_by_bay.get(cid, []),
            }
        )
        next_slot += 1

    feeds_by_team: dict[str, list[dict[str, Any]]] = {}
    for fr in feed_rows:
        feeds_by_team.setdefault(fr["team_id"], []).append(fr)

    active_by_team: dict[str, list[dict[str, Any]]] = {}
    for wb in worker_bays[:db_worker_count]:
        tid_w = wb.get("team_id") or ""
        if tid_w:
            active_by_team.setdefault(tid_w, []).append(wb)

    teams: list[dict[str, Any]] = []
    for t in team_rows:
        try:
            stage_order = json.loads(t.get("stage_order_json") or "[]")
        except Exception:
            stage_order = []
        t_feeds = feeds_by_team.get(t["team_id"], [])
        scid = (t.get("shared_cart_id") or "").strip()
        sm_info = pool.get(scid) if scid else None
        sd_info = disk_carts.get(scid) if scid else None
        s_pat = (
            sm_info["n_patterns"]
            if sm_info
            else (sd_info["manifest_count"] if sd_info and sd_info.get("manifest_count") is not None else 0)
        )
        is_parked = bool(t.get("parked"))
        t_members = active_by_team.get(t["team_id"], [])
        any_flying = any(m.get("status") == "IN_FLIGHT" or m.get("is_flying") for m in t_members)
        t_status = "PARKED" if is_parked else t.get("status", "IDLE")
        t_locked = (t.get("locked_by") or "").strip()
        crew_size = max(len(stage_order), len(t_members))
        can_park = (not is_parked) and (t_status not in ("RUNNING", "HOLDING")) and (not t_locked) and (not any_flying) and (len(t_members) > 0)
        teams.append(
            {
                "team_id": t["team_id"],
                "label": t["label"],
                "description": t["description"],
                "mode": t["mode"],
                "stage_order": stage_order,
                "parked": is_parked,
                "crew_size": crew_size,
                "active_members": len(t_members),
                "can_park": can_park,
                "max_followups": int(t.get("max_followups", 2)),
                "active_cycle_id": t.get("active_cycle_id", ""),
                "cycle_hops": int(t.get("cycle_hops", 0)),
                "autopilot_runs": int(t.get("autopilot_runs") or 3),
                "autopilot_done": int(t.get("autopilot_done") or 0),
                "locked_by": t_locked,
                "pending_bay_id": t.get("pending_bay_id", ""),
                "status": t_status,
                "last_brief": t.get("last_brief", ""),
                "masthead": (t.get("masthead") or "").strip(),
                "shared_cart_id": scid,
                "shared_cart_exists": bool(sd_info or sm_info) if scid else False,
                "shared_cart_patterns": s_pat,
                "open_broadcasts": open_counts.get(f"team:{t['team_id']}", 0),
                "feeds": t_feeds,
                "enabled_feeds_count": sum(1 for f in t_feeds if f.get("enabled")),
                "updated_at": t["updated_at"],
            }
        )

    all_models = list(models)
    active_cf = get_active_cf_models()
    if cf_configured():
        for cm in active_cf:
            if cm not in all_models:
                all_models.append(cm)

    all_carts_list = []
    for cid in sorted(set(disk_carts.keys()) | set(pool.keys())):
        dm = disk_carts.get(cid) or {}
        pm = pool.get(cid) or {}
        all_carts_list.append({
            "cart_id": cid,
            "mounted": bool(pm),
            "n_patterns": pm.get("n_patterns") if pm else (dm.get("manifest_count") or 0),
            "size_kb": dm.get("size_kb", 0.0),
            "sealed": bool(dm.get("sealed")),
            "sealed_at": dm.get("sealed_at", ""),
            "seal_hash": dm.get("seal_hash", ""),
        })

    # Direct Messages / Operator Desk unread count & newest DM (for pop-up alerts!)
    latest_dm: dict[str, Any] | None = None
    unread_dms = 0
    try:
        with _DB_LOCK, get_db() as conn:
            r_read = conn.execute("SELECT v FROM kv_settings WHERE k = 'operator_dm_read_id'").fetchone()
            read_id = int(r_read["v"]) if (r_read and str(r_read["v"]).isdigit()) else 0
            r_last = conn.execute(
                "SELECT * FROM chat_messages WHERE channel = 'dm-managing-editor' AND sender_kind != 'human' ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if r_last:
                latest_dm = dict(r_last)
            unread_dms = int(
                conn.execute(
                    "SELECT COUNT(*) FROM chat_messages WHERE channel = 'dm-managing-editor' AND sender_kind != 'human' AND id > ?",
                    (read_id,),
                ).fetchone()[0]
            )
    except Exception:
        pass

    ambient_rooms: dict[str, Any] = {}
    for t in teams:
        if not t.get("parked"):
            ambient_rooms[t["team_id"]] = get_ambient_channel_status(t["team_id"])

    all_tasklists = list_tasklists_payload(limit=30)
    stashed_by_team: dict[str, int] = {}
    active_htp_by_team: dict[str, int] = {}
    for tl in all_tasklists:
        tid_tl = tl.get("team_id") or ""
        if tid_tl:
            if tl.get("status") == "stashed":
                stashed_by_team[tid_tl] = stashed_by_team.get(tid_tl, 0) + 1
            elif tl.get("status") == "active" and tl.get("is_htp"):
                active_htp_by_team[tid_tl] = int(tl["id"])
    for t in teams:
        t["stashed_count"] = stashed_by_team.get(t["team_id"], 0)
        t["active_htp_id"] = active_htp_by_team.get(t["team_id"], 0)

    return {
        "server_time": utc_now(),
        "version": "0.9.11",
        "auth_principal": MEMPORT_AUTH_PRINCIPAL,
        "draft_statuses": list(DRAFT_STATUSES),
        "secret_guard_enabled": True,
        "latest_dm": latest_dm,
        "unread_dms": unread_dms,
        "ambient_rooms": ambient_rooms,
        "tasklists": all_tasklists,
        "memory_apertures": MEMORY_APERTURES,
        "membot_url": BRIDGE.url,
        "membot_ok": not bool(membot_err),
        "membot_error": membot_err,
        "membraine_url": MEMBRAINE.sse_url,
        "membraine_ok": MEMBRAINE.check_health(force=force_membot),
        "gpu_busy": _OLLAMA_LOCK.locked(),
        "global_hold": _GLOBAL_HOLD.is_set(),
        "tarmac_max": MAX_WORKER_BAYS,
        "tarmac_used": db_worker_count,
        "tarmac_free": max(0, MAX_WORKER_BAYS - db_worker_count),
        "fuel_presets": FUEL_PRESETS,
        "all_pilot_tools": list(ALL_PILOT_TOOLS),
        "all_carts": all_carts_list,
        "ollama_models": all_models,
        "cf_models": active_cf,
        "cf_neurons": get_daily_neuron_usage(),
        "tower_bays": tower_bays,
        "teams": teams,
        "bays": worker_bays[:10],
        "hangar": hangar_rows,
        "blueprints": MISSION_BLUEPRINTS,
        "schedules": schedule_rows,
        "missing_carts": missing_carts,
        "resources": resource_rows,
        "comms": comm_rows,
        "tickets": ticket_rows,
        "drafts": list_draft_files(),
    }


# ─────────────────────────────────────────────────────────────────────────────
# NATIVE STREAMABLE-HTTP MCP SERVER (POST /mcp ON :8350 FOR ANTIGRAVITY / CLAUDE)
# ─────────────────────────────────────────────────────────────────────────────

_MCP_TOOLS: list[dict[str, Any]] = [
    {"name": "memport_state", "description": "Get live Memport ATC state summary (teams, bays, GPU, Membot/Membraine health, open cues/tickets, newest drafts).", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "memport_launch_team", "description": "Launch a named Memport team cycle (e.g., ai-newsroom) with an optional mission brief.", "inputSchema": {"type": "object", "properties": {"team_id": {"type": "string", "default": "ai-newsroom"}, "brief": {"type": "string", "default": ""}}, "required": ["team_id"]}},
    {"name": "memport_takeoff", "description": "Launch a specific worker bay pilot (e.g., ai-researcher, ai-analyst, ai-journalist).", "inputSchema": {"type": "object", "properties": {"bay_id": {"type": "string"}, "mission": {"type": "string", "default": ""}, "fuel_preset": {"type": "string", "default": ""}}, "required": ["bay_id"]}},
    {"name": "memport_send_cue", "description": "Send a steering cue, Managing Editor order, [Encourage], [Elaborate], or team broadcast (to_agent='team:ai-newsroom').", "inputSchema": {"type": "object", "properties": {"to_agent": {"type": "string"}, "text": {"type": "string"}, "kind": {"type": "string", "default": "order"}, "condition": {"type": "string", "default": "green"}, "auto_takeoff": {"type": "boolean", "default": False}}, "required": ["to_agent", "text"]}},
    {"name": "memport_chat_post", "description": "Post a message into a Discord-style Memport chat channel (e.g., ai-newsroom, tower-lounge). Supports @bay_id mentions!", "inputSchema": {"type": "object", "properties": {"channel": {"type": "string", "default": "ai-newsroom"}, "sender": {"type": "string", "default": "Controller's Chair"}, "text": {"type": "string"}}, "required": ["text"]}},
    {"name": "memport_post_ticket", "description": "Post an open Job Ticket to the Memport Job Board for worker bays or external agents.", "inputSchema": {"type": "object", "properties": {"title": {"type": "string"}, "body": {"type": "string", "default": ""}, "capability": {"type": "string", "default": "any"}, "condition": {"type": "string", "default": "green"}}, "required": ["title"]}},
    {"name": "memport_claim_ticket", "description": "Atomically claim an open Job Ticket on behalf of a worker bay or external agent.", "inputSchema": {"type": "object", "properties": {"ticket_id": {"type": "integer"}, "bay_id": {"type": "string"}, "auto_launch": {"type": "boolean", "default": False}}, "required": ["ticket_id", "bay_id"]}},
    {"name": "memport_wrap_up", "description": "Send the TV-Producer Wrap-Up signal to a running team (caps follow-up hops and advances to closing wrap-up).", "inputSchema": {"type": "object", "properties": {"team_id": {"type": "string", "default": "ai-newsroom"}}, "required": ["team_id"]}},
    {"name": "memport_hold_all", "description": "Engage or release Master HOLD ALL on the ATC deck.", "inputSchema": {"type": "object", "properties": {"hold": {"type": "boolean"}}, "required": ["hold"]}},
    {"name": "memport_read_draft", "description": "Read the newest (or a specific rel_path) Editorial Draft Markdown from Memport.", "inputSchema": {"type": "object", "properties": {"rel_path": {"type": "string", "default": ""}}}},
]


def handle_memport_mcp(
    rpc: dict[str, Any],
    *,
    caller_role: str = "agent",
    caller_name: str = MEMPORT_AGENT_PRINCIPAL,
) -> dict[str, Any] | None:
    method = rpc.get("method", "")
    rid = rpc.get("id")
    params = rpc.get("params") or {}
    eff_role = "operator" if caller_role == "operator" else "agent"
    eff_caller = (caller_name or (MEMPORT_AUTH_PRINCIPAL if eff_role == "operator" else MEMPORT_AGENT_PRINCIPAL)).strip()[:60]
    ctrl_badge = f"👤 {eff_caller}" if eff_role == "operator" else f"🤖 {eff_caller}"
    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "memport-atc", "version": "0.9.11"},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": _MCP_TOOLS}}
    if method == "tools/call":
        tname = str(params.get("name", ""))
        args = params.get("arguments") or {}
        now = utc_now()
        try:
            if tname == "memport_state":
                s = build_state_snapshot(force_membot=False)
                out = {
                    "version": s["version"],
                    "caller_role": eff_role,
                    "caller": eff_caller,
                    "membot_ok": s["membot_ok"],
                    "membraine_ok": s["membraine_ok"],
                    "gpu_busy": s["gpu_busy"],
                    "global_hold": s["global_hold"],
                    "teams": [{"team_id": t["team_id"], "status": t["status"], "mode": t["mode"], "hops": f"{t['cycle_hops']}/{t['max_followups']}"} for t in s["teams"]],
                    "bays": [{"bay_id": b["bay_id"], "status": b["status"], "model": b["model"], "cart": b["cart_id"], "hold_gate": b["hold_gate"], "patterns": b["n_patterns"], "open_cues": b["open_cues"]} for b in s["bays"]],
                    "open_tickets": [t["id"] for t in s["tickets"] if t["status"] == "open"],
                    "newest_draft": s["drafts"][0]["rel_path"] if s["drafts"] else "",
                }
            elif tname == "memport_launch_team":
                ok, msg = launch_team_cycle(
                    str(args.get("team_id", "ai-newsroom")),
                    brief=str(args.get("brief", "")),
                    principal=eff_caller,
                    caller_role=eff_role,
                )
                out = {"ok": ok, "message": msg}
            elif tname == "memport_takeoff":
                fp = args.get("fuel_preset") or None
                np_ov = resolve_fuel_tokens(fp, None)[1] if fp else None
                # Agent tokens NEVER clear Hold-at-Gate, override HOLD ALL, or dispatch Tower bays!
                allow_clear_gate = bool(args.get("clear_gate", False)) if eff_role == "operator" else False
                ok, msg = launch_bay_flight(
                    str(args["bay_id"]),
                    mission=str(args.get("mission", "")),
                    num_predict_override=np_ov,
                    controller=ctrl_badge,
                    caller_role=eff_role,
                    clear_gate=allow_clear_gate,
                    trigger="mcp",
                )
                out = {"ok": ok, "message": msg, "caller_role": eff_role}
            elif tname == "memport_send_cue":
                to_a = str(args["to_agent"]).strip()
                txt = str(args["text"]).strip()
                kind = str(args.get("kind", "order")).strip().lower()
                cond = str(args.get("condition", "green")).strip().lower()
                with _DB_LOCK, get_db() as conn:
                    cur = conn.execute(
                        "INSERT INTO comms (from_agent, to_agent, kind, condition, text, ref, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, '', 'open', ?, ?)",
                        (eff_caller, to_a, kind, cond if cond in VALID_CONDITIONS else "green", txt, now, now),
                    )
                    cid = cur.lastrowid
                    conn.commit()
                launched, lmsg = False, ""
                if args.get("auto_takeoff"):
                    if to_a.startswith("team:"):
                        launched, lmsg = launch_team_cycle(to_a[5:], principal=eff_caller, caller_role=eff_role)
                    else:
                        launched, lmsg = launch_bay_flight(to_a, controller=ctrl_badge, caller_role=eff_role, clear_gate=False, trigger="mcp_cue")
                out = {"ok": True, "id": cid, "launched": launched, "message": lmsg}
            elif tname == "memport_chat_post":
                chan = str(args.get("channel", "ai-newsroom")).strip()
                sender_kind = "tower" if eff_role == "operator" else "agent"
                mid = post_chat_message(chan, eff_caller, str(args["text"]), sender_kind=sender_kind)
                out = {"ok": True, "id": mid, "channel": chan, "sender": eff_caller}
            elif tname == "memport_post_ticket":
                with _DB_LOCK, get_db() as conn:
                    cur = conn.execute(
                        "INSERT INTO tickets (created_by, capability, condition, title, body, ref, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, '', 'open', ?, ?)",
                        (eff_caller, str(args.get("capability", "any")), str(args.get("condition", "green")), str(args["title"]), str(args.get("body") or args["title"]), now, now),
                    )
                    tid = cur.lastrowid
                    conn.commit()
                out = {"ok": True, "ticket_id": tid, "created_by": eff_caller}
            elif tname == "memport_claim_ticket":
                tid = int(args["ticket_id"])
                bid = str(args["bay_id"]).strip()
                with _DB_LOCK, get_db() as conn:
                    cur = conn.execute("UPDATE tickets SET status = 'claimed', claimed_by = ?, updated_at = ? WHERE id = ? AND status = 'open'", (bid, now, tid))
                    conn.commit()
                    claimed = cur.rowcount == 1
                launched, lmsg = False, ""
                if claimed and bool(args.get("auto_launch", False)):
                    launched, lmsg = launch_bay_flight(bid, ticket_id=tid, controller=ctrl_badge, caller_role=eff_role, clear_gate=False, trigger="mcp_ticket")
                out = {"ok": claimed, "ticket_id": tid, "claimed_by": bid, "launched": launched, "message": lmsg}
            elif tname == "memport_wrap_up":
                tid = str(args.get("team_id", "ai-newsroom"))
                with _DB_LOCK, get_db() as conn:
                    conn.execute("UPDATE teams SET cycle_hops = max_followups, updated_at = ? WHERE team_id = ?", (now, tid))
                    conn.commit()
                out = {"ok": True, "team_id": tid, "message": "Wrap-Up hops capped."}
            elif tname == "memport_hold_all":
                if eff_role != "operator":
                    out = {"ok": False, "error": "Forbidden: Operator token required to toggle Master HOLD ALL.", "global_hold": _GLOBAL_HOLD.is_set()}
                else:
                    if bool(args.get("hold")):
                        _GLOBAL_HOLD.set()
                    else:
                        _GLOBAL_HOLD.clear()
                    out = {"ok": True, "global_hold": _GLOBAL_HOLD.is_set()}
            elif tname == "memport_read_draft":
                rel = str(args.get("rel_path", "")).strip()
                if not rel:
                    dl = list_draft_files()
                    rel = dl[0]["rel_path"] if dl else ""
                doc = read_draft_file(rel) if rel else None
                out = doc if doc else {"error": "Draft not found"}
            else:
                return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Unknown tool: {tname}"}}
            return {"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}]}}
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": rid, "result": {"isError": True, "content": [{"type": "text", "text": str(exc)}]}}
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Unsupported MCP method: {method}"}}


class MemportHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 20

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _send_json(self, obj: Any, status: int = 200, close_conn: bool = False) -> None:
        if status in (401, 403) and getattr(self, "command", "") == "POST":
            self._drain_small_body()
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close" if close_conn else "keep-alive")
        self.end_headers()
        self.wfile.write(raw)
        if close_conn:
            self.close_connection = True

    def _send_html(self, content: str, status: int = 200, extra_headers: dict[str, str] | None = None, *, csp_nonce: str = "") -> None:
        raw = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        script_src = f"'nonce-{csp_nonce}'" if csp_nonce else "'none'"
        self.send_header(
            "Content-Security-Policy",
            f"default-src 'self'; script-src {script_src}; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
        )
        for hk, hv in (extra_headers or {}).items():
            self.send_header(hk, hv)
        self.send_header("Connection", "keep-alive")
        self.end_headers()
        self.wfile.write(raw)

    def _is_valid_loopback_host(self, host_hdr: str) -> bool:
        h = (host_hdr or "").strip().lower()
        if not h:
            return False
        if h.startswith("[::1]"):
            rest = h[5:]
            return rest == "" or (rest.startswith(":") and rest[1:].isdigit())
        if ":" in h:
            name, port = h.rsplit(":", 1)
            if not port.isdigit():
                return False
        else:
            name = h
        return name in ("127.0.0.1", "localhost")

    def _check_host_and_origin(self, req_path: str = "") -> bool:
        """Reject DNS-rebinding (non-loopback Host) and cross-origin browser CSRF requests."""
        host_hdr = (self.headers.get("Host") or "").strip()
        if not self._is_valid_loopback_host(host_hdr):
            self._send_json({"error": "Forbidden: non-localhost Host header rejected (DNS-rebinding guard)."}, 403, close_conn=True)
            return False
        origin = (self.headers.get("Origin") or "").strip()
        if origin:
            o_parsed = urllib.parse.urlparse(origin)
            o_host = (o_parsed.hostname or "").lower()
            o_port = o_parsed.port or (443 if o_parsed.scheme == "https" else 80)
            req_port = int(host_hdr.rsplit(":", 1)[1]) if (":" in host_hdr and host_hdr.rsplit(":", 1)[1].isdigit()) else _SERVER_PORT_ACTIVE
            if o_parsed.scheme != "http" or o_host not in ("127.0.0.1", "localhost", "::1") or o_port != req_port:
                self._send_json({"error": "Forbidden: cross-origin browser request rejected."}, 403, close_conn=True)
                return False
        sfs = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if sfs and sfs not in ("same-origin", "none"):
            # Permit safe top-level browser link navigations ONLY to the empty HTML shell ('/' or '/index.html')
            sfm = (self.headers.get("Sec-Fetch-Mode") or "").strip().lower()
            sfd = (self.headers.get("Sec-Fetch-Dest") or "").strip().lower()
            is_safe_top_nav = (
                getattr(self, "command", "") == "GET"
                and req_path in ("/", "/index.html")
                and sfm == "navigate"
                and sfd == "document"
            )
            if not is_safe_top_nav:
                self._send_json({"error": f"Forbidden: cross-site fetch rejected (Sec-Fetch-Site={sfs})."}, 403, close_conn=True)
                return False
        return True

    def _extract_supplied_token(self, qs: dict[str, list[str]] | None = None, *, allow_query: bool = False) -> str:
        auth = (self.headers.get("Authorization") or "").strip()
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
        hdr_tok = (self.headers.get("X-Memport-Token") or "").strip()
        if hdr_tok:
            return hdr_tok
        cookie_raw = self.headers.get("Cookie") or ""
        if cookie_raw:
            try:
                c = SimpleCookie()
                c.load(cookie_raw)
                if "memport_token" in c:
                    return (c["memport_token"].value or "").strip()
            except Exception:
                pass
        if allow_query and qs:
            qtok = (qs.get("token", [""])[0] or "").strip()
            if qtok:
                return qtok
        return ""

    def _authenticate_token(self, supplied: str) -> tuple[str, str] | None:
        """Bind (caller_role, caller_name) strictly from WHICH token matched — never from URL path or body!"""
        tok = (supplied or "").strip()
        if not tok:
            return None
        if hmac.compare_digest(tok, MEMPORT_OPERATOR_TOKEN):
            return ("operator", MEMPORT_AUTH_PRINCIPAL)
        if hmac.compare_digest(tok, MEMPORT_AGENT_TOKEN):
            return ("agent", MEMPORT_AGENT_PRINCIPAL)
        return None

    def _require_auth(self, qs: dict[str, list[str]] | None = None) -> tuple[str, str] | None:
        supplied = self._extract_supplied_token(qs, allow_query=False)
        ident = self._authenticate_token(supplied)
        if ident is None:
            self._send_json(
                {
                    "error": "Unauthorized: missing or invalid Memport auth token. Provide Authorization: Bearer <token> or X-Memport-Token (or open the tokenized Operator URL printed at startup).",
                    "auth_required": True,
                },
                401,
                close_conn=True,
            )
            return None
        return ident

    def _require_operator(self, caller_role: str, action: str = "this action") -> bool:
        if caller_role == "operator":
            return True
        self._send_json(
            {
                "ok": False,
                "error": f"Forbidden: Operator token required for {action} (agent tokens cannot alter gates, holds, hangar, bay config, or host settings).",
                "required_role": "operator",
                "caller_role": caller_role,
            },
            403,
            close_conn=True,
        )
        return False

    def do_OPTIONS(self) -> None:
        if not self._check_host_and_origin():
            return
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _read_json_body(self) -> dict[str, Any]:
        self._body_drained = True
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            obj = json.loads(raw)
            return obj if isinstance(obj, dict) else {}
        except json.JSONDecodeError:
            return {}

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        if not self._check_host_and_origin(path):
            return

        # Minimal unauthenticated liveness probe for Docker HEALTHCHECK (zero state or secrets exposed)
        if path == "/health":
            self._send_json({"ok": True, "service": "memport", "time": utc_now()})
            return

        if path in ("/", "/index.html"):
            idx = HERE / "index.html"
            if not idx.exists():
                self._send_html("<h1>Proto-Memport index.html missing</h1>", 500)
                return
            qtok = (qs.get("token", [""])[0] or "").strip()
            if qtok:
                # Server-side 302 redirect sets HttpOnly SameSite=Strict cookie (operator token ONLY) and scrubs ?token= before any JS runs!
                self.send_response(302)
                self.send_header("Location", "/")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", "0")
                if hmac.compare_digest(qtok, MEMPORT_OPERATOR_TOKEN):
                    self.send_header("Set-Cookie", f"memport_token={MEMPORT_OPERATOR_TOKEN}; Path=/; HttpOnly; SameSite=Strict")
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                return
            csp_nonce = secrets.token_urlsafe(18)
            html_page = idx.read_text(encoding="utf-8").replace("__MEMPORT_CSP_NONCE__", csp_nonce, 1)
            self._send_html(html_page, csp_nonce=csp_nonce)
            return

        # Every /api/*, /drafts/*, /feed.xml, and /feeds/* route requires per-launch auth token
        ident = self._require_auth(qs)
        if not ident:
            return
        auth_role, auth_caller = ident

        if path == "/api/health":
            self._send_json({"status": "ok", "service": "proto-memport", "version": "0.9.11", "caller_role": auth_role, "caller": auth_caller, "secret_guard": True, "global_hold": _GLOBAL_HOLD.is_set(), "membraine_ok": MEMBRAINE.check_health(), "cf_configured": cf_configured(), "mcp_endpoint": "/mcp", "time": utc_now()})
            return

        if path == "/api/clearance-log":
            limit = min(100, max(1, int(qs.get("limit", ["40"])[0])))
            with _DB_LOCK, get_db() as conn:
                rows = [dict(r) for r in conn.execute("SELECT * FROM clearance_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()]
            self._send_json({"ok": True, "clearances": rows, "count": len(rows)})
            return

        if path == "/api/tasklists":
            tid = qs.get("team_id", [""])[0].strip()
            self._send_json({"ok": True, "tasklists": list_tasklists_payload(team_id=tid, limit=40)})
            return

        if path == "/api/chat/ambient":
            chan = qs.get("channel", ["ai-newsroom"])[0].strip() or "ai-newsroom"
            self._send_json({"ok": True, **get_ambient_channel_status(chan)})
            return

        if path == "/api/desk":
            if not self._require_operator(auth_role, "accessing private Managing Editor Desk"):
                return
            with _DB_LOCK, get_db() as conn:
                dms = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT * FROM chat_messages WHERE channel = 'dm-managing-editor' ORDER BY id DESC LIMIT 50"
                    ).fetchall()
                ]
                dms.reverse()
                n_row = conn.execute("SELECT v, updated_at FROM kv_settings WHERE k = 'operator_desk_notes'").fetchone()
                r_row = conn.execute("SELECT v FROM kv_settings WHERE k = 'operator_dm_read_id'").fetchone()
            read_id = int(r_row["v"]) if (r_row and str(r_row["v"]).isdigit()) else 0
            unread = sum(1 for m in dms if m.get("sender_kind") != "human" and int(m["id"]) > read_id)
            self._send_json({
                "ok": True,
                "dms": dms,
                "notes": (n_row["v"] if n_row else ""),
                "notes_updated_at": (n_row["updated_at"] if n_row else ""),
                "read_id": read_id,
                "unread": unread,
            })
            return

        if path == "/api/cloudflare/status":
            self._send_json({
                "ok": True,
                "neurons": get_daily_neuron_usage(),
                "settings": get_cf_settings(),
                "models": get_active_cf_models(),
                "local_models": list_ollama_models(),
                "pinned_models": get_pinned_cf_models(),
                "image_models": CF_IMAGE_MODELS,
                "image_model": CF_IMAGE_MODEL,
                "simulate_429_armed": _SIMULATE_CF_429,
                "env_file_present": (HERE / ".env").exists() or (HERE / ".env.local").exists(),
            })
            return

        if path == "/api/cloudflare/catalog":
            load_local_env(override=False)
            force_ref = qs.get("refresh", ["0"])[0] in ("1", "true", "yes")
            res = fetch_cloudflare_catalog(force=force_ref)
            self._send_json(res, 200 if res.get("ok") else 502)
            return

        if path == "/api/chat":
            chan = qs.get("channel", ["ai-newsroom"])[0].strip() or "ai-newsroom"
            limit = min(120, max(1, int(qs.get("limit", ["60"])[0])))
            include_arch = qs.get("include_archived", ["0"])[0] in ("1", "true", "yes")
            with _DB_LOCK, get_db() as conn:
                if include_arch:
                    rows = [
                        dict(r)
                        for r in conn.execute(
                            "SELECT * FROM chat_messages WHERE channel = ? ORDER BY id DESC LIMIT ?",
                            (chan, limit),
                        ).fetchall()
                    ]
                else:
                    rows = [
                        dict(r)
                        for r in conn.execute(
                            "SELECT * FROM chat_messages WHERE channel = ? AND archived = 0 ORDER BY id DESC LIMIT ?",
                            (chan, limit),
                        ).fetchall()
                    ]
                archived_n = int(
                    conn.execute(
                        "SELECT COUNT(*) FROM chat_messages WHERE channel = ? AND archived = 1",
                        (chan,),
                    ).fetchone()[0]
                )
                chans = [r[0] for r in conn.execute("SELECT DISTINCT channel FROM chat_messages ORDER BY channel ASC").fetchall()]
            rows.reverse()
            self._send_json({"channel": chan, "channels": chans, "messages": rows, "archived_count": archived_n})
            return

        if path == "/api/hangar":
            with _DB_LOCK, get_db() as conn:
                rows = [dict(r) for r in conn.execute("SELECT * FROM hangar ORDER BY pilot_id ASC").fetchall()]
            self._send_json({"hangar": rows, "count": len(rows)})
            return

        if path == "/api/blueprints":
            self._send_json({"blueprints": MISSION_BLUEPRINTS, "count": len(MISSION_BLUEPRINTS)})
            return

        m_texp = re.match(r"^/api/team/([^/]+)/export$", path)
        if m_texp:
            tid = urllib.parse.unquote(m_texp.group(1))
            with _DB_LOCK, get_db() as conn:
                trow = conn.execute("SELECT * FROM teams WHERE team_id = ?", (tid,)).fetchone()
                if not trow:
                    self._send_json({"error": f"Team '{tid}' not found"}, 404)
                    return
                t = dict(trow)
                bays_r = [dict(r) for r in conn.execute("SELECT * FROM bays WHERE team_id = ? AND is_tower = 0 ORDER BY slot ASC", (tid,)).fetchall()]
                res_r = [dict(r) for r in conn.execute("SELECT scope_type, scope_id, kind, label, uri, notes FROM resources WHERE (scope_type = 'team' AND scope_id = ?) OR scope_type = 'everyone'", (tid,)).fetchall()]
                feeds_r = [dict(r) for r in conn.execute("SELECT source, url, filter_ai, enabled FROM team_feeds WHERE team_id = ?", (tid,)).fetchall()]
            bp = {
                "blueprint_id": t["team_id"],
                "label": t["label"],
                "description": t["description"],
                "team_id": t["team_id"],
                "mode": "manual" if t["mode"] == "autopilot" else t["mode"],
                "max_followups": int(t.get("max_followups") or 2),
                "masthead": t.get("masthead") or "",
                "shared_cart_id": t.get("shared_cart_id") or "",
                "exported_at": utc_now(),
                "pilots": [
                    {
                        "bay_id": b["bay_id"],
                        "label": b["label"],
                        "role": b["role"],
                        "model": b["model"],
                        "cart_id": b["cart_id"],
                        "fuel_preset": b["fuel_preset"],
                        "hold_gate": bool(b["hold_gate"]),
                        "auto_claim": bool(b["auto_claim"]),
                        "tools": get_bay_tools(b),
                    }
                    for b in bays_r
                ],
                "resources": res_r,
                "feeds": feeds_r,
            }
            self._send_json({"ok": True, "blueprint": bp})
            return

        if path == "/api/schedules":
            with _DB_LOCK, get_db() as conn:
                rows = [dict(r) for r in conn.execute("SELECT * FROM schedules ORDER BY id DESC").fetchall()]
            self._send_json({"schedules": rows, "count": len(rows)})
            return

        if path == "/api/models":
            self._send_json({"models": list_ollama_models(force=True)})
            return

        if path == "/api/state":
            force = qs.get("force", ["0"])[0] in ("1", "true", "yes")
            self._send_json(build_state_snapshot(force_membot=force))
            return

        m_trail = re.match(r"^/api/bay/([^/]+)/trail$", path)
        if m_trail:
            bid = urllib.parse.unquote(m_trail.group(1))
            self._send_json({"bay_id": bid, "steps": get_latest_flight_trail(bid)})
            return

        m_log = re.match(r"^/api/bay/([^/]+)/log$", path)
        if m_log:
            bid = urllib.parse.unquote(m_log.group(1))
            limit = min(100, max(1, int(qs.get("limit", ["30"])[0])))
            with _DB_LOCK, get_db() as conn:
                rows = [
                    dict(r)
                    for r in conn.execute(
                        "SELECT * FROM flight_log WHERE bay_id = ? ORDER BY id DESC LIMIT ?",
                        (bid, limit),
                    ).fetchall()
                ]
            self._send_json({"bay_id": bid, "logs": rows})
            return

        if path.startswith("/api/cart/"):
            cart_id = urllib.parse.unquote(path[len("/api/cart/") :]).strip("/")
            query = qs.get("q", [""])[0].strip()
            bay_id = qs.get("bay", [cart_id])[0].strip()
            limit = min(100, max(1, int(qs.get("limit", ["30"])[0])))
            offset = max(0, int(qs.get("offset", ["0"])[0]))
            if query:
                try:
                    res = BRIDGE.search_membox(cart_id, query, top_k=min(10, limit))
                    for mr in (res.get("meta", {}).get("results") or [])[:5]:
                        if mr.get("id") is not None:
                            record_hot_touch(bay_id, cart_id, int(mr["id"]), f"search:{query[:60]}")
                    self._send_json({"cart_id": cart_id, "query": query, **res})
                except Exception as exc:
                    self._send_json({"cart_id": cart_id, "query": query, "error": str(exc)}, 502)
                return
            self._send_json(read_cart_passages_direct(cart_id, limit=limit, offset=offset))
            return

        if path == "/api/comms":
            to_agent = qs.get("to", [""])[0].strip()
            status_f = qs.get("status", [""])[0].strip()
            limit = min(200, max(1, int(qs.get("limit", ["50"])[0])))
            clauses, params = [], []
            if to_agent:
                clauses.append("(to_agent = ? OR to_agent = 'all')")
                params.append(to_agent)
            if status_f:
                clauses.append("status = ?")
                params.append(status_f)
            where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
            with _DB_LOCK, get_db() as conn:
                rows = [
                    dict(r)
                    for r in conn.execute(f"SELECT * FROM comms {where} ORDER BY id DESC LIMIT ?", (*params, limit)).fetchall()
                ]
            if status_f == "open":
                rows.sort(key=lambda r: (CONDITION_RANK.get(r["condition"], 9), r["id"]))
            self._send_json({"comms": rows, "count": len(rows)})
            return

        if path == "/api/tickets":
            status_f = qs.get("status", [""])[0].strip()
            where = "WHERE status = ?" if status_f else ""
            params = (status_f,) if status_f else ()
            with _DB_LOCK, get_db() as conn:
                rows = [
                    dict(r)
                    for r in conn.execute(f"SELECT * FROM tickets {where} ORDER BY id DESC LIMIT 60", params).fetchall()
                ]
            self._send_json({"tickets": rows, "count": len(rows)})
            return

        if path == "/api/transcript":
            conv_id = qs.get("conv", [""])[0].strip()
            limit = min(100, max(1, int(qs.get("limit", ["25"])[0])))
            self._send_json(tail_transcript(conv_id, limit=limit))
            return

        if path == "/api/resources":
            with _DB_LOCK, get_db() as conn:
                rows = [dict(r) for r in conn.execute("SELECT * FROM resources ORDER BY id ASC").fetchall()]
            self._send_json({"resources": rows, "count": len(rows)})
            return

        m_tfeeds = re.match(r"^/api/team/([^/]+)/feeds$", path)
        if m_tfeeds:
            tid = urllib.parse.unquote(m_tfeeds.group(1))
            self._send_json({"team_id": tid, "feeds": get_team_feeds(tid)})
            return

        if path == "/api/settings/editor":
            self._send_json(get_editor_settings())
            return

        if path == "/api/drafts":
            rel = qs.get("path", [""])[0].strip()
            if rel:
                doc = read_draft_file(rel)
                if not doc:
                    self._send_json({"error": "Draft not found"}, 404)
                    return
                self._send_json(doc)
                return
            self._send_json({"drafts": list_draft_files()})
            return

        m_dimg = re.match(r"^/drafts/([A-Za-z0-9._-]+\.(?:png|jpg|jpeg|webp))$", path, re.I)
        if m_dimg:
            fn = Path(m_dimg.group(1)).name
            fp = (DRAFTS_DIR / fn).resolve()
            try:
                fp.relative_to(DRAFTS_DIR.resolve())
            except ValueError:
                self._send_json({"error": "Forbidden"}, 403)
                return
            if not fp.exists() or not fp.is_file():
                self._send_json({"error": "Image not found"}, 404)
                return
            ext = fp.suffix.lower()
            ctype = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
            raw_img = fp.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(raw_img)))
            self.send_header("Cache-Control", "public, max-age=3600")
            self.end_headers()
            self.wfile.write(raw_img)
            return

        m_feed = re.match(r"^/(?:feed\.xml|feeds/([^/]+)\.xml)$", path)
        if m_feed:
            tid = urllib.parse.unquote(m_feed.group(1) or "ai-newsroom")
            host = self.headers.get("Host") or f"127.0.0.1:{DEFAULT_PORT}"
            xml_body = build_rss_feed_xml(team_id=tid, base_url=f"http://{host}").encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/rss+xml; charset=utf-8")
            self.send_header("Content-Length", str(len(xml_body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(xml_body)
            return

        self._send_json({"error": f"Unknown GET route: {path}"}, 404)

    def _drain_small_body(self, max_bytes: int = 65536) -> None:
        if getattr(self, "_body_drained", False):
            return
        self._body_drained = True
        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
            if 0 < length <= max_bytes:
                self.rfile.read(length)
        except Exception:
            pass

    def do_POST(self) -> None:
        if not self._check_host_and_origin():
            return
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        # POST /api/auth/session — Exchange valid OPERATOR token for HttpOnly SameSite=Strict cookie (for UI unlock modal)
        if path == "/api/auth/session":
            body = self._read_json_body()
            supplied = str(body.get("token") or "").strip() or self._extract_supplied_token(qs)
            ident_s = self._authenticate_token(supplied)
            if not ident_s:
                self._send_json({"ok": False, "error": "Invalid auth token"}, 401, close_conn=True)
                return
            s_role, s_principal = ident_s
            if s_role != "operator":
                self._send_json(
                    {"ok": False, "error": "Forbidden: Operator token required for browser UI session (agent tokens cannot unlock the Operator Flight Deck)."},
                    403,
                    close_conn=True,
                )
                return
            raw = json.dumps({"ok": True, "principal": s_principal, "role": "operator"}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Set-Cookie", f"memport_token={MEMPORT_OPERATOR_TOKEN}; Path=/; HttpOnly; SameSite=Strict")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            self.wfile.write(raw)
            return

        ident = self._require_auth(qs)
        if not ident:
            return
        auth_role, auth_caller = ident
        ctrl_badge = f"👤 {auth_caller}" if auth_role == "operator" else f"🤖 {auth_caller}"
        body = self._read_json_body()
        now = utc_now()

        # POST /mcp (and /api/mcp) — Native Streamable-HTTP MCP server for Antigravity Desktop, Claude Code, and trusted agents!
        if path in ("/mcp", "/api/mcp"):
            resp_obj = handle_memport_mcp(body, caller_role=auth_role, caller_name=auth_caller)
            if resp_obj is None:
                self.send_response(202)
                self.send_header("Content-Length", "0")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
                return
            self._send_json(resp_obj, 200, close_conn=True)
            return

        # Enforce Operator-only RBAC on governance, bay/hangar/blueprint mutation, host editor, desk, and destructive routes
        _is_operator_only_post = (
            path in (
                "/api/hold-all",
                "/api/hangar",
                "/api/bays",
                "/api/teams",
                "/api/schedules",
                "/api/resources",
                "/api/settings/editor",
                "/api/drafts/open-external",
                "/api/drafts/save",
                "/api/drafts/status",
                "/api/chat/ambient",
                "/api/chat/ambient/timeout",
                "/api/chat/clear",
                "/api/comms/clear",
                "/api/desk/notes",
                "/api/desk/dm-read",
                "/api/desk/dm-reply",
                "/api/cloudflare/settings",
                "/api/cloudflare/pin",
                "/api/cloudflare/simulate-429",
                "/api/cloudflare/reset-gauge",
            )
            or bool(re.match(r"^/api/hangar/[^/]+/load$", path))
            or bool(re.match(r"^/api/bay/[^/]+/(?:config|park)$", path))
            or bool(re.match(r"^/api/blueprints/[^/]+/deploy$", path))
            or bool(re.match(r"^/api/team/[^/]+/(?:resume|park|rollout|mode|settings|hold-the-presses|resume-stash|discard-stash|ack|fresh-day|feeds(?:/\d+/toggle)?)$", path))
            or bool(re.match(r"^/api/tasklists/item/\d+/clear-gate$", path))
            or bool(re.match(r"^/api/(?:resources|schedules)/\d+/toggle$", path))
        )
        if _is_operator_only_post and not self._require_operator(auth_role, f"POST {path}"):
            return

        # POST /api/chat/ambient — Configure/toggle Ambient Room Listener (OFF / ON / Auto-Delay-1m) & Speaking Chips
        if path == "/api/chat/ambient":
            chan = str(body.get("channel", "ai-newsroom")).strip() or "ai-newsroom"
            prev_cfg = get_ambient_config(chan)
            cfg = save_ambient_config(chan, body)
            if cfg.get("enabled") and (cfg.get("ambient_mode") != prev_cfg.get("ambient_mode") or not prev_cfg.get("enabled")):
                mode_lbl = "⏳ **Ambient Room AUTO-DELAY (1m)**" if cfg.get("ambient_mode") == "auto_delay_1m" else "🟢 **Ambient Room ON**"
                post_chat_message(
                    chan,
                    "Flight Control",
                    f"{mode_lbl} in `#{chan}` (poll={cfg['poll_sec']}s, chips={'ON ' + str(cfg['chips_per_window']) + '/' + str(cfg['window_min']) + 'm' if cfg['chips_enabled'] else 'OFF'}, fuse={cfg['max_consec_agent_turns']} turns). Delta-Only Why Rule active — click **✋ Time Out!** anytime to hard-stop.",
                    sender_kind="system",
                )
            self._send_json({"ok": True, **get_ambient_channel_status(chan)})
            return

        # POST /api/chat/ambient/timeout — Big red ✋ Time Out! interrupt button for Ambient Room
        if path == "/api/chat/ambient/timeout":
            chan = str(body.get("channel", "ai-newsroom")).strip() or "ai-newsroom"
            _AMBIENT_ABORTED_CHANNELS.add(chan)
            save_ambient_config(chan, {"ambient_mode": "off", "consec_agent_turns": 0, "cooldown_until_ts": 0.0})
            post_chat_message(
                chan,
                "Flight Control",
                f"✋ **TIME OUT called by Managing Editor** — Ambient Room hard-stopped in `#{chan}`! The floor is yours.",
                sender_kind="system",
            )
            self._send_json({"ok": True, "channel": chan, "enabled": False, "ambient_mode": "off", "message": f"✋ Time Out! Ambient Room paused in #{chan}."})
            return

        # POST /api/chat/export — Export channel history cleanly to drafts/chat-archives/*.md
        if path == "/api/chat/export":
            chan = str(body.get("channel", "ai-newsroom")).strip() or "ai-newsroom"
            inc_arch = bool(body.get("include_archived", False))
            res = export_chat_markdown(chan, include_archived=inc_arch)
            self._send_json(res, 201)
            return

        # POST /api/chat/clear — Safely archive (export .md first!) & clear visible chat screen for a clean slate
        if path == "/api/chat/clear":
            chan = str(body.get("channel", "ai-newsroom")).strip() or "ai-newsroom"
            do_archive = bool(body.get("archive", True))
            arch_res = export_chat_markdown(chan, include_archived=False) if do_archive else None
            with _DB_LOCK, get_db() as conn:
                cur = conn.execute(
                    "UPDATE chat_messages SET archived = 1 WHERE channel = ? AND archived = 0",
                    (chan,),
                )
                cleared_n = cur.rowcount
                conn.commit()
            _AMBIENT_ABORTED_CHANNELS.discard(chan)
            save_ambient_config(chan, {"ambient_mode": "off", "consec_agent_turns": 0, "cooldown_until_ts": 0.0})
            self._send_json({
                "ok": True,
                "channel": chan,
                "cleared_count": cleared_n,
                "archive_file": arch_res["rel_path"] if arch_res else "",
            })
            return

        # POST /api/drafts/status — Move a draft across the Editorial Desk (draft -> editing -> reviewed -> final -> published -> archived)
        if path == "/api/drafts/status":
            rel_p = str(body.get("path") or body.get("rel_path") or "").strip()
            st_val = str(body.get("status") or "draft").strip().lower()
            notes_val = str(body.get("notes") or "")
            if not rel_p:
                self._send_json({"error": "path is required"}, 400)
                return
            try:
                res = set_draft_editorial_status(rel_p, st_val, notes=notes_val)
                self._send_json(res)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 400)
            return

        # POST /api/drafts/save — Save edited Markdown in-app (secret_guard scrubbed + .email.html regenerated!)
        if path == "/api/drafts/save":
            rel_p = str(body.get("path") or body.get("rel_path") or "").strip()
            md_val = body.get("markdown")
            if not rel_p or md_val is None:
                self._send_json({"error": "path and markdown are required"}, 400)
                return
            try:
                res = save_draft_file(rel_p, str(md_val))
                self._send_json(res)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 400)
            return

        # POST /api/settings/editor — Save preferred external Markdown editor (strict server-side allowlist: system / notepad++ / vscode / notepad)
        if path == "/api/settings/editor":
            mode_val = str(body.get("mode") or "")
            try:
                res = save_editor_settings(mode_val)
                self._send_json(res)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 400)
            return

        # POST /api/drafts/open-external — Open a local Markdown draft in a server-allowlisted desktop editor (authenticated + loopback-only!)
        if path == "/api/drafts/open-external":
            client_ip = (self.client_address[0] or "").strip()
            if client_ip not in ("127.0.0.1", "::1", "localhost"):
                self._send_json({"error": "External editor launch is only permitted from localhost (127.0.0.1)."}, 403)
                return
            rel_p = str(body.get("path") or body.get("rel_path") or "").strip()
            if not rel_p:
                self._send_json({"error": "path is required"}, 400)
                return
            try:
                res = open_draft_external(
                    rel_p,
                    mode=str(body.get("mode") or ""),
                    remember=bool(body.get("remember", False)),
                )
                self._send_json(res)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 400)
            return

        # POST /api/comms/clear — Bulk-resolve stale open cues (globally or for a specific target bay/team)
        if path == "/api/comms/clear":
            target = str(body.get("target") or "").strip()
            with _DB_LOCK, get_db() as conn:
                if target:
                    cur = conn.execute(
                        "UPDATE comms SET status = 'resolved', updated_at = ? WHERE status = 'open' AND (to_agent = ? OR from_agent = ?)",
                        (now, target, target),
                    )
                else:
                    cur = conn.execute(
                        "UPDATE comms SET status = 'resolved', updated_at = ? WHERE status = 'open'",
                        (now,),
                    )
                cleared_cues = cur.rowcount
                conn.commit()
            self._send_json({"ok": True, "cleared": cleared_cues, "target": target or "all"})
            return

        # POST /api/team/<team_id>/fresh-day — 1-click Morning Slate Reset (clear pending cues, stashed tasks, stale locks & optional chat archive!)
        m_fday = re.match(r"^/api/team/([^/]+)/fresh-day$", path)
        if m_fday:
            tid = urllib.parse.unquote(m_fday.group(1))
            clear_chat = bool(body.get("clear_chat", False))
            cleared_cues = 0
            cleared_tasks = 0
            archive_file = ""
            with _DB_LOCK, get_db() as conn:
                trow = conn.execute("SELECT * FROM teams WHERE team_id = ?", (tid,)).fetchone()
                if not trow:
                    self._send_json({"error": f"Team '{tid}' not found"}, 404)
                    return
                member_ids = [r["bay_id"] for r in conn.execute("SELECT bay_id FROM bays WHERE team_id = ? AND is_tower = 0", (tid,)).fetchall()]
                targets = member_ids + [f"team:{tid}"]
                if targets:
                    ph = ",".join("?" for _ in targets)
                    cur_c = conn.execute(
                        f"UPDATE comms SET status = 'resolved', updated_at = ? WHERE status = 'open' AND (to_agent IN ({ph}) OR from_agent IN ({ph}))",
                        [now] + targets + targets,
                    )
                    cleared_cues = cur_c.rowcount
                cur_tl = conn.execute(
                    "UPDATE tasklists SET status = 'cancelled', updated_at = ? WHERE team_id = ? AND status IN ('stashed', 'paused')",
                    (now, tid),
                )
                cleared_tasks = cur_tl.rowcount
                conn.execute(
                    "UPDATE tasklist_items SET status = 'cancelled', updated_at = ? WHERE tasklist_id IN (SELECT id FROM tasklists WHERE team_id = ? AND status = 'cancelled') AND status IN ('pending', 'stashed', 'waiting_gate')",
                    (now, tid),
                )
                conn.execute(
                    "UPDATE teams SET status = 'IDLE', locked_by = '', pending_bay_id = '', active_cycle_id = '', autopilot_done = 0, updated_at = ? WHERE team_id = ? AND status != 'RUNNING'",
                    (now, tid),
                )
                conn.commit()
            if clear_chat:
                ar = export_chat_markdown(tid, include_archived=False)
                archive_file = ar["rel_path"]
                with _DB_LOCK, get_db() as conn:
                    conn.execute("UPDATE chat_messages SET archived = 1 WHERE channel = ? AND archived = 0", (tid,))
                    conn.commit()
            _AMBIENT_ABORTED_CHANNELS.discard(tid)
            save_ambient_config(tid, {"ambient_mode": "off", "consec_agent_turns": 0, "cooldown_until_ts": 0.0})
            today_lbl = datetime.now().strftime("%Y-%m-%d")
            post_chat_message(tid, "Flight Control", f"══ NEW TOPIC: Fresh Day ({today_lbl}) ══", sender_kind="system")
            self._send_json({
                "ok": True,
                "team_id": tid,
                "cleared_cues": cleared_cues,
                "cleared_tasks": cleared_tasks,
                "archive_file": archive_file,
                "message": f"🌅 Fresh Day ready for {tid}: cleared {cleared_cues} cue(s), {cleared_tasks} pending task(s)" + (f", archived chat → {archive_file}" if archive_file else ""),
            })
            return

        # POST /api/chat/new-topic — Drop a clean topic-cutoff divider into #channel so stale threads never bleed into fresh meetings!
        if path == "/api/chat/new-topic":
            chan = str(body.get("channel", "ai-newsroom")).strip() or "ai-newsroom"
            topic = str(body.get("topic", "")).strip()[:120]
            label = f"══ NEW TOPIC: {topic} ══" if topic else "══ NEW TOPIC (Fresh Meeting Context) ══"
            mid = post_chat_message(chan, "Flight Control", label, sender_kind="system")
            _AMBIENT_ABORTED_CHANNELS.discard(chan)
            save_ambient_config(chan, {"consec_agent_turns": 0, "cooldown_until_ts": 0.0})
            st = get_ambient_channel_status(chan)
            now_iso = utc_now()
            with _DB_LOCK, get_db() as conn:
                for a in st.get("agents") or []:
                    conn.execute(
                        """
                        INSERT INTO ambient_state (channel, bay_id, last_seen_msg_id, chip_timestamps_json, pass_count, updated_at)
                        VALUES (?, ?, ?, '[]', 0, ?)
                        ON CONFLICT(channel, bay_id)
                        DO UPDATE SET last_seen_msg_id = MAX(last_seen_msg_id, excluded.last_seen_msg_id),
                                      updated_at = excluded.updated_at
                        """,
                        (chan, a["bay_id"], mid, now_iso),
                    )
                conn.commit()
            self._send_json({"ok": True, "id": mid, "channel": chan, "label": label})
            return

        # POST /api/chat — Discord-style Team Chat Room message (+ @mention live pilot/team dispatch!)
        if path == "/api/chat":
            chan = str(body.get("channel", "ai-newsroom")).strip() or "ai-newsroom"
            if auth_role == "operator":
                sender = str(body.get("sender") or auth_caller).strip() or auth_caller
                sender_kind = str(body.get("sender_kind", "human")).strip().lower() or "human"
            else:
                # Agent tokens cannot spoof human messages or trigger human-only @mention room blasts
                sender = auth_caller
                sender_kind = "agent"
            text = str(body.get("text", "")).strip()
            if not text:
                self._send_json({"error": "text is required"}, 400)
                return
            mid = post_chat_message(chan, sender, text, sender_kind=sender_kind)
            if sender_kind == "human":
                _AMBIENT_ABORTED_CHANNELS.discard(chan)
                if get_ambient_config(chan).get("enabled"):
                    save_ambient_config(chan, {"consec_agent_turns": 0, "cooldown_until_ts": 0.0})
            dispatched: list[str] = []
            # Meeting Room dispatch:
            #  - @bay_id   -> directly addressed to that specific pilot
            #  - @team_id  -> wakes up ALL active pilots on that team (or /launch runs full pipeline)
            #  - plain msg in #<team_id> (no @) -> wakes up the whole active team as a room discussion!
            if sender_kind == "human":
                mentions = list(dict.fromkeys(re.findall(r"@([a-zA-Z0-9._-]+)", text)))
                with _DB_LOCK, get_db() as conn:
                    bay_ids = {r[0] for r in conn.execute("SELECT bay_id FROM bays WHERE is_tower = 0").fetchall()}
                    team_rows_c = [dict(r) for r in conn.execute("SELECT team_id, stage_order_json, parked FROM teams").fetchall()]
                team_map = {t["team_id"]: t for t in team_rows_c}

                def _active_team_bays(tid: str) -> list[str]:
                    tr = team_map.get(tid)
                    if not tr or int(tr.get("parked") or 0):
                        return []
                    try:
                        stg = json.loads(tr.get("stage_order_json") or "[]")
                    except Exception:
                        stg = []
                    return [b for b in stg if b in bay_ids][:6]

                is_launch_cmd = bool(re.match(r"^\s*/launch\b", text, flags=re.I))
                targets: dict[str, str] = {}  # bay_id -> 'direct' | 'room'

                if is_launch_cmd:
                    launch_tids = [m for m in mentions if m in team_map]
                    if not launch_tids and chan in team_map:
                        launch_tids = [chan]
                    clean_b = re.sub(r"^\s*/launch\s*", "", text, flags=re.I).strip()
                    for ltid in launch_tids[:2]:
                        ok, _ = launch_team_cycle(ltid, brief=f"[TEAM BRIEF from #{chan}/{sender}] {clean_b}")
                        if ok:
                            dispatched.append(f"team:{ltid}")
                else:
                    for m_id in mentions:
                        if m_id in bay_ids:
                            targets[m_id] = "direct"
                        elif m_id in team_map:
                            for tb in _active_team_bays(m_id):
                                targets.setdefault(tb, "room")
                    # Plain room message (no @mentions) inside an active team channel wakes up the whole room!
                    if not mentions and chan in team_map:
                        for tb in _active_team_bays(chan):
                            targets.setdefault(tb, "room")

                    for bid, addr_mode in list(targets.items())[:6]:
                        if addr_mode == "direct":
                            m_txt = (
                                f"[CHAT #{chan} DIRECTLY ADDRESSED TO YOU (@{bid}) from {sender}] {text}\n"
                                f"You were directly @-mentioned by {sender} — respond directly and concisely from your own perspective in #{chan}."
                            )
                        else:
                            m_txt = (
                                f"[CHAT #{chan} ROOM MESSAGE to the whole team from {sender}] {text}\n"
                                f"{sender} is addressing the whole #{chan} meeting room — chime in concisely from your own role/angle, react to teammates if relevant, and do NOT repeat a teammate's exact words."
                            )
                        ok, _ = launch_bay_flight(bid, mission=m_txt)
                        if ok:
                            dispatched.append(bid)
            self._send_json({"ok": True, "id": mid, "channel": chan, "dispatched": dispatched}, 201)
            return

        # POST /api/blueprints/<blueprint_id>/deploy — Safely deploy a Starter Mission Blueprint (Hold-at-Gate & USER-ONLY preserved!)
        m_bp = re.match(r"^/api/blueprints/([^/]+)/deploy$", path)
        if m_bp:
            bpid = urllib.parse.unquote(m_bp.group(1)).strip().lower()
            bp = next((x for x in MISSION_BLUEPRINTS if x["blueprint_id"] == bpid), None)
            if not bp:
                self._send_json({"error": f"Blueprint '{bpid}' not found"}, 404)
                return
            installed_models = list_ollama_models()
            fallback_m = installed_models[0] if installed_models else DEFAULT_MODEL
            pilots = bp.get("pilots") or []
            swap_out_ids = body.get("swap_out_team_ids") if isinstance(body.get("swap_out_team_ids"), list) else []
            loaded_bays: list[str] = []
            skipped_bays: list[str] = []
            swapped_out_info: list[dict[str, Any]] = []
            added_resources = 0
            with _DB_LOCK, get_db() as conn:
                cur_count = conn.execute("SELECT COUNT(*) FROM bays WHERE is_tower = 0").fetchone()[0]
                needed = sum(1 for p in pilots if not conn.execute("SELECT 1 FROM bays WHERE bay_id = ?", (p["bay_id"],)).fetchone())
                incoming_ids = {p["bay_id"] for p in pilots}
                ok_sw, err_sw, swap_teams, freed_by_swaps = _validate_swap_out_teams_in_conn(
                    conn, swap_out_ids, bp["team_id"], incoming_ids
                )
                if not ok_sw:
                    self._send_json({"error": err_sw}, 409)
                    return
                free_now = max(0, MAX_WORKER_BAYS - cur_count)
                free_after = free_now + freed_by_swaps
                if free_after < needed:
                    deficit = needed - free_after
                    self._send_json({
                        "error": f"Won't fit: '{bp['label']}' needs {needed} free tarmac bay(s) ({free_after}/{MAX_WORKER_BAYS} available). Pick an idle team to swap into the Team Hangar or free {deficit} more bay(s)!",
                    }, 409)
                    return
                for st in swap_teams:
                    ok_p, err_p, info_p = _park_team_in_conn(conn, st["team_id"], now)
                    if not ok_p:
                        self._send_json({"error": err_p}, 409)
                        return
                    swapped_out_info.append(info_p)
                open_slots = iter(_next_open_slots(conn, needed))
                for p in pilots:
                    exists = conn.execute("SELECT 1 FROM bays WHERE bay_id = ?", (p["bay_id"],)).fetchone()
                    if exists:
                        conn.execute("UPDATE bays SET team_id = ?, updated_at = ? WHERE bay_id = ? AND is_tower = 0", (bp["team_id"], now, p["bay_id"]))
                        skipped_bays.append(p["bay_id"])
                        continue
                    slot = next(open_slots)
                    mdl = p["model"] if p["model"] in installed_models else fallback_m
                    fp, npt = resolve_fuel_tokens(p.get("fuel_preset", "standard"), None)
                    aid = f"{_model_slug(mdl)}/{p['bay_id']}"
                    gate_tag = " · 🚦 Hold at Gate ARMED" if p.get("hold_gate") else ""
                    conn.execute(
                        """
                        INSERT INTO bays
                          (bay_id, slot, label, role, capabilities, cart_id, agent_id, model, conv_id,
                           status, ticker, last_thought, auto_claim, runs_count, last_run_sec, hot_json,
                           team_id, is_tower, hold_gate, fuel_preset, num_predict, tools_json, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', 'READY', ?, '', ?, 0, 0.0, '[]', ?, 0, ?, ?, ?, ?, ?)
                        """,
                        (
                            p["bay_id"], slot, p["label"], p["role"], f"{p['role']},general",
                            p["cart_id"], aid, mdl,
                            f"Deployed from '{bp['label']}' Blueprint ({mdl}{gate_tag})",
                            1 if p.get("auto_claim") else 0,
                            bp["team_id"],
                            1 if p.get("hold_gate") else 0,
                            fp, npt, json.dumps(p.get("tools") or []), now,
                        ),
                    )
                    loaded_bays.append(p["bay_id"])
                stage_ids = [p["bay_id"] for p in pilots]
                conn.execute(
                    """
                    INSERT INTO teams (team_id, label, description, mode, stage_order_json, max_followups,
                                       active_cycle_id, cycle_hops, pending_bay_id, status, last_brief,
                                       masthead, shared_cart_id, parked, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, '', 0, '', 'IDLE', '', '', ?, 0, ?)
                    ON CONFLICT(team_id) DO UPDATE SET
                        label = excluded.label,
                        description = excluded.description,
                        stage_order_json = excluded.stage_order_json,
                        parked = 0,
                        status = CASE WHEN teams.status = 'PARKED' THEN 'IDLE' ELSE teams.status END,
                        updated_at = excluded.updated_at
                    """,
                    (bp["team_id"], bp["label"], bp["description"], bp.get("mode", "auto"), json.dumps(stage_ids), int(bp.get("max_followups", 1)), bp.get("shared_cart_id", ""), now),
                )
                for res_item in (bp.get("resources") or []):
                    dup = conn.execute(
                        "SELECT 1 FROM resources WHERE uri = ? AND scope_type = ? AND scope_id = ?",
                        (res_item["uri"], res_item["scope_type"], res_item["scope_id"]),
                    ).fetchone()
                    if not dup:
                        conn.execute(
                            """
                            INSERT INTO resources (scope_type, scope_id, kind, label, uri, notes, enabled, created_at)
                            VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                            """,
                            (res_item["scope_type"], res_item["scope_id"], res_item["kind"], res_item["label"], res_item["uri"], res_item["notes"], now),
                        )
                        added_resources += 1
                conn.commit()
            post_chat_message(
                "tower-lounge",
                "Flight Control",
                f"{bp['icon']} Deployed safety-first Blueprint **{bp['label']}** (`{bp['team_id']}` · {len(loaded_bays)} new bay(s), {added_resources} scoped resource(s)). {bp['safety_note']}",
                sender_kind="system",
            )
            self._send_json({
                "ok": True,
                "blueprint_id": bpid,
                "team_id": bp["team_id"],
                "loaded_bays": loaded_bays,
                "existing_bays": skipped_bays,
                "added_resources": added_resources,
                "message": f"{bp['icon']} Deployed '{bp['label']}' ({len(loaded_bays)} bay(s) loaded, {added_resources} resource(s) scoped)!",
            }, 201)
            return

        # POST /api/hangar — Save a custom pilot profile into the unlimited Hangar library
        if path == "/api/hangar":
            label = str(body.get("label", "")).strip()
            pid = re.sub(r"[^a-zA-Z0-9._-]+", "-", str(body.get("pilot_id") or label).strip()).strip("-").lower()
            if not pid:
                self._send_json({"error": "label or pilot_id is required"}, 400)
                return
            role = str(body.get("role", "generalist")).strip().lower() or "generalist"
            model = str(body.get("model", DEFAULT_MODEL)).strip() or DEFAULT_MODEL
            cart_id = str(body.get("cart_id") or f"bay-{pid}").strip()
            fp, npt = resolve_fuel_tokens(body.get("fuel_preset"), body.get("num_predict"))
            tools = body.get("tools") if isinstance(body.get("tools"), list) else DEFAULT_TOOLS_BY_ROLE.get(role, DEFAULT_TOOLS_BY_ROLE["generalist"])
            acls = classify_aircraft(model)["badge"]
            with _DB_LOCK, get_db() as conn:
                prev_h = conn.execute("SELECT hold_gate, local_only, auto_claim FROM hangar WHERE pilot_id = ?", (pid,)).fetchone()
                eff_hg = (1 if body["hold_gate"] else 0) if "hold_gate" in body else (int(prev_h["hold_gate"] or 0) if prev_h else 0)
                eff_lo = (1 if body["local_only"] else 0) if "local_only" in body else (int(prev_h["local_only"] or 0) if prev_h else 0)
                eff_ac = (1 if body["auto_claim"] else 0) if "auto_claim" in body else (int(prev_h["auto_claim"] or 0) if prev_h else 0)
                conn.execute(
                    """
                    INSERT OR REPLACE INTO hangar
                      (pilot_id, label, role, capabilities, cart_id, model, aircraft_class,
                       fuel_preset, num_predict, tools_json, description, created_at, hold_gate, auto_claim, local_only)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (pid, label or pid, role, f"{role},general", cart_id, model, acls, fp, npt, json.dumps(tools), str(body.get("description", "")).strip(), now, eff_hg, eff_ac, eff_lo),
                )
                conn.commit()
            self._send_json({"ok": True, "pilot_id": pid, "hold_gate": bool(eff_hg), "local_only": bool(eff_lo)}, 201)
            return

        # POST /api/hangar/<pilot_id>/load — Load a Hangar pilot into an open worker Flight Bay slot (max 10; preserves armed hold_gate & local_only!)
        m_hl = re.match(r"^/api/hangar/([^/]+)/load$", path)
        if m_hl:
            pid = urllib.parse.unquote(m_hl.group(1))
            team_id = str(body.get("team_id", "")).strip()
            with _DB_LOCK, get_db() as conn:
                prow = conn.execute("SELECT * FROM hangar WHERE pilot_id = ?", (pid,)).fetchone()
                if not prow:
                    self._send_json({"error": f"Hangar pilot '{pid}' not found"}, 404)
                    return
                p = dict(prow)
                count = conn.execute("SELECT COUNT(*) FROM bays WHERE is_tower = 0").fetchone()[0]
                existing_bay = conn.execute("SELECT slot, hold_gate, local_only FROM bays WHERE bay_id = ?", (pid,)).fetchone()
                if not existing_bay and count >= 10:
                    self._send_json({"error": "All 10 worker bays are full — park an unused bay back to Hangar first."}, 409)
                    return
                slot = int(existing_bay["slot"]) if (existing_bay and existing_bay["slot"]) else _next_open_slots(conn, 1)[0]
                # Monotonic safety preservation: reloading a bay from Hangar NEVER disarms an existing hold_gate or local_only lock!
                eff_hold_gate = max(int(existing_bay["hold_gate"] or 0) if existing_bay else 0, int(p.get("hold_gate") or 0))
                eff_local_only = max(int(existing_bay["local_only"] or 0) if existing_bay else 0, int(p.get("local_only") or 0))
                agent_id = f"{_model_slug(p['model'])}/{pid}" if not p["model"].startswith("external/") else pid
                conn.execute(
                    """
                    INSERT OR REPLACE INTO bays
                      (bay_id, slot, label, role, capabilities, cart_id, agent_id, model, conv_id,
                       status, ticker, last_thought, auto_claim, runs_count, last_run_sec, hot_json,
                       team_id, is_tower, hold_gate, local_only, fuel_preset, num_predict, tools_json, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', 'READY', ?, '', ?, 0, 0.0, '[]', ?, 0, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        pid, slot, p["label"], p["role"], p["capabilities"], p["cart_id"], agent_id, p["model"],
                        f"Loaded from Hangar ({p['model']} · {p['aircraft_class']}) — ready for takeoff",
                        int(p.get("auto_claim") or 0), team_id, eff_hold_gate, eff_local_only,
                        p["fuel_preset"], p["num_predict"], p["tools_json"], now,
                    ),
                )
                conn.commit()
            append_flight_log(pid, "LOADED", f"Loaded from Hangar into Bay {slot} ({p['model']}, hold_gate={eff_hold_gate}, local_only={eff_local_only})")
            self._send_json({"ok": True, "bay_id": pid, "slot": slot, "hold_gate": bool(eff_hold_gate), "local_only": bool(eff_local_only)}, 201)
            return

        # POST /api/bay/<bay_id>/park — Park a worker bay back into the Hangar (preserves profile, hold_gate, local_only & Membot cart!)
        m_park = re.match(r"^/api/bay/([^/]+)/park$", path)
        if m_park:
            bay_id = urllib.parse.unquote(m_park.group(1))
            if _is_tower_bay(bay_id):
                self._send_json({"error": "Controller's Chair bays cannot be parked in Hangar."}, 403)
                return
            with _DB_LOCK, get_db() as conn:
                brow = conn.execute("SELECT * FROM bays WHERE bay_id = ?", (bay_id,)).fetchone()
                if not brow:
                    self._send_json({"error": f"Bay '{bay_id}' not found"}, 404)
                    return
                b = dict(brow)
                conn.execute(
                    """
                    INSERT OR REPLACE INTO hangar
                      (pilot_id, label, role, capabilities, cart_id, model, aircraft_class,
                       fuel_preset, num_predict, tools_json, description, created_at, hold_gate, auto_claim, local_only)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        b["bay_id"], b["label"], b["role"], b.get("capabilities", "general"), b["cart_id"],
                        b.get("model", DEFAULT_MODEL), classify_aircraft(b.get("model", DEFAULT_MODEL))["badge"],
                        b.get("fuel_preset", "standard"), int(b.get("num_predict") or 1536),
                        b.get("tools_json") or "[]", f"Parked from Bay {b['slot']} (cart {b['cart_id']} preserved).", now,
                        int(b.get("hold_gate") or 0), int(b.get("auto_claim") or 0), int(b.get("local_only") or 0),
                    ),
                )
                conn.execute("DELETE FROM bays WHERE bay_id = ?", (bay_id,))
                conn.commit()
            self._send_json({"ok": True, "parked": bay_id, "message": f"Parked '{bay_id}' in Hangar (cart preserved, tarmac slot freed)."})
            return

        # POST /api/teams — Create or update a custom Team / Squadron (Team Builder!)
        if path == "/api/teams":
            label = str(body.get("label", "")).strip()
            tid = re.sub(r"[^a-zA-Z0-9._-]+", "-", str(body.get("team_id") or label).strip()).strip("-").lower()
            if not tid:
                self._send_json({"error": "Team label or team_id is required"}, 400)
                return
            desc = str(body.get("description", "")).strip()
            mode = str(body.get("mode", "auto")).strip().lower()
            if mode not in VALID_TEAM_MODES:
                mode = "auto"
            stages = [str(x).strip() for x in (body.get("stage_order") or []) if str(x).strip()]
            max_f = max(0, min(6, int(body.get("max_followups", 2))))
            with _DB_LOCK, get_db() as conn:
                conn.execute(
                    """
                    INSERT INTO teams (team_id, label, description, mode, stage_order_json, max_followups,
                                       active_cycle_id, cycle_hops, pending_bay_id, status, last_brief, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, '', 0, '', 'IDLE', '', ?)
                    ON CONFLICT(team_id) DO UPDATE SET
                        label = excluded.label,
                        description = excluded.description,
                        mode = excluded.mode,
                        stage_order_json = excluded.stage_order_json,
                        max_followups = excluded.max_followups,
                        updated_at = excluded.updated_at
                    """,
                    (tid, label or tid, desc, mode, json.dumps(stages), max_f, now),
                )
                for bid in stages:
                    conn.execute("UPDATE bays SET team_id = ?, updated_at = ? WHERE bay_id = ? AND is_tower = 0", (tid, now, bid))
                conn.commit()
            self._send_json({"ok": True, "team_id": tid, "stage_order": stages}, 201)
            return

        # POST /api/schedules — Add a recurring or one-shot Flight Schedule
        if path == "/api/schedules":
            tid = str(body.get("team_id", "ai-newsroom")).strip() or "ai-newsroom"
            label = str(body.get("label", "")).strip() or f"Scheduled {tid}"
            stype = str(body.get("schedule_type", "interval")).strip().lower()
            if stype not in ("interval", "daily", "once"):
                stype = "interval"
            ival = max(5, int(body.get("interval_min", 120) or 120))
            d_hhmm = str(body.get("daily_hhmm", "06:00")).strip()
            once_at = str(body.get("once_at", "")).strip()
            brief = str(body.get("brief", "")).strip()
            skip_u = 1 if body.get("skip_if_unchanged", True) else 0
            with _DB_LOCK, get_db() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO schedules (team_id, label, schedule_type, interval_min, daily_hhmm, once_at,
                                           brief, skip_if_unchanged, enabled, last_run_at, last_status, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, '', 'ARMED', ?)
                    """,
                    (tid, label, stype, ival, d_hhmm, once_at, brief, skip_u, now),
                )
                sid = cur.lastrowid
                conn.commit()
            self._send_json({"ok": True, "id": sid, "label": label}, 201)
            return

        # POST /api/schedules/<id>/toggle — Enable/disable a schedule
        m_stog = re.match(r"^/api/schedules/(\d+)/toggle$", path)
        if m_stog:
            sid = int(m_stog.group(1))
            with _DB_LOCK, get_db() as conn:
                conn.execute("UPDATE schedules SET enabled = ? WHERE id = ?", (1 if body.get("enabled") else 0, sid))
                conn.commit()
            self._send_json({"ok": True, "id": sid})
            return

        # POST /api/resources — add a scoped resource (URL, file, dir, tool, connector, note)
        if path == "/api/resources":
            scope_type = str(body.get("scope_type", "everyone")).strip().lower()
            if scope_type not in VALID_RESOURCE_SCOPES:
                self._send_json({"error": f"Invalid scope_type '{scope_type}'"}, 400)
                return
            scope_id = str(body.get("scope_id", "")).strip()
            kind = str(body.get("kind", "url")).strip().lower()
            if kind not in VALID_RESOURCE_KINDS:
                self._send_json({"error": f"Invalid kind '{kind}'"}, 400)
                return
            label = str(body.get("label", "")).strip()
            uri = str(body.get("uri", "")).strip()
            notes = str(body.get("notes", "")).strip()
            if not label or not uri:
                self._send_json({"error": "label and uri are required"}, 400)
                return
            with _DB_LOCK, get_db() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO resources (scope_type, scope_id, kind, label, uri, notes, enabled, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 1, ?)
                    """,
                    (scope_type, scope_id, kind, label, uri, notes, now),
                )
                rid = cur.lastrowid
                conn.commit()
            self._send_json({"ok": True, "id": rid, "label": label, "scope_type": scope_type, "scope_id": scope_id}, 201)
            return

        # POST /api/resources/<id>/toggle — enable/disable or change resource scope
        m_rtog = re.match(r"^/api/resources/(\d+)/toggle$", path)
        if m_rtog:
            rid = int(m_rtog.group(1))
            with _DB_LOCK, get_db() as conn:
                if "enabled" in body:
                    conn.execute("UPDATE resources SET enabled = ? WHERE id = ?", (1 if body["enabled"] else 0, rid))
                if "scope_type" in body and str(body["scope_type"]).lower() in VALID_RESOURCE_SCOPES:
                    conn.execute(
                        "UPDATE resources SET scope_type = ?, scope_id = ? WHERE id = ?",
                        (str(body["scope_type"]).lower(), str(body.get("scope_id", "")).strip(), rid),
                    )
                conn.commit()
            self._send_json({"ok": True, "id": rid})
            return

        # POST /api/hold-all — Master HOLD ALL / ABORT toggle in top ATC bar
        if path == "/api/hold-all":
            hold = bool(body.get("hold", not _GLOBAL_HOLD.is_set()))
            if hold:
                _GLOBAL_HOLD.set()
            else:
                _GLOBAL_HOLD.clear()
            self._send_json({"ok": True, "global_hold": _GLOBAL_HOLD.is_set()})
            return

        # POST /api/carts/create-missing — Preflight Hangar: create missing carts via Membot create_cartridge
        if path == "/api/carts/create-missing":
            req_cart = str(body.get("cart_id", "")).strip()
            targets: list[tuple[str, str]] = []
            with _DB_LOCK, get_db() as conn:
                rows = conn.execute("SELECT bay_id, label, role, cart_id FROM bays WHERE is_tower = 0").fetchall()
            for r in rows:
                cid = (r["cart_id"] or "").strip()
                if not cid:
                    continue
                if req_cart and cid != req_cart:
                    continue
                if not resolve_cart_file(cid):
                    targets.append((cid, f"Memport worker cartridge for {r['label']} (bay={r['bay_id']}, role={r['role']})."))
            results = []
            for cid, brief in targets:
                try:
                    results.append(BRIDGE.create_and_mount_cart(cid, briefing=brief))
                except Exception as exc:
                    results.append({"cart_id": cid, "ok": False, "message": str(exc)})
            self._send_json({"ok": all(r.get("ok") for r in results), "created": results})
            return

        # POST /api/team/<team_id>/hold-the-presses — Preemptive Priority-0 interrupt & stash current work!
        m_htp = re.match(r"^/api/team/([^/]+)/hold-the-presses$", path)
        if m_htp:
            tid = urllib.parse.unquote(m_htp.group(1))
            brief = str(body.get("brief") or "").strip()
            if not brief:
                self._send_json({"error": "Breaking brief is required for Hold the Presses!"}, 400)
                return
            try:
                res = trigger_hold_the_presses(
                    tid,
                    brief,
                    steps_text=str(body.get("steps_text") or ""),
                    raw_items=body.get("items") if isinstance(body.get("items"), list) else None,
                    created_by=auth_caller,
                )
                self._send_json(res, 201)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 400)
            return

        # POST /api/team/<team_id>/resume-stash & /discard-stash
        m_rst = re.match(r"^/api/team/([^/]+)/resume-stash$", path)
        if m_rst:
            tid = urllib.parse.unquote(m_rst.group(1))
            self._send_json(resume_stashed_work(tid))
            return

        m_dst = re.match(r"^/api/team/([^/]+)/discard-stash$", path)
        if m_dst:
            tid = urllib.parse.unquote(m_dst.group(1))
            self._send_json(discard_stashed_work(tid))
            return

        # POST /api/tasklists — Create a multi-step Team/Agent Assignment Checklist
        if path == "/api/tasklists":
            tid = str(body.get("team_id") or "").strip()
            title = str(body.get("title") or "").strip() or "Team Assignment Checklist"
            try:
                tl = create_tasklist(
                    team_id=tid,
                    title=title,
                    steps_text=str(body.get("steps_text") or ""),
                    raw_items=body.get("items") if isinstance(body.get("items"), list) else None,
                    priority=int(body.get("priority") or 1),
                    is_htp=bool(body.get("is_htp", False)),
                    created_by=auth_caller,
                    auto_start=bool(body.get("auto_start", True)),
                )
                self._send_json({"ok": True, "tasklist": tl}, 201)
            except ValueError as exc:
                self._send_json({"error": str(exc)}, 400)
            return

        # POST /api/tasklists/<id>/action — pause | resume | stash | cancel
        m_tla = re.match(r"^/api/tasklists/(\d+)/action$", path)
        if m_tla:
            tl_id = int(m_tla.group(1))
            act = str(body.get("action") or "").strip().lower()
            status_map = {"pause": "paused", "resume": "active", "start": "active", "stash": "stashed", "cancel": "cancelled"}
            if act not in status_map:
                self._send_json({"error": f"Unknown action '{act}'"}, 400)
                return
            new_st = status_map[act]
            with _DB_LOCK, get_db() as conn:
                conn.execute("UPDATE tasklists SET status = ?, updated_at = ? WHERE id = ?", (new_st, now, tl_id))
                if new_st == "active":
                    conn.execute("UPDATE tasklist_items SET status = 'pending', updated_at = ? WHERE tasklist_id = ? AND status IN ('stashed', 'error')", (now, tl_id))
                elif new_st == "stashed":
                    conn.execute("UPDATE tasklist_items SET status = 'stashed', updated_at = ? WHERE tasklist_id = ? AND status IN ('pending', 'waiting_gate')", (now, tl_id))
                conn.commit()
            self._send_json({"ok": True, "id": tl_id, "status": new_st})
            return

        # POST /api/tasklists/item/<id>/clear-gate — Release a per-step 🚦 Hold at Gate checkpoint!
        m_tlg = re.match(r"^/api/tasklists/item/(\d+)/clear-gate$", path)
        if m_tlg:
            item_id = int(m_tlg.group(1))
            with _DB_LOCK, get_db() as conn:
                conn.execute(
                    "UPDATE tasklist_items SET hold_gate = -1, status = 'pending', updated_at = ? WHERE id = ? AND status = 'waiting_gate'",
                    (now, item_id),
                )
                conn.commit()
            self._send_json({"ok": True, "item_id": item_id, "status": "pending", "gate_cleared_by": auth_caller})
            return

        # POST /api/team/<team_id>/launch — launch a full Team cycle
        m_tl = re.match(r"^/api/team/([^/]+)/launch$", path)
        if m_tl:
            tid = urllib.parse.unquote(m_tl.group(1))
            brief = str(body.get("brief", "")).strip()
            principal = auth_caller
            fp = body.get("fuel_preset")
            np_raw = body.get("num_predict")
            np_ov = resolve_fuel_tokens(fp, np_raw)[1] if (fp or np_raw) else None
            ok, msg = launch_team_cycle(tid, brief=brief, num_predict_override=np_ov, principal=principal, caller_role=auth_role)
            self._send_json({"ok": ok, "team_id": tid, "message": msg}, 202 if ok else 409)
            return

        # POST /api/team/<team_id>/settings — update Masthead & Optional Shared Team Blackboard Cart
        m_tset = re.match(r"^/api/team/([^/]+)/settings$", path)
        if m_tset:
            tid = urllib.parse.unquote(m_tset.group(1))
            created_res = None
            with _DB_LOCK, get_db() as conn:
                trow = conn.execute("SELECT * FROM teams WHERE team_id = ?", (tid,)).fetchone()
                if not trow:
                    self._send_json({"error": f"Team '{tid}' not found"}, 404)
                    return
                if "masthead" in body:
                    conn.execute(
                        "UPDATE teams SET masthead = ?, updated_at = ? WHERE team_id = ?",
                        (str(body.get("masthead") or "").strip()[:120], now, tid),
                    )
                if "shared_cart_id" in body:
                    scid = re.sub(r"[^a-zA-Z0-9._-]+", "-", str(body.get("shared_cart_id") or "").strip()).strip("-").lower()
                    conn.execute(
                        "UPDATE teams SET shared_cart_id = ?, updated_at = ? WHERE team_id = ?",
                        (scid, now, tid),
                    )
                conn.commit()
                updated = dict(conn.execute("SELECT * FROM teams WHERE team_id = ?", (tid,)).fetchone())
            scid_now = (updated.get("shared_cart_id") or "").strip()
            if scid_now and body.get("create_cart") and not resolve_cart_file(scid_now):
                try:
                    created_res = BRIDGE.create_and_mount_cart(
                        scid_now,
                        briefing=f"Shared Team Blackboard cartridge for Memport team '{updated['label']}' ({tid}).",
                    )
                except Exception as exc:
                    created_res = {"ok": False, "cart_id": scid_now, "message": str(exc)}
            self._send_json({
                "ok": True,
                "team_id": tid,
                "masthead": updated.get("masthead", ""),
                "shared_cart_id": scid_now,
                "created_cart": created_res,
            })
            return

        # POST /api/team/<team_id>/mode — change team mode (manual | auto | autopilot) & max_followups
        m_tm = re.match(r"^/api/team/([^/]+)/mode$", path)
        if m_tm:
            tid = urllib.parse.unquote(m_tm.group(1))
            mode = str(body.get("mode", "")).strip().lower()
            if mode and mode not in VALID_TEAM_MODES:
                self._send_json({"error": f"Invalid mode '{mode}'. Use manual, auto, or autopilot."}, 400)
                return
            with _DB_LOCK, get_db() as conn:
                if mode:
                    conn.execute("UPDATE teams SET mode = ?, updated_at = ? WHERE team_id = ?", (mode, now, tid))
                if "max_followups" in body:
                    mf = max(0, min(6, int(body["max_followups"])))
                    conn.execute("UPDATE teams SET max_followups = ?, updated_at = ? WHERE team_id = ?", (mf, now, tid))
                conn.commit()
            self._send_json({"ok": True, "team_id": tid, "mode": mode})
            return

        # POST /api/team/<team_id>/resume — clear Hold-at-Gate and launch pending bay (Operator only)
        m_tr = re.match(r"^/api/team/([^/]+)/resume$", path)
        if m_tr:
            tid = urllib.parse.unquote(m_tr.group(1))
            ok, msg = resume_team_gate(tid, controller=ctrl_badge)
            self._send_json({"ok": ok, "team_id": tid, "message": msg}, 202 if ok else 409)
            return

        # POST /api/team/<team_id>/wrap-up — TV Producer "Wrap it up!" cue (caps hops + tells crew to close cleanly)
        m_wu = re.match(r"^/api/team/([^/]+)/wrap-up$", path)
        if m_wu:
            tid = urllib.parse.unquote(m_wu.group(1))
            note = str(body.get("note", "")).strip() or (
                "[WRAP UP — PRODUCER SIGNAL] Stop exploring new tangents and do NOT request further follow-up hops. "
                "Synthesize what we have right now and hand straight to the final stage for a crisp closing wrap-up!"
            )
            target_bays: list[str] = []
            with _DB_LOCK, get_db() as conn:
                trow = conn.execute("SELECT * FROM teams WHERE team_id = ?", (tid,)).fetchone()
                if not trow:
                    self._send_json({"error": f"Team '{tid}' not found"}, 404)
                    return
                team = dict(trow)
                try:
                    stages = json.loads(team.get("stage_order_json") or "[]")
                except Exception:
                    stages = []
                # Max out cycle_hops so _advance_team_relay stops backward follow-ups and advances straight to finish
                conn.execute(
                    "UPDATE teams SET cycle_hops = max_followups, updated_at = ? WHERE team_id = ?",
                    (now, tid),
                )
                # Queue wrap-up cue for downstream stages (middle + final stage)
                target_bays = stages[1:] if len(stages) > 1 else stages
                for bid in target_bays:
                    conn.execute(
                        """
                        INSERT INTO comms (from_agent, to_agent, kind, condition, text, ref, status, created_at, updated_at)
                        VALUES ('managing-editor', ?, 'order', 'yellow', ?, ?, 'open', ?, ?)
                        """,
                        (bid, note, f"team:{tid}:wrap-up", now, now),
                    )
                conn.commit()
            for bid in target_bays:
                append_flight_log(bid, "WRAP_UP", f"Producer Wrap-Up signal queued for {tid} (follow-up hops capped)")
            self._send_json({"ok": True, "team_id": tid, "notified": target_bays, "message": f"🌀 Wrap-Up signal sent to {', '.join(target_bays)} — follow-up detours halted!"})
            return

        # POST /api/team/<team_id>/feeds — add an RSS/Atom feed (+ optional live probe)
        m_tf_add = re.match(r"^/api/team/([^/]+)/feeds$", path)
        if m_tf_add:
            tid = urllib.parse.unquote(m_tf_add.group(1))
            source = str(body.get("source", "")).strip()
            url = str(body.get("url", "")).strip()
            filter_ai = 1 if body.get("filter_ai") else 0
            do_probe = bool(body.get("probe", True))
            if not url:
                self._send_json({"error": "Feed URL is required"}, 400)
                return
            if not source:
                parsed_u = urllib.parse.urlparse(url)
                source = parsed_u.netloc.replace("www.", "") or "Custom Feed"
            probe_res = probe_rss_feed(url, filter_ai=bool(filter_ai)) if do_probe else {"ok": True}
            with _DB_LOCK, get_db() as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO team_feeds (team_id, source, url, filter_ai, enabled, created_at)
                    VALUES (?, ?, ?, ?, 1, ?)
                    """,
                    (tid, source, url, filter_ai, now),
                )
                conn.commit()
            self._send_json({"ok": True, "team_id": tid, "source": source, "url": url, "probe": probe_res}, 201)
            return

        # POST /api/team/<team_id>/feeds/<id>/toggle — enable/disable or toggle AI filter
        m_tf_tog = re.match(r"^/api/team/([^/]+)/feeds/(\d+)/toggle$", path)
        if m_tf_tog:
            tid = urllib.parse.unquote(m_tf_tog.group(1))
            fid = int(m_tf_tog.group(2))
            with _DB_LOCK, get_db() as conn:
                if "enabled" in body:
                    conn.execute("UPDATE team_feeds SET enabled = ? WHERE id = ? AND team_id = ?", (1 if body["enabled"] else 0, fid, tid))
                if "filter_ai" in body:
                    conn.execute("UPDATE team_feeds SET filter_ai = ? WHERE id = ? AND team_id = ?", (1 if body["filter_ai"] else 0, fid, tid))
                conn.commit()
            self._send_json({"ok": True, "team_id": tid, "id": fid})
            return

        # POST /api/team/<team_id>/ack — Principal acknowledges completion and officially releases Team task-lock!
        m_tack = re.match(r"^/api/team/([^/]+)/ack$", path)
        if m_tack:
            tid = urllib.parse.unquote(m_tack.group(1))
            principal = str(body.get("principal") or "Managing Editor").strip()[:60]
            tlabel = tid
            with _DB_LOCK, get_db() as conn:
                trow = conn.execute("SELECT label FROM teams WHERE team_id = ?", (tid,)).fetchone()
                if trow:
                    tlabel = trow["label"]
                conn.execute(
                    """
                    UPDATE teams
                       SET status = 'IDLE', locked_by = '', active_cycle_id = '',
                           pending_bay_id = '', autopilot_done = 0, updated_at = ?
                     WHERE team_id = ?
                    """,
                    (now, tid),
                )
                conn.commit()
            post_chat_message(
                tid,
                "Flight Control",
                f"✅ **{principal}** acknowledged completion and released **{tlabel}** back to `IDLE` (bays unlocked for new briefs & Job Tickets).",
                sender_kind="system",
            )
            self._send_json({"ok": True, "team_id": tid, "status": "IDLE", "released_by": principal})
            return

        # POST /api/team/<team_id>/park — Park an entire idle Team into the Team Hangar (frees all its tarmac bays!)
        m_tpark = re.match(r"^/api/team/([^/]+)/park$", path)
        if m_tpark:
            tid = urllib.parse.unquote(m_tpark.group(1))
            with _DB_LOCK, get_db() as conn:
                ok_p, msg_p, info_p = _park_team_in_conn(conn, tid, now)
                if not ok_p:
                    self._send_json({"error": msg_p}, 409)
                    return
                conn.commit()
            post_chat_message("tower-lounge", "Flight Control", msg_p, sender_kind="system")
            self._send_json({"ok": True, "message": msg_p, **info_p})
            return

        # POST /api/team/<team_id>/rollout — Roll a parked Team onto the tarmac (with optional atomic swap_out_team_ids!)
        m_troll = re.match(r"^/api/team/([^/]+)/rollout$", path)
        if m_troll:
            tid = urllib.parse.unquote(m_troll.group(1))
            swap_ids = body.get("swap_out_team_ids") if isinstance(body.get("swap_out_team_ids"), list) else []
            installed_models = list_ollama_models()
            with _DB_LOCK, get_db() as conn:
                ok_r, msg_r, info_r = _rollout_team_in_conn(conn, tid, swap_ids, installed_models, now)
                if not ok_r:
                    self._send_json({"error": msg_r, **info_r}, 409)
                    return
                conn.commit()
            post_chat_message("tower-lounge", "Flight Control", msg_r, sender_kind="system")
            self._send_json({"ok": True, "message": msg_r, **info_r})
            return

        # POST /api/team/<team_id>/stop — abort active cycle cleanly & release lock
        m_ts = re.match(r"^/api/team/([^/]+)/stop$", path)
        if m_ts:
            tid = urllib.parse.unquote(m_ts.group(1))
            with _DB_LOCK, get_db() as conn:
                conn.execute(
                    "UPDATE teams SET status = 'IDLE', locked_by = '', active_cycle_id = '', pending_bay_id = '', updated_at = ? WHERE team_id = ?",
                    (now, tid),
                )
                conn.commit()
            self._send_json({"ok": True, "team_id": tid, "status": "IDLE"})
            return

        # POST /api/bays — Dock a new worker agent into an open slot (up to 10 worker bays)
        if path == "/api/bays":
            label = str(body.get("label", "")).strip()
            bay_id = re.sub(r"[^a-zA-Z0-9._-]+", "-", str(body.get("bay_id") or label).strip()).strip("-").lower()
            if not bay_id:
                self._send_json({"error": "bay_id or label is required"}, 400)
                return
            if _is_tower_bay(bay_id):
                self._send_json({"error": f"'{bay_id}' is a protected Controller's Chair bay."}, 403)
                return
            role = str(body.get("role", "generalist")).strip().lower() or "generalist"
            capabilities = str(body.get("capabilities", f"{role},general")).strip()
            cart_id = str(body.get("cart_id") or f"bay-{bay_id}").strip()
            model = str(body.get("model") or DEFAULT_MODEL).strip()
            team_id = str(body.get("team_id", "")).strip()
            auto_claim = 1 if body.get("auto_claim") else 0
            fp, np_tok = resolve_fuel_tokens(body.get("fuel_preset"), body.get("num_predict"))
            agent_id = f"{_model_slug(model)}/{bay_id}" if not model.startswith("external/") else bay_id
            with _DB_LOCK, get_db() as conn:
                count = conn.execute("SELECT COUNT(*) FROM bays WHERE is_tower = 0").fetchone()[0]
                existing_bay = conn.execute("SELECT slot, hold_gate, local_only FROM bays WHERE bay_id = ?", (bay_id,)).fetchone()
                if not existing_bay and count >= 10:
                    self._send_json({"error": "All 10 worker flight bays are occupied. Clear a bay first."}, 409)
                    return
                max_slot = conn.execute("SELECT COALESCE(MAX(slot), 0) FROM bays WHERE is_tower = 0").fetchone()[0]
                slot = int(existing_bay["slot"]) if (existing_bay and existing_bay["slot"]) else int(body.get("slot", max_slot + 1))
                eff_hg = max(int(existing_bay["hold_gate"] or 0) if existing_bay else 0, 1 if body.get("hold_gate") else 0)
                eff_lo = max(int(existing_bay["local_only"] or 0) if existing_bay else 0, 1 if body.get("local_only") else 0)
                conn.execute(
                    """
                    INSERT OR REPLACE INTO bays
                      (bay_id, slot, label, role, capabilities, cart_id, agent_id, model, conv_id,
                       status, ticker, last_thought, auto_claim, runs_count, last_run_sec, hot_json,
                       team_id, is_tower, hold_gate, local_only, fuel_preset, num_predict, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', 'READY', ?, '', ?, 0, 0.0, '[]', ?, 0, ?, ?, ?, ?, ?)
                    """,
                    (
                        bay_id,
                        slot,
                        label or bay_id,
                        role,
                        capabilities,
                        cart_id,
                        agent_id,
                        model,
                        f"Docked ({model} · {fp} {np_tok} tok) — ready for takeoff",
                        auto_claim,
                        team_id,
                        eff_hg,
                        eff_lo,
                        fp,
                        np_tok,
                        now,
                    ),
                )
                conn.commit()
            append_flight_log(bay_id, "DOCKED", f"Docked into bay slot {slot} (model={model}, cart={cart_id}, fuel={fp}/{np_tok})")
            self._send_json({"ok": True, "bay_id": bay_id, "slot": slot}, 201)
            return

        # POST /api/cloudflare/settings — Update Auto-Dispatch, Neuron Soft-Cap, Offload Model, or hot-reload .env
        if path == "/api/cloudflare/settings":
            reloaded = None
            if body.get("reload_env"):
                reloaded = load_local_env(override=True)
            cfg = save_cf_settings(body)
            self._send_json({
                "ok": True,
                "settings": cfg,
                "neurons": get_daily_neuron_usage(),
                "reloaded": reloaded,
            })
            return

        # POST /api/cloudflare/test — Live Workers AI connectivity & latency test (never exposes token!)
        if path == "/api/cloudflare/test":
            load_local_env(override=False)
            test_model = str(body.get("model") or CF_DEFAULT_OFFLOAD_MODEL).strip()
            if not test_model.startswith("cf/"):
                test_model = "cf/" + test_model
            try:
                reply, _, meta = call_cloudflare_pilot(
                    "Reply in 8 words or fewer confirming Cloudflare Workers AI is online for Memport ATC.",
                    model=test_model,
                    system="You are a concise aviation radio check responder.",
                    num_predict=48,
                    timeout=35,
                )
                self._send_json({
                    "ok": True,
                    "model": test_model,
                    "reply": reply,
                    "elapsed_sec": meta.get("elapsed_sec"),
                    "neurons_est": meta.get("neurons_est"),
                    "neurons": get_daily_neuron_usage(),
                })
            except Exception as exc:
                self._send_json({"ok": False, "model": test_model, "error": str(exc)}, 502)
            return

        # POST /api/cloudflare/pin — Pin or unpin any live Cloudflare Workers AI model into the bay model dropdowns
        if path == "/api/cloudflare/pin":
            mdl = str(body.get("model") or "").strip()
            pinned = bool(body.get("pinned", True))
            if not mdl:
                self._send_json({"error": "model is required"}, 400)
                return
            pinned_list = set_pinned_cf_model(mdl, pinned=pinned)
            self._send_json({
                "ok": True,
                "model": mdl if mdl.startswith("cf/") else f"cf/{mdl}",
                "pinned": pinned,
                "pinned_models": pinned_list,
                "models": get_active_cf_models(),
            })
            return

        # POST /api/cloudflare/simulate-429 — Arm or disarm a one-shot simulated 429 quota error to live-test Fallback Cascade
        if path == "/api/cloudflare/simulate-429":
            global _SIMULATE_CF_429
            if "armed" in body:
                _SIMULATE_CF_429 = bool(body.get("armed"))
            else:
                _SIMULATE_CF_429 = not _SIMULATE_CF_429
            self._send_json({
                "ok": True,
                "simulate_429_armed": _SIMULATE_CF_429,
                "neurons": get_daily_neuron_usage(),
            })
            return

        # POST /api/cloudflare/reset-gauge — Reset today's local neuron counter (handy after testing 429 failover)
        if path == "/api/cloudflare/reset-gauge":
            n_reset = reset_daily_neuron_usage()
            self._send_json({"ok": True, "neurons": n_reset})
            return

        # POST /api/cloudflare/imagine — Generate a Flux illustration directly into drafts/
        if path == "/api/cloudflare/imagine":
            load_local_env(override=False)
            prompt_txt = str(body.get("prompt") or "").strip()
            slug = str(body.get("slug") or "studio").strip()
            steps = int(body.get("steps") or 4)
            img_model = str(body.get("model") or CF_IMAGE_MODEL).strip() or CF_IMAGE_MODEL
            if not prompt_txt:
                self._send_json({"error": "prompt is required"}, 400)
                return
            try:
                res = call_cloudflare_image(prompt_txt, slug=slug, steps=steps, model=img_model)
                res["neurons"] = get_daily_neuron_usage()
                self._send_json(res, 201)
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 502)
            return

        # POST /api/bay/<bay_id>/config — update model / fuel / hold_gate / auto_claim / local_only / auto_dispatch live
        m_cfg = re.match(r"^/api/bay/([^/]+)/config$", path)
        if m_cfg:
            bay_id = urllib.parse.unquote(m_cfg.group(1))
            if _is_tower_bay(bay_id) and not bool(body.get("confirm_tower", False)):
                self._send_json(
                    {
                        "ok": False,
                        "requires_tower_confirm": True,
                        "error": f"'{bay_id}' is a Controller's Chair (ATC Tower) bay — confirm before altering ATC config.",
                    },
                    409,
                )
                return
            updates: dict[str, Any] = {}
            for k in ("label", "role", "capabilities", "cart_id", "model", "team_id"):
                if k in body and body[k] is not None:
                    updates[k] = str(body[k]).strip()
            if "auto_claim" in body:
                updates["auto_claim"] = 1 if body["auto_claim"] else 0
            if "hold_gate" in body:
                updates["hold_gate"] = 1 if body["hold_gate"] else 0
            if "local_only" in body:
                updates["local_only"] = 1 if body["local_only"] else 0
            if "auto_dispatch" in body:
                updates["auto_dispatch"] = 1 if body["auto_dispatch"] else 0
            if "aperture" in body and str(body["aperture"]).strip().lower() in MEMORY_APERTURES:
                updates["aperture"] = str(body["aperture"]).strip().lower()
            if "fuel_preset" in body or "num_predict" in body:
                fp, np_tok = resolve_fuel_tokens(body.get("fuel_preset"), body.get("num_predict"))
                updates["fuel_preset"] = fp
                updates["num_predict"] = np_tok
            if "tools" in body and isinstance(body["tools"], list):
                clean_tools = [str(x).strip() for x in body["tools"] if str(x).strip() in ALL_PILOT_TOOLS]
                updates["tools_json"] = json.dumps(clean_tools)
            if "model" in updates and not updates["model"].startswith("external/"):
                updates["agent_id"] = f"{_model_slug(updates['model'])}/{bay_id}"
            update_bay_fields(bay_id, **updates)
            if "cart_id" in updates and updates["cart_id"]:
                try:
                    BRIDGE.ensure_mounted(updates["cart_id"])
                except Exception:
                    pass
            append_flight_log(bay_id, "CONFIG", f"Updated bay config: {updates}")
            self._send_json({"ok": True, "bay_id": bay_id, "updated": updates})
            return

        # POST /api/bay/<bay_id>/takeoff — launch real local Ollama pilot!
        m_to = re.match(r"^/api/bay/([^/]+)/takeoff$", path)
        if m_to:
            bay_id = urllib.parse.unquote(m_to.group(1))
            mission = str(body.get("mission", "")).strip()
            ticket_id = body.get("ticket_id")
            fp = body.get("fuel_preset")
            np_raw = body.get("num_predict")
            np_ov = resolve_fuel_tokens(fp, np_raw)[1] if (fp or np_raw) else None
            confirm_tower = bool(body.get("confirm_tower", False)) if auth_role == "operator" else False
            if _is_tower_bay(bay_id) and not confirm_tower:
                self._send_json(
                    {
                        "ok": False,
                        "requires_tower_confirm": True,
                        "bay_id": bay_id,
                        "message": f"Are you sure you want to send Controller's Chair '{bay_id}' on this task instead of minding the store?",
                    },
                    409,
                )
                return
            ok, msg = launch_bay_flight(
                bay_id,
                mission=mission,
                ticket_id=int(ticket_id) if ticket_id else None,
                num_predict_override=np_ov,
                override_hold=(bool(body.get("override_hold", False)) if auth_role == "operator" else False),
                confirm_tower=confirm_tower,
                upgrade_on_retry=bool(body.get("upgrade_on_retry", False)),
                controller=ctrl_badge,
                caller_role=auth_role,
                clear_gate=(bool(body.get("clear_gate", False)) if auth_role == "operator" else False),
                trigger="manual",
            )
            self._send_json({"ok": ok, "bay_id": bay_id, "message": msg, "requires_gate_clear": (not ok and "Hold-at-Gate" in msg)}, 202 if ok else 409)
            return

        # POST /api/bay/<bay_id>/refuel-retry — 1-click Fuel bump (brief->standard->feature->deep) & relaunch after FUEL_CAP!
        m_rf = re.match(r"^/api/bay/([^/]+)/refuel-retry$", path)
        if m_rf:
            bay_id = urllib.parse.unquote(m_rf.group(1))
            with _DB_LOCK, get_db() as conn:
                brow = conn.execute("SELECT fuel_preset, num_predict FROM bays WHERE bay_id = ?", (bay_id,)).fetchone()
                if not brow:
                    self._send_json({"ok": False, "error": f"Bay '{bay_id}' not found"}, 404)
                    return
                cur_fp, _ = resolve_fuel_tokens(brow["fuel_preset"], brow["num_predict"])
                cap_info = _BAY_FUEL_CAPPED.pop(bay_id, None) or {}
                target_fp = str(body.get("fuel_preset") or _next_fuel_preset(cur_fp)).strip().lower()
                if target_fp not in FUEL_PRESETS:
                    target_fp = _next_fuel_preset(cur_fp)
                target_tok = FUEL_PRESETS[target_fp]
                conn.execute(
                    "UPDATE bays SET fuel_preset = ?, num_predict = ?, updated_at = ? WHERE bay_id = ?",
                    (target_fp, target_tok, now, bay_id),
                )
                conn.commit()
            retry_mission = str(body.get("mission") or cap_info.get("last_mission") or "").strip()
            ok, msg = launch_bay_flight(
                bay_id,
                mission=retry_mission,
                num_predict_override=target_tok,
                override_hold=(bool(body.get("override_hold", False)) if auth_role == "operator" else False),
                controller=ctrl_badge,
                caller_role=auth_role,
                clear_gate=(bool(body.get("clear_gate", False)) if auth_role == "operator" else False),
                trigger="refuel_retry",
            )
            self._send_json(
                {
                    "ok": ok,
                    "bay_id": bay_id,
                    "fuel_preset": target_fp,
                    "num_predict": target_tok,
                    "message": f"⛽ Refueled {bay_id} → {target_fp} ({target_tok} tok) & relaunched!" if ok else msg,
                },
                202 if ok else 409,
            )
            return

        # POST /api/bay/<bay_id>/save-trail — imprint latest flight footsteps as a reusable Playbook/Trace into personal cart
        m_st = re.match(r"^/api/bay/([^/]+)/save-trail$", path)
        if m_st:
            bay_id = urllib.parse.unquote(m_st.group(1))
            steps = get_latest_flight_trail(bay_id)
            if not steps:
                self._send_json({"ok": False, "error": f"No flight trail recorded yet for '{bay_id}'"}, 404)
                return
            with _DB_LOCK, get_db() as conn:
                brow = conn.execute("SELECT * FROM bays WHERE bay_id = ?", (bay_id,)).fetchone()
            if not brow:
                self._send_json({"ok": False, "error": f"Bay '{bay_id}' not found"}, 404)
                return
            bay = dict(brow)
            cart_id = bay.get("cart_id") or bay_id
            lines = [f"[TRACE / PLAYBOOK | bay={bay_id} | model={bay.get('model')} | saved={now}]"]
            for idx, st in enumerate(steps, 1):
                lines.append(f"{idx}. [{st['phase']}] ({st['created_at']}) {st['message']}")
                if st.get("detail") and st["phase"] in ("WEB_FETCH", "PRIMARY_READ", "WEATHER_FETCH"):
                    lines.append("   " + str(st["detail"])[:380].replace("\n", " | "))
            trace_text = "\n".join(lines)[:6000]
            try:
                imp_out = BRIDGE.imprint(
                    cart_id=cart_id,
                    text=trace_text,
                    agent_id=bay.get("agent_id") or bay_id,
                    tags=f"memport,trace,playbook,bay:{bay_id}",
                    reasoning="Reusable flight step trail (footprints) saved to personal cartridge by ATC.",
                    origin="agent",
                )
                append_flight_log(bay_id, "TRAIL_SAVED", f"Saved {len(steps)}-step playbook trace to {cart_id}", detail=imp_out)
                self._send_json({"ok": True, "bay_id": bay_id, "cart_id": cart_id, "steps": len(steps), "message": imp_out})
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 502)
            return

        # POST /api/bay/<bay_id>/land — mark landed / pause auto_claim
        m_land = re.match(r"^/api/bay/([^/]+)/land$", path)
        if m_land:
            bay_id = urllib.parse.unquote(m_land.group(1))
            update_bay_fields(bay_id, status="LANDED", auto_claim=0, ticker="Landed on ATC command")
            append_flight_log(bay_id, "LANDED", "Landed by ATC / Managing Editor")
            self._send_json({"ok": True, "bay_id": bay_id, "status": "LANDED"})
            return

        # POST /api/bay/<bay_id>/status — Operator: full status/metadata update; Agent: strictly ticker & last_thought ONLY!
        m_bay = re.match(r"^/api/bay/([^/]+)/status$", path)
        if m_bay:
            bay_id = urllib.parse.unquote(m_bay.group(1))
            if auth_role != "operator":
                _AGENT_STATUS_ALLOWED = frozenset({"ticker", "last_thought"})
                disallowed = sorted(k for k in body.keys() if k not in _AGENT_STATUS_ALLOWED)
                if disallowed:
                    self._require_operator(auth_role, f"POST {path} updating restricted field(s): {', '.join(disallowed)}")
                    return
                updates = {k: str(body[k])[:500] for k in ("ticker", "last_thought") if k in body}
            else:
                updates = {}
                for k in ("label", "role", "capabilities", "cart_id", "agent_id", "model", "conv_id", "ticker", "last_thought"):
                    if k in body:
                        updates[k] = body[k]
                if "status" in body:
                    updates["status"] = str(body["status"]).upper()
                if "hot_topics" in body:
                    updates["hot_json"] = json.dumps(body["hot_topics"], ensure_ascii=False)
            if updates:
                update_bay_fields(bay_id, **updates)
            self._send_json({"ok": True, "bay_id": bay_id, "updated_fields": sorted(updates.keys()), "updated_at": now})
            return

        # POST /api/comms — push an intra-agent message or [Encourage]/[Elaborate]/[Order]
        if path == "/api/comms":
            from_agent = (str(body.get("from_agent") or auth_caller).strip() or auth_caller) if auth_role == "operator" else auth_caller
            to_agent = str(body.get("to_agent", "all")).strip() or "all"
            kind = str(body.get("kind", "message")).strip().lower()
            condition = str(body.get("condition", "green")).strip().lower()
            if condition not in VALID_CONDITIONS:
                condition = "green"
            text = str(body.get("text", "")).strip()
            ref = str(body.get("ref", "")).strip()
            reply_to = body.get("reply_to")
            auto_takeoff = bool(body.get("auto_takeoff", False))
            if not text:
                if kind == "encourage":
                    text = "[ENCOURAGE] Strong trajectory — keep going deeper along this line of inquiry."
                elif kind == "elaborate":
                    text = "[ELABORATE] Broaden scope sideways — explore adjacent angles, counterpoints, and industry links."
                else:
                    self._send_json({"error": "text is required"}, 400)
                    return
            with _DB_LOCK, get_db() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO comms (from_agent, to_agent, kind, condition, text, ref, status, reply_to, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'open', ?, ?, ?)
                    """,
                    (from_agent, to_agent, kind, condition, text, ref, reply_to, now, now),
                )
                msg_id = cur.lastrowid
                conn.commit()
            launched = False
            launch_msg = ""
            if auto_takeoff and to_agent != "all":
                fp = body.get("fuel_preset")
                np_raw = body.get("num_predict")
                np_ov = resolve_fuel_tokens(fp, np_raw)[1] if (fp or np_raw) else None
                if to_agent.startswith("team:"):
                    tid = to_agent[len("team:") :].strip()
                    launched, launch_msg = launch_team_cycle(tid, brief="", num_predict_override=np_ov, principal=auth_caller, caller_role=auth_role)
                elif not _is_tower_bay(to_agent):
                    launched, launch_msg = launch_bay_flight(to_agent, num_predict_override=np_ov, controller=ctrl_badge, caller_role=auth_role, clear_gate=False, trigger="comms_cue")
            self._send_json(
                {
                    "ok": True,
                    "id": msg_id,
                    "to_agent": to_agent,
                    "kind": kind,
                    "launched": launched,
                    "launch_message": launch_msg,
                    "created_at": now,
                },
                201,
            )
            return

        # POST /api/comms/<id>/ack
        m_ack = re.match(r"^/api/comms/(\d+)/ack$", path)
        if m_ack:
            cid = int(m_ack.group(1))
            new_status = str(body.get("status", "resolved")).strip().lower()
            if new_status not in ("open", "ack", "resolved"):
                new_status = "resolved"
            with _DB_LOCK, get_db() as conn:
                conn.execute("UPDATE comms SET status = ?, updated_at = ? WHERE id = ?", (new_status, now, cid))
                conn.commit()
            self._send_json({"ok": True, "id": cid, "status": new_status})
            return

        # POST /api/tickets — post a new Job Ticket
        if path == "/api/tickets":
            created_by = auth_caller
            capability = str(body.get("capability", "any")).strip().lower() or "any"
            condition = str(body.get("condition", "green")).strip().lower()
            if condition not in VALID_CONDITIONS:
                condition = "green"
            title = str(body.get("title", "")).strip()
            t_body = str(body.get("body", "")).strip() or title
            ref = str(body.get("ref", "")).strip()
            if not title:
                self._send_json({"error": "title is required"}, 400)
                return
            with _DB_LOCK, get_db() as conn:
                cur = conn.execute(
                    """
                    INSERT INTO tickets (created_by, capability, condition, title, body, ref, status, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'open', ?, ?)
                    """,
                    (created_by, capability, condition, title, t_body, ref, now, now),
                )
                tid = cur.lastrowid
                conn.commit()
            self._send_json({"ok": True, "id": tid, "status": "open", "created_at": now}, 201)
            return

        # POST /api/desk/notes — Save Managing Editor's private My Desk scratchpad notes (never exposed to agents!)
        if path == "/api/desk/notes":
            notes_txt = str(body.get("notes", ""))[:30000]
            with _DB_LOCK, get_db() as conn:
                conn.execute(
                    "INSERT OR REPLACE INTO kv_settings (k, v, updated_at) VALUES ('operator_desk_notes', ?, ?)",
                    (notes_txt, now),
                )
                conn.commit()
            self._send_json({"ok": True, "updated_at": now, "length": len(notes_txt)})
            return

        # POST /api/desk/dm-read — Mark agent DMs read up to last_id
        if path == "/api/desk/dm-read":
            last_id = int(body.get("last_id") or 0)
            with _DB_LOCK, get_db() as conn:
                if not last_id:
                    r = conn.execute("SELECT COALESCE(MAX(id), 0) FROM chat_messages WHERE channel = 'dm-managing-editor'").fetchone()
                    last_id = int(r[0]) if r else 0
                conn.execute(
                    "INSERT OR REPLACE INTO kv_settings (k, v, updated_at) VALUES ('operator_dm_read_id', ?, ?)",
                    (str(last_id), now),
                )
                conn.commit()
            self._send_json({"ok": True, "read_id": last_id})
            return

        # POST /api/desk/dm-reply — Send a DM from My Desk directly to an agent (and optionally trigger reply)
        if path == "/api/desk/dm-reply":
            target_bay = str(body.get("to_bay") or "").strip()
            text = str(body.get("text") or "").strip()
            sender = str(body.get("sender") or "Managing Editor").strip() or "Managing Editor"
            dispatch = bool(body.get("dispatch", True))
            if not text:
                self._send_json({"error": "text is required"}, 400)
                return
            mid = post_chat_message(
                "dm-managing-editor",
                sender,
                (f"@{target_bay} {text}" if target_bay and not text.startswith("@") else text),
                sender_kind="human",
                ref=(f"bay:{target_bay}" if target_bay else ""),
            )
            launched = False
            if dispatch and target_bay and not _is_tower_bay(target_bay):
                launched, _ = launch_bay_flight(
                    target_bay,
                    mission=f"[CHAT #dm-managing-editor DM from {sender}] {text}\nReply concisely and directly to {sender} in their private My Desk DM thread.",
                )
            self._send_json({"ok": True, "id": mid, "to_bay": target_bay, "launched": launched}, 201)
            return

        # POST /api/tickets/<id>/claim — atomic claim (+ optional staged pre-flight mission_note & immediate takeoff)
        m_claim = re.match(r"^/api/tickets/(\d+)/claim$", path)
        if m_claim:
            tid = int(m_claim.group(1))
            bay_id = str(body.get("bay_id", "")).strip()
            auto_launch = bool(body.get("auto_launch", True))
            mission_note = str(body.get("mission_note", "")).strip()
            if not bay_id:
                self._send_json({"error": "bay_id is required"}, 400)
                return
            if _is_tower_bay(bay_id) and not (bool(body.get("confirm_tower", False)) if auth_role == "operator" else False):
                self._send_json(
                    {
                        "ok": False,
                        "requires_tower_confirm": True,
                        "error": f"Are you sure you want to assign Controller's Chair '{bay_id}' to Ticket #{tid} instead of minding the store?",
                    },
                    409,
                )
                return
            with _DB_LOCK, get_db() as conn:
                cur = conn.execute(
                    "UPDATE tickets SET status = 'claimed', claimed_by = ?, updated_at = ? WHERE id = ? AND status IN ('open', 'paused')",
                    (bay_id, now, tid),
                )
                conn.commit()
                if cur.rowcount == 0:
                    self._send_json({"ok": False, "error": "Ticket already claimed or not found"}, 409)
                    return
            _CANCELLED_TICKETS.discard(tid)
            append_flight_log(
                bay_id,
                "TICKET_CLAIM",
                f"Claimed Job Ticket #{tid}" + (f" (+ staged steering note: {mission_note[:90]})" if mission_note else ""),
            )
            eff_mission = f"[STAGED PRE-FLIGHT STEERING NOTE FROM ATC] {mission_note}" if mission_note else ""
            launched, launch_msg = (
                launch_bay_flight(bay_id, mission=eff_mission, ticket_id=tid, controller=ctrl_badge, caller_role=auth_role, clear_gate=False, trigger="ticket_claim")
                if auto_launch else (False, "")
            )
            self._send_json({"ok": True, "id": tid, "claimed_by": bay_id, "launched": launched, "with_staged_note": bool(mission_note), "message": launch_msg})
            return

        # POST /api/tickets/<id>/pause — Pause or Resume a Job Ticket directly from its card (NEVER alters bays.hold_gate!)
        m_tpause = re.match(r"^/api/tickets/(\d+)/pause$", path)
        if m_tpause:
            tid = int(m_tpause.group(1))
            with _DB_LOCK, get_db() as conn:
                trow = conn.execute("SELECT * FROM tickets WHERE id = ?", (tid,)).fetchone()
                if not trow:
                    self._send_json({"error": f"Ticket #{tid} not found"}, 404)
                    return
                t = dict(trow)
                want_pause = bool(body["paused"]) if "paused" in body else (t["status"] != "paused")
                claimed_by = (t.get("claimed_by") or "").strip()
                if want_pause:
                    conn.execute(
                        "UPDATE tickets SET status = 'paused', updated_at = ? WHERE id = ?",
                        (now, tid),
                    )
                    if claimed_by and not _is_tower_bay(claimed_by):
                        conn.execute(
                            "UPDATE bays SET ticker = ?, updated_at = ? WHERE bay_id = ?",
                            (f"Ticket #{tid} paused from Job Board", now, claimed_by),
                        )
                    conn.commit()
                    if claimed_by:
                        append_flight_log(claimed_by, "TICKET_PAUSE", f"Ticket #{tid} paused from Job Board (bay hold_gate setting preserved).", level="WARN")
                    self._send_json({"ok": True, "id": tid, "status": "paused", "message": f"⏸ Ticket #{tid} paused"})
                else:
                    next_st = "claimed" if claimed_by else "open"
                    conn.execute(
                        "UPDATE tickets SET status = ?, updated_at = ? WHERE id = ?",
                        (next_st, now, tid),
                    )
                    conn.commit()
                    relaunched = False
                    relaunch_msg = ""
                    if claimed_by and bool(body.get("relaunch", True)):
                        _CANCELLED_TICKETS.discard(tid)
                        relaunched, relaunch_msg = launch_bay_flight(
                            claimed_by,
                            ticket_id=tid,
                            controller=ctrl_badge,
                            caller_role=auth_role,
                            clear_gate=False,
                            trigger="ticket_resume",
                        )
                    self._send_json({"ok": True, "id": tid, "status": next_st, "relaunched": relaunched, "relaunch_message": relaunch_msg, "message": f"▶ Ticket #{tid} resumed ({next_st})"})
            return

        # POST /api/tickets/<id>/update — Modify a Job Ticket (and optionally steer the assigned bay mid-flight!)
        m_tupd = re.match(r"^/api/tickets/(\d+)/update$", path)
        if m_tupd:
            tid = int(m_tupd.group(1))
            with _DB_LOCK, get_db() as conn:
                trow = conn.execute("SELECT * FROM tickets WHERE id = ?", (tid,)).fetchone()
                if not trow:
                    self._send_json({"error": f"Ticket #{tid} not found"}, 404)
                    return
                t = dict(trow)
                new_title = str(body.get("title", t["title"])).strip() or t["title"]
                new_body = str(body.get("body", t["body"])).strip() or new_title
                new_cap = str(body.get("capability", t["capability"])).strip().lower() or t["capability"]
                new_cond = str(body.get("condition", t["condition"])).strip().lower()
                if new_cond not in VALID_CONDITIONS:
                    new_cond = t["condition"]
                conn.execute(
                    "UPDATE tickets SET title = ?, body = ?, capability = ?, condition = ?, updated_at = ? WHERE id = ?",
                    (new_title, new_body, new_cap, new_cond, now, tid),
                )
                claimed_by = (t.get("claimed_by") or "").strip()
                steered = False
                if claimed_by and t["status"] in ("claimed", "paused") and bool(body.get("steer_live", True)):
                    conn.execute(
                        """
                        INSERT INTO comms (from_agent, to_agent, kind, condition, text, ref, status, created_at, updated_at)
                        VALUES ('managing-editor', ?, 'order', 'red', ?, ?, 'open', ?, ?)
                        """,
                        (claimed_by, f"[TICKET #{tid} MODIFIED] {new_title} — {new_body}", f"ticket:#{tid}", now, now),
                    )
                    steered = True
                conn.commit()
            if claimed_by:
                append_flight_log(claimed_by, "TICKET_UPDATE", f"Ticket #{tid} modified by ATC" + (" (+ live steering cue sent)" if steered else ""))
            self._send_json({"ok": True, "id": tid, "steered": steered, "message": f"✏️ Updated Ticket #{tid}" + (f" & sent steering cue to {claimed_by}" if steered else "")})
            return

        # POST /api/tickets/<id>/cancel — Kill a Job Ticket (or reopen=true to unassign & reassign to another bay!)
        m_tcancel = re.match(r"^/api/tickets/(\d+)/cancel$", path)
        if m_tcancel:
            tid = int(m_tcancel.group(1))
            reopen = bool(body.get("reopen", False))
            with _DB_LOCK, get_db() as conn:
                trow = conn.execute("SELECT * FROM tickets WHERE id = ?", (tid,)).fetchone()
                if not trow:
                    self._send_json({"error": f"Ticket #{tid} not found"}, 404)
                    return
                t = dict(trow)
                claimed_by = (t.get("claimed_by") or "").strip()
                if claimed_by:
                    _CANCELLED_TICKETS.add(tid)
                if reopen:
                    conn.execute(
                        "UPDATE tickets SET status = 'open', claimed_by = '', summary = '', result_ref = '', updated_at = ? WHERE id = ?",
                        (now, tid),
                    )
                    msg = f"↺ Reopened Ticket #{tid} — ready to assign to another pilot!"
                else:
                    conn.execute(
                        "UPDATE tickets SET status = 'cancelled', summary = 'Cancelled from Job Board by ATC', updated_at = ? WHERE id = ?",
                        (now, tid),
                    )
                    msg = f"✕ Killed Ticket #{tid}" + (f" (detached {claimed_by})" if claimed_by else "")
                if claimed_by and not _is_tower_bay(claimed_by):
                    conn.execute(
                        "UPDATE bays SET status = 'LANDED', ticker = ?, updated_at = ? WHERE bay_id = ?",
                        (f"Ticket #{tid} {'reopened' if reopen else 'killed'} by ATC", now, claimed_by),
                    )
                conn.commit()
            if claimed_by:
                clear_flight_progress(claimed_by)
                append_flight_log(claimed_by, "TICKET_CANCEL", msg, level="WARN")
            self._send_json({"ok": True, "id": tid, "status": "open" if reopen else "cancelled", "message": msg})
            return

        # POST /api/tickets/<id>/complete
        m_done = re.match(r"^/api/tickets/(\d+)/complete$", path)
        if m_done:
            tid = int(m_done.group(1))
            result_ref = str(body.get("result_ref", "")).strip()
            summary = str(body.get("summary", "")).strip()
            with _DB_LOCK, get_db() as conn:
                conn.execute(
                    "UPDATE tickets SET status = 'done', result_ref = ?, summary = ?, updated_at = ? WHERE id = ?",
                    (result_ref, summary, now, tid),
                )
                conn.commit()
            self._send_json({"ok": True, "id": tid, "status": "done"})
            return

        self._send_json({"error": f"Unknown POST route: {path}"}, 404)

    def do_DELETE(self) -> None:
        if not self._check_host_and_origin():
            return
        ident = self._require_auth()
        if not ident:
            return
        auth_role, _ = ident
        if not self._require_operator(auth_role, f"DELETE {self.path}"):
            return
        parsed = urllib.parse.urlparse(self.path)
        m_sdel = re.match(r"^/api/schedules/(\d+)$", parsed.path)
        if m_sdel:
            sid = int(m_sdel.group(1))
            with _DB_LOCK, get_db() as conn:
                conn.execute("DELETE FROM schedules WHERE id = ?", (sid,))
                conn.commit()
            self._send_json({"ok": True, "deleted_schedule_id": sid})
            return
        m_hdel = re.match(r"^/api/hangar/([^/]+)$", parsed.path)
        if m_hdel:
            pid = urllib.parse.unquote(m_hdel.group(1))
            with _DB_LOCK, get_db() as conn:
                conn.execute("DELETE FROM hangar WHERE pilot_id = ?", (pid,))
                conn.commit()
            self._send_json({"ok": True, "deleted_pilot_id": pid})
            return
        m_tdel = re.match(r"^/api/team/([^/]+)$", parsed.path)
        if m_tdel:
            tid = urllib.parse.unquote(m_tdel.group(1))
            if tid == "ai-newsroom":
                self._send_json({"error": "Default 'ai-newsroom' team cannot be deleted."}, 403)
                return
            with _DB_LOCK, get_db() as conn:
                conn.execute("UPDATE bays SET team_id = '' WHERE team_id = ?", (tid,))
                conn.execute("DELETE FROM teams WHERE team_id = ?", (tid,))
                conn.commit()
            self._send_json({"ok": True, "deleted_team_id": tid})
            return
        m_rdel = re.match(r"^/api/resources/(\d+)$", parsed.path)
        if m_rdel:
            rid = int(m_rdel.group(1))
            with _DB_LOCK, get_db() as conn:
                conn.execute("DELETE FROM resources WHERE id = ?", (rid,))
                conn.commit()
            self._send_json({"ok": True, "deleted_resource_id": rid})
            return
        m_tf_del = re.match(r"^/api/team/([^/]+)/feeds/(\d+)$", parsed.path)
        if m_tf_del:
            tid = urllib.parse.unquote(m_tf_del.group(1))
            fid = int(m_tf_del.group(2))
            with _DB_LOCK, get_db() as conn:
                conn.execute("DELETE FROM team_feeds WHERE id = ? AND team_id = ?", (fid, tid))
                conn.commit()
            self._send_json({"ok": True, "team_id": tid, "deleted_feed_id": fid})
            return
        m_del = re.match(r"^/api/bay/([^/]+)$", parsed.path)
        if m_del:
            bay_id = urllib.parse.unquote(m_del.group(1))
            if _is_tower_bay(bay_id):
                self._send_json({"error": f"'{bay_id}' is a protected Controller's Chair (ATC Tower) bay and cannot be undocked."}, 403)
                return
            with _DB_LOCK, get_db() as conn:
                conn.execute("DELETE FROM bays WHERE bay_id = ?", (bay_id,))
                conn.commit()
            self._send_json({"ok": True, "undocked": bay_id})
            return
        self._send_json({"error": f"Unknown DELETE route: {parsed.path}"}, 404)


class QuietThreadingHTTPServer(ThreadingHTTPServer):
    def handle_error(self, request: Any, client_address: Any) -> None:
        exc = sys.exc_info()[1]
        if isinstance(exc, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, TimeoutError)):
            return
        super().handle_error(request, client_address)


def main() -> int:
    parser = argparse.ArgumentParser(description="Proto-Memport v0.5.1 ATC Mission Control server.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--membot-url", default=DEFAULT_MEMBOT_URL)
    parser.add_argument("--ollama-url", default=DEFAULT_OLLAMA_URL)
    parser.add_argument("--print-tokens", action="store_true", help="Explicitly print raw Operator/Agent tokens to stdout (disabled by default to keep Docker/process logs secret-free).")
    args = parser.parse_args()

    global _SERVER_PORT_ACTIVE
    _SERVER_PORT_ACTIVE = args.port
    BRIDGE.url = args.membot_url
    init_db(DB_PATH)
    threading.Thread(target=_auto_claim_loop, args=(args.ollama_url,), daemon=True, name="auto-claim").start()
    threading.Thread(target=_scheduler_loop, args=(args.ollama_url,), daemon=True, name="flight-scheduler").start()
    threading.Thread(target=_ambient_room_loop, args=(args.ollama_url,), daemon=True, name="ambient-room").start()
    threading.Thread(target=_tasklist_runner_loop, args=(args.ollama_url,), daemon=True, name="tasklist-runner").start()

    srv = QuietThreadingHTTPServer((args.host, args.port), MemportHandler)
    display_host = "127.0.0.1" if args.host in ("0.0.0.0", "::", "") else args.host
    tok_file = write_runtime_token_file(display_host, args.port)
    print(f"Proto-Memport v0.9.11 ATC listening on http://{args.host}:{args.port}", flush=True)
    if _LEGACY_API_TOKEN_PROMOTED:
        print(
            "  WARNING    : Legacy MEMPORT_API_TOKEN was promoted to the full-authority OPERATOR token! "
            "Pre-upgrade MCP clients still holding it retain full Operator privileges. "
            "Set distinct MEMPORT_OPERATOR_TOKEN and MEMPORT_AGENT_TOKEN in .env to complete migration.",
            flush=True,
        )
    print(f"  Token File : {tok_file} (owner-only 0600 — tokens omitted from stdout/Docker logs)", flush=True)
    print(f"  Operator Tk: {MEMPORT_OPERATOR_TOKEN_SOURCE} (human/UI/full ATC authority; HttpOnly cookie)", flush=True)
    print(f"  Agent Token: {MEMPORT_AGENT_TOKEN_SOURCE} (least-privilege MCP/agent — cannot clear gates, HOLD ALL, or rewrite bay config/cart)", flush=True)
    if args.print_tokens:
        print(f"  Operator UI: http://{display_host}:{args.port}/?token={MEMPORT_OPERATOR_TOKEN}", flush=True)
        print(f"  Agent Raw  : {MEMPORT_AGENT_TOKEN}", flush=True)
    else:
        print(f"  Unlock UI  : Open operator_url from {tok_file} (or restart with --print-tokens locally)", flush=True)
    print(f"  Security   : fail-closed secret_guard=ON · Nonce CSP + img-src 'self'=ON · Dual-token RBAC=ON · Sanitized Markdown HTML=ON", flush=True)
    print(f"  Native MCP : http://{display_host}:{args.port}/mcp", flush=True)
    print(f"  Membot MCP : {BRIDGE.url}", flush=True)
    print(f"  Membraine  : {MEMBRAINE.sse_url} ({'ONLINE' if MEMBRAINE.check_health(force=True) else 'offline'})", flush=True)
    print(f"  Cloudflare : {'CONFIGURED' if cf_configured() else 'ready (set CF_ACCOUNT_ID + CF_API_TOKEN)'}", flush=True)
    print(f"  Ollama API : {args.ollama_url} (models: {', '.join(list_ollama_models(args.ollama_url))})", flush=True)
    print(f"  Cartridges : {CARTRIDGES_DIR}", flush=True)
    print(f"  Comms DB   : {DB_PATH}", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nProto-Memport stopped.", flush=True)
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

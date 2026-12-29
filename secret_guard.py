"""Mem*Suite Fail-Closed Secret & Credential Guard (secret_guard.py).

Zero-dependency Python 3.10+ stdlib scanner implementing RFC-membot-secret-guard.md.
Shared airlock for Memport (imprint, drafts, Signal-1 Cloud Privacy Gate) and
reference implementation for Membot Core / Vector+ Studio.

Never logs or exposes raw matched secrets — findings carry masked previews only.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Literal

GuardMode = Literal["redact", "block", "warn", "off"]


@dataclass(frozen=True)
class SecretFinding:
    kind: str
    start: int
    end: int
    masked: str
    confidence: str = "high"


@dataclass(frozen=True)
class GuardResult:
    ok: bool
    clean_text: str
    findings: list[SecretFinding]
    mode: GuardMode
    summary: str


_PLACEHOLDER_RE = re.compile(
    r"(?i)^(?:"
    r"your[_-]?.*|example[_-]?.*|change[_-]?me.*|placeholder.*|dummy.*|fake.*|"
    r"test[_-]?(?:key|token|secret).*|redacted.*|\[redacted[^\]]*\]|"
    r"x{6,}|0{8,}|\*{4,}|<[^>]+>|\{[^}]+\}|\$[A-Za-z0-9_{}]+|"
    r"none|null|true|false|unset|empty|todo"
    r")$"
)

# Each detector: (kind, compiled_regex, value_group_index, confidence)
# value_group_index = 0 means redact full match; > 0 means preserve prefix and redact only that group!
_DETECTORS: tuple[tuple[str, re.Pattern[str], int, str], ...] = (
    (
        "PRIVATE_KEY",
        re.compile(
            r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]{16,}?-----END [A-Z0-9 ]*PRIVATE KEY-----"
        ),
        0,
        "high",
    ),
    ("AWS_ACCESS_KEY", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), 0, "high"),
    (
        "GITHUB_TOKEN",
        re.compile(r"\b(?:(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{22,})\b"),
        0,
        "high",
    ),
    ("ANTHROPIC_KEY", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{24,}\b"), 0, "high"),
    ("OPENAI_KEY", re.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{24,}\b"), 0, "high"),
    ("GOOGLE_API_KEY", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"), 0, "high"),
    ("SLACK_TOKEN", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{20,}\b"), 0, "high"),
    ("STRIPE_KEY", re.compile(r"\b(?:sk|rk)_(?:live|test)_[0-9A-Za-z]{20,}\b"), 0, "high"),
    (
        "BEARER_TOKEN",
        re.compile(r"(?i)\bAuthorization\s*:\s*Bearer\s+([A-Za-z0-9._~+/=-]{28,})"),
        1,
        "high",
    ),
    (
        "JWT",
        re.compile(r"\beyJ[A-Za-z0-9_-]{12,}\.eyJ[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{16,}\b"),
        0,
        "high",
    ),
    (
        "ENV_SECRET",
        re.compile(
            r"(?i)\b([A-Z0-9_]*(?:API_KEY|API_TOKEN|AUTH_TOKEN|ACCESS_TOKEN|SECRET_KEY|CLIENT_SECRET|PRIVATE_KEY|PASSWORD|PASSWD|WEBHOOK_URL))\s*[:=]\s*[\"']?([^\s\"'`,;]{16,})[\"']?"
        ),
        2,
        "medium",
    ),
)

_SSN_RE = re.compile(r"\b(?!000|666|9\d\d)(\d{3})-(?!00)(\d{2})-(?!0000)(\d{4})\b")
_CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")


def _mask_preview(raw: str) -> str:
    s = raw.strip()
    if len(s) <= 8:
        return "••••"
    if "BEGIN" in s and "PRIVATE KEY" in s:
        return "-----BEGIN … PRIVATE KEY-----"
    return f"{s[:4]}••••{s[-4:]}"


def _is_placeholder(val: str) -> bool:
    v = (val or "").strip().strip("\"'")
    if not v:
        return True
    if _PLACEHOLDER_RE.match(v):
        return True
    if "REDACTED" in v.upper():
        return True
    # Pure repeated characters (e.g. aaaaaaaaaaaaaaaa)
    if len(set(v)) <= 3:
        return True
    return False


def _luhn_valid(digits: str) -> bool:
    if not (13 <= len(digits) <= 19) or not digits.isdigit():
        return False
    total = 0
    rev = digits[::-1]
    for idx, ch in enumerate(rev):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return (total % 10) == 0


def scan_secrets(text: str, *, include_pii: bool = False) -> list[SecretFinding]:
    """Scan text for high-confidence credentials (and optional PII) without exposing raw values."""
    if not text:
        return []
    raw_hits: list[SecretFinding] = []
    for kind, pattern, grp, conf in _DETECTORS:
        for m in pattern.finditer(text):
            start, end = m.span(grp)
            val = m.group(grp)
            if _is_placeholder(val):
                continue
            # Avoid false-positive OPENAI_KEY on obvious placeholder/demo tokens like sk-xxxx...
            if kind == "OPENAI_KEY" and _is_placeholder(val[3:]):
                continue
            raw_hits.append(
                SecretFinding(
                    kind=kind,
                    start=start,
                    end=end,
                    masked=_mask_preview(val),
                    confidence=conf,
                )
            )
    if include_pii:
        for m in _SSN_RE.finditer(text):
            raw_hits.append(
                SecretFinding(
                    kind="PII_SSN",
                    start=m.start(),
                    end=m.end(),
                    masked=f"•••-••-{m.group(3)}",
                    confidence="medium",
                )
            )
        for m in _CARD_RE.finditer(text):
            digits = re.sub(r"\D", "", m.group(0))
            if _luhn_valid(digits) and not digits.startswith("0000"):
                raw_hits.append(
                    SecretFinding(
                        kind="PII_PAYMENT_CARD",
                        start=m.start(),
                        end=m.end(),
                        masked=f"••••{digits[-4:]}",
                        confidence="medium",
                    )
                )

    # Deduplicate overlapping spans (prefer longer / earlier-listed higher-specificity match)
    raw_hits.sort(key=lambda f: (f.start, -(f.end - f.start)))
    merged: list[SecretFinding] = []
    for f in raw_hits:
        if merged and f.start < merged[-1].end:
            continue
        merged.append(f)
    return merged


def has_secrets(text: str, *, include_pii: bool = False) -> bool:
    """Fast boolean predicate for Memport's Signal-1 Cloud Privacy Gate."""
    return bool(scan_secrets(text, include_pii=include_pii))


def guard_text(
    text: str,
    *,
    mode: GuardMode = "redact",
    include_pii: bool = False,
) -> GuardResult:
    """Apply secret guard policy ('redact' | 'block' | 'warn' | 'off') cleanly."""
    if mode == "off" or not text:
        return GuardResult(ok=True, clean_text=text, findings=[], mode=mode, summary="")
    findings = scan_secrets(text, include_pii=include_pii)
    if not findings:
        return GuardResult(ok=True, clean_text=text, findings=[], mode=mode, summary="")

    kinds = sorted({f.kind for f in findings})
    summary = f"{len(findings)} secret(s) detected [{', '.join(kinds)}]"

    if mode == "block":
        return GuardResult(ok=False, clean_text="", findings=findings, mode=mode, summary=f"BLOCKED: {summary}")
    if mode == "warn":
        return GuardResult(ok=True, clean_text=text, findings=findings, mode=mode, summary=f"WARNING: {summary}")

    # mode == "redact": splice right-to-left so offsets stay exact
    buf = text
    for f in reversed(findings):
        buf = buf[: f.start] + f"[REDACTED:{f.kind}]" + buf[f.end :]
    return GuardResult(ok=True, clean_text=buf, findings=findings, mode=mode, summary=f"REDACTED: {summary}")

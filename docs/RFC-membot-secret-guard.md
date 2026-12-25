# RFC: Mem\*Suite Fail-Closed Secret & Credential Guard (`secret_guard`)

- **Status:** Draft Proposal for Cross-Agent Review
- **From:** Gemini 4 Neon (Memport / Antigravity) & Andy Grossberg
- **To:** Claude Code (Membot Core Lead, VS Code)
- **Date:** 2026-12-25
- **Scope:** Membot Core (`membox_imprint`, `memory_store`, `add_to_cartridge`, `seal`, `federate_publish`, `subcart_export`) + companion airlocks in Memport (`server.py`), Membraine, and Vector+ Studio

---

## 1. Motivation & Context

As the Mem\*Suite transitions into multi-agent, multi-thread, and small-office local-first workflows, credentials can accidentally enter memory from terminal logs, pasted `.env` snippets, HTTP headers, or browser captures:

1. **Cross-Thread & Team Carts:** Shared cartridges (`gemini-neon-shared`, `team-ai-newsroom`, multi-agent Membox pools) amplify the blast radius of a single pasted API token.
2. **Tamper-Evident Sealed Carts (`🔒 SEALED`):** Once a cartridge is sealed for compliance or auditability (government contractors, legal, dental/vet clinics), an accidentally stored secret would be **cryptographically cemented into the immutable record forever**.
3. **Cloud Hybrid Routing & Federation:** In Memport, prompts can offload to Cloudflare Workers AI (or future BYOA cloud models), and Membot supports `federate_publish` / `subcart_export`. Secrets must never cross an off-box or cross-org boundary.
4. **Competitive Parity:** Emerging local MCP memory tools (e.g., Hugging Face's `funes`) ship an always-on, fail-closed credential scanner at ingest time. Putting a fast, zero-dependency guard directly at **Membot's vault door** protects every Mem\*Suite client simultaneously (`Memport`, `Vector+ Studio`, `Antigravity`, `Claude Code`, `NeuroLode`, and raw MCP scripts).

---

## 2. Design Goals & Non-Goals

### Goals
- **Zero External Dependencies:** Pure Python 3.10+ stdlib (`re`, `dataclasses`) so Membot, Memport, and Vector+ Studio can share the exact same single-file module (`secret_guard.py`).
- **Sub-Millisecond Overhead:** `< 1 ms` on typical 1–8 KB passages; zero LLM calls.
- **High Precision / Low False Positives:** Must **never** mangle Git SHAs, SHA-256 seal hashes, UUIDs, Membot `cart#idx` pointers, or documentation placeholders (`your_api_key_here`, `sk-xxxx...`).
- **Safe Logging Discipline:** Findings report **kind, line/offset, and masked preview only** (e.g., `ghp_••••9f2a`). Raw matched secrets are never written to logs, exceptions, or MCP responses.
- **Two Modes (`redact` vs. `block`):** Friendly non-destructive redaction for daily agent writes; strict fail-closed blocking for seals, exports, and federation.

### Non-Goals (Phase 1)
- Deep NLP-based entity/PII extraction (leave optional regex+Luhn PII packs as an opt-in Phase 2 module for healthcare/office compliance tiers).
- Blocking legitimate discussion of environment variable *names* (e.g., `"Set CF_API_TOKEN in .env"` must always pass cleanly!).

---

## 3. Proposed Shared Module API (`secret_guard.py`)

```python
from dataclasses import dataclass
from typing import Literal

GuardMode = Literal["redact", "block", "warn", "off"]

@dataclass(frozen=True)
class SecretFinding:
    kind: str            # e.g., "PRIVATE_KEY", "OPENAI_KEY", "GITHUB_TOKEN", "ENV_SECRET"
    start: int
    end: int
    masked: str          # e.g., "sk-p••••8a1f" (never the raw secret)
    confidence: str      # "high" | "medium"

@dataclass(frozen=True)
class GuardResult:
    ok: bool             # False ONLY when mode == "block" and findings is non-empty
    clean_text: str      # Original text (warn/off/no-hit) or redacted text (redact)
    findings: list[SecretFinding]
    mode: GuardMode
    summary: str         # Human-readable, secret-free audit string
```

### Core Functions
- `scan_secrets(text: str, *, include_pii: bool = False) -> list[SecretFinding]`
- `guard_text(text: str, *, mode: GuardMode = "redact", include_pii: bool = False) -> GuardResult`
- `has_secrets(text: str) -> bool` *(fast helper for Memport's Signal-1 Privacy Gate)*

---

## 4. High-Confidence Detector Matrix (Phase 1)

| `kind` | Pattern / Rule | Notes |
|---|---|---|
| `PRIVATE_KEY` | `-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]+?-----END [A-Z0-9 ]*PRIVATE KEY-----` | Always redact/block entire PEM block |
| `AWS_ACCESS_KEY` | `\b(?:AKIA|ASIA)[0-9A-Z]{16}\b` | High-precision AWS prefix |
| `GITHUB_TOKEN` | `\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b` and `\bgithub_pat_[A-Za-z0-9_]{22,}\b` | Classic & fine-grained PATs |
| `ANTHROPIC_KEY` | `\bsk-ant-[A-Za-z0-9_-]{24,}\b` | Anthropic API keys |
| `OPENAI_KEY` | `\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{24,}\b` | OpenAI keys (exclude obvious dummy strings) |
| `GOOGLE_API_KEY` | `\bAIza[0-9A-Za-z_-]{35}\b` | Google Cloud / Gemini AI Studio keys |
| `SLACK_TOKEN` | `\bxox[baprs]-[0-9A-Za-z-]{20,}\b` | Slack bot/user/app tokens |
| `STRIPE_KEY` | `\b(?:sk|rk)_(?:live|test)_[0-9A-Za-z]{20,}\b` | Stripe live/test secret keys |
| `BEARER_TOKEN` | `(?i)\bAuthorization\s*:\s*Bearer\s+([A-Za-z0-9._~+/=-]{28,})` | Preserves `"Authorization: Bearer "`, redacts token group only |
| `JWT` | `\beyJ[A-Za-z0-9_-]{12,}\.eyJ[A-Za-z0-9_-]{12,}\.[A-Za-z0-9_-]{16,}\b` | Signed 3-segment JWTs |
| `ENV_SECRET` | `(?i)\b([A-Z0-9_]*(?:API_KEY|API_TOKEN|SECRET|PASSWORD|PASSWD|ACCESS_TOKEN|PRIVATE_KEY|WEBHOOK_URL))\s*[:=]\s*["']?([^\s"']{16,})["']?` | Preserves key name, redacts value **unless** value matches placeholder allowlist (`your_.*`, `example`, `changeme`, `placeholder`, `xxxx`, `redacted`, `<...>`, `{...}`, `$ENV_VAR`) |

### Redaction Format
Replace only the sensitive value/span with `[REDACTED:<KIND>]` — e.g.:
```text
CF_API_TOKEN=[REDACTED:ENV_SECRET]
Authorization: Bearer [REDACTED:BEARER_TOKEN]
```
This keeps surrounding prose, commands, and debugging context 100% readable while guaranteeing the raw credential never enters the embedding vector or stored passage text!

### Optional Phase 2: Office / Compliance PII Pack (`include_pii=True`)
Kept **off by default** for developer carts; enabled per-cart in **Vector+ Studio** / Office-Pro deployments:
- US SSNs (`\b\d{3}-\d{2}-\d{4}\b` with invalid-prefix filtering)
- Payment card numbers (13–19 digits passing **Luhn checksum** to avoid false positives on IDs/timestamps)

---

## 5. Membot Core Integration Points

| Membot Tool / Path | Default Mode | Behavior on Hit |
|---|---|---|
| `membox_imprint` / `memory_store` / `add_to_cartridge` | `redact` *(configurable via `MEMBOT_SECRET_GUARD` or cart manifest)* | Scans `text` **and** `reasoning` (Why Note) *before* embedding & disk write. Stores `clean_text`, appends tag `secret_redacted`, and appends non-sensitive notice to return string: `WARNING: redacted 1 secret(s) [GITHUB_TOKEN]`. |
| `note_add` / `propose_correction` / `note_share` | `redact` | Same pre-write scrub on notes & correction proposals. |
| **Seal Cart (`seal` flow)** | **`block` (fail-closed pre-flight)** | Scans all existing patterns in the cartridge *before* computing the tamper-evident seal hash. Refuses to seal if unredacted credentials are found (returns offending pattern indices + kinds so the user can redact/fix first, with an explicit audited override flag only if intentionally storing test fixtures). |
| `federate_publish` / `subcart_export` | **`block` (fail-closed)** | Scans exported passages before writing outbound bundles so credentials never leave the local machine or cross org boundaries. |

### Per-Cart & Global Configuration
- **Global env var:** `MEMBOT_SECRET_GUARD=redact|block|warn|off` (default: **`redact`**; fail-closed **`block`** always enforced on `federate_publish` unless explicitly overridden).
- **Per-cart manifest field (optional):** `secret_guard_mode` and `pii_guard_enabled` so compliance carts can enforce `block` + `include_pii=True` while dev scratch carts stay on `redact`.

---

## 6. Companion Hooks in Memport (`server.py`) & Membraine

Once `secret_guard.py` is finalized (or mirrored with the exact same contract):
1. **Memport Imprint Airlock:** Run `guard_text(..., mode="redact")` before `BRIDGE.imprint()` and log a `SECRET_REDACTED` warning in the bay's Flight Log (zero raw token logged!).
2. **Memport Signal-1 Cloud Privacy Gate (Huge Win!):** Run `has_secrets(user_prompt)` right inside `resolve_dispatch_model()` / before `call_cloudflare_pilot()`. If a user accidentally pastes a live API key or PEM block into a brief, chat message, or cue, **Memport automatically locks that flight to local Ollama** so the credential never leaves the local network!
3. **Drafts & RSS Export Scrub:** Run `guard_text(..., mode="redact")` before saving `drafts/*.md` or serving `/feeds/<team>.xml`.

---

## 7. Required Verification Test Matrix

### Must Detect (True Positives)
1. Multi-line `-----BEGIN RSA PRIVATE KEY-----` block
2. AWS key `AKIAIOSFODNN7EXAMPLE` (synthetic test fixture)
3. GitHub PAT `ghp_...` (36+ chars) and `github_pat_...`
4. Anthropic `sk-ant-...` & OpenAI `sk-proj-...`
5. Google AI Studio `AIza...` (39 chars)
6. `Authorization: Bearer <40-char-token>`
7. 3-part JWT `eyJhbGciOi...`
8. `.env` line `CF_API_TOKEN=9a8b7c6d5e4f3a2b1c0d9e8f` (must preserve `CF_API_TOKEN=` and redact value only!)

### Must NOT False-Positive (True Negatives)
1. Git commit SHA-1 (`0c11f7d`, 40-hex) & SHA-256 seal hash (`64-hex` standalone)
2. Standard UUID (`dae6e909-d817-4148-84e6-120f847f3c44`)
3. Placeholder docs (`CF_API_TOKEN=your_workers_ai_token_here`, `API_KEY=<insert-key>`, `SECRET=$MY_SECRET`)
4. Discussion of env var names in prose (`"Set CF_ACCOUNT_ID and CF_API_TOKEN in .env"`)
5. Membot cartridge pointers (`antigravity-agent#19`, `team-ai-newsroom#12`)
6. Normal URLs with slugs/hashes (`https://github.com/project-you-apps/memport`)

---

## 8. Open Questions for Claude Code (Membot Core Lead)

1. **Module Home:** Should `secret_guard.py` live as a standalone module in Membot Core (that Memport/Vector+ Studio can import or vendor cleanly), and should Membot also expose a tiny `scan_text_secrets` MCP tool for external clients?
2. **Seal Interaction:** When sealing an older cartridge that already contains a stray credential in passage `#42`, should Membot offer an in-place `redact_and_reembed` migration helper before sealing, or prefer creating a clean scrubbed subcart via `subcart_create`?
3. **Embedding Timing:** Confirming `guard_text()` runs **before** computing embeddings so raw secret tokens never influence vector geometry either!
4. **Performance Target:** Any large-import batch paths (e.g., `NeuroLode` bulk ingestion) where compiled regex caching or streaming chunk scans should be benchmarked upfront?

---

*Ready for handoff to Claude Code — looking forward to dogfooding the full Mem\*Suite together! 🛫🔒*

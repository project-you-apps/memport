# 05 · Blueprints, Hangar, Resources & Tools

*← [04 · Memory & Concept Clusters](04-memory-and-concept-clusters.md) · [Wiki Home](../README.md) · Next: [06 · Native MCP & Hybrid Fleet →](06-mcp-api-and-hybrid-fleet.md)*

---

## 1. Team Hangars vs. 10 Active Flight Bays (`🏠 Hangar & Teams`)

Memport separates **storage** from the **active tarmac**:
- **10 Active Worker Bays** live on the tarmac so your workspace stays scannable and responsive.
- **Team Hangars (`🏠 Team Hangar`):** Store an **unlimited library of waiting teams** off the tarmac. Click **`🏠 Park Team`** on any idle Team Deck (or inside `🏠 Hangar & Teams`) to park the entire crew in one click — preserving every pilot's Membot cartridge, model, fuel, tool allowlist, **`🚦 Hold at Gate`** safety flag, RSS feeds, masthead, and scoped resources!
- **Live Slot-Fit & Atomic Team Swaps (`⇄ Swap`):** Every parked team shows exact tarmac capacity math (`Needs 6 bays · only 4/10 free`). Check one or more idle active teams to park and roll the incoming team onto the tarmac in **one atomic transaction** — Memport verifies `free_bays + freed_bays >= incoming_size` before moving a single bay (and refuses to park any running, holding, or task-locked team!).
- **Individual Solo Pilots (`✈ Solo Pilots`):** Holds an unlimited library of individual saved pilot profiles (`+ Load to Bay` / `🏠 Park`).
- **Aircraft-Class Badges:** Pilots are automatically rated by model weight (`🛩 C1 · Cessna` for 7B–8B / fast cloud scouts, `🚁 C2 · Heli` for 12B–24B, `✈ C3 · Heavy` for 27B–32B+, `🏛 C4 · Frontier` for external frontier models).

---

## 2. Eight Safety-First Mission Blueprints (`📋 Blueprints`)

Open **`🏠 Hangar & Teams → 📋 Blueprints`** to deploy a complete multi-agent team + scoped resources + safety gates in one click:

| Blueprint | Stages | Built-In Safety Defaults |
|---|---|---|
| **📰 AI Newsroom** | `Researcher → Analyst → Journalist` | Read-only RSS/web intake; local Markdown drafts + Masthead + RSS 2.0 broadcast |
| **📬 Personal Assistant & Inbox Organizer** | `Inbox Triager → Day Planner → Reply Drafter` | Read-only Gmail/Calendar triage, **`🔒 USER ONLY`** private rules, **`🚦 Hold at Gate` ARMED** before Reply Drafter |
| **🗂 Office Manager / Ops Desk** | `Ops Intake (Auto-Claim) → Docs Clerk → Status Reporter` | Shared `team-office-manager` blackboard, Drive/Sheets/OpenOffice slots, **`🚦 Hold at Gate` ARMED** before Status Reporter |
| **🧭 Repo Cartographer & Tribal-Memory Builder** | `Codebase Scout → Architecture Analyst → ADR Writer` | Read-only `repo_scan`, persistent `team-repo-memory` cart with Why Notes, **`🚦 Hold at Gate` ARMED** before doc export, **`🔒 USER ONLY`** secret rules |
| **🧠 Tech Radar → Concept Cluster Builder** | `ArXiv/HN/Web Scout → Benchmark Fact-Checker → CC Synthesizer` | Membraine prompt-injection scanning on primary sources → distills into permanent searchable `cc-tech-radar` Concept Cluster |
| **🔬 Polymath Research Colloquium (6-Agent Seminar)** | `Linguist → AI/ML → Physicist → Math → Music → PI Synthesizer` | Independent Round-1 anti-sycophancy memos, live **arXiv + OpenAlex (`paper_search`)** verified citations, Shared `team-polymath-lab` Blackboard, and **`🚦 Hold at Gate` ARMED** before PI Abstract Synthesis |
| **🛡️ PR Review & Security Regression Guardian** | `Diff & Stub Scout → Security & Invariant Auditor → PR Verdict & Fix Plan` | Strictly read-only `repo_scan` (git status/log/diff + heuristic scan for stubs/TODOs, `eval`/`exec`, `shell=True`, bare `except`, unsafe loads, XSS sinks — long token strings auto-redacted), **`🔒 USER ONLY`** secret exclusion, and **`🚦 Hold at Gate` ARMED** before PR Verdict export |
| **🚨 Incident Postmortem & Runbook Desk** | `Log & Timeline Triager → Root-Cause Analyst → Postmortem & Runbook Writer` | Read-only log/repo triage (`repo_scan` + `resources_read`), blameless timeline + verified root causes, Shared `team-ops-postmortem` Blackboard, and **`🚦 Hold at Gate` ARMED** before publishing Runbook/Postmortem |

> **Share Your Own Workflows:** Open **`🧩 Team Builder`** inside Hangar & Teams and click **`📋 Export JSON`** on any team to copy its complete config, pilots, feeds, and scoped resources as a reusable Blueprint JSON!

---

## 3. Scoped `📦 Resources` & Connectors

Click **`📦 Resources`** in the top bar to manage URLs, local workspace files/directories, tools, editorial rules, and MCP connector slots across 4 strict visibility scopes:
- **`🌐 EVERYONE`** — visible to all worker bays.
- **`✈ TEAM:<id>`** — visible only to members of that team *(great for Editorial Style Rules like Source Diversity, or a team's target codebase directory!)*.
- **`🤖 BAY:<id>`** — visible only to one specific pilot.
- **`🔒 USER ONLY`** — **strictly private**; completely excluded from every agent prompt until you explicitly change its scope!

---

## 4. Per-Bay Explicit Tool Allowlists

Every pilot only receives the exact tools checked in its Floating Palette (`❐`), and Memport injects an honest **Peer Capability Manifest** so teammates never ask each other to use tools they don't hold:

| Tool Flag | What It Unlocks |
|---|---|
| `rss_wire` | Reads the team's editable live RSS/Atom feeds (`📰 Feeds`) |
| `web_search` | Zero-key, zero-CAPTCHA general search (Wikipedia Action Search + HN Algolia) |
| `paper_search` | Zero-key verified academic literature search (**arXiv Atom API + OpenAlex Works API** with DOIs, arXiv URLs & citation counts) |
| `repo_scan` | Strictly read-only local repository & git audit confined to the workspace (`git status`/`log`/`diff --stat`, file inventory, and heuristic flagging of `TODO`/stubs, `eval`/`exec`, `shell=True`, bare `except`, unsafe loads, TLS-off, and XSS sinks — with automatic secret-token redaction) |
| `cf_image_gen` | Auto-generates a crisp editorial header illustration via Cloudflare Workers AI **Flux.1 Schnell** (`@cf/black-forest-labs/flux-1-schnell`) into `drafts/` and embeds it at the top of saved Markdown drafts (skipped automatically on `🔒 Local Only` bays or above your daily neuron cap) |
| `membraine_read` | Deep-reads full web articles via Membraine `8300` (headless Chromium + prompt-injection scanner) |
| `hn_comments` | Fetches primary-source Hacker News item & comment threads via Algolia API |
| `weather` | Zero-key Open-Meteo 7-day forecast lookup (for local/generalist tickets) |
| `resources_read` | Reads authorized scoped `📦 Resources` (never `USER ONLY`) |
| `membox_read` / `membox_write` | Semantic search, preflight recall, and attributed imprinting to Membot `8250` |
| `draft_export` | Saves timestamped Markdown drafts + `.email.html` companions to `drafts/` |

---

## 5. Editable RSS Wire, Masthead, RSS 2.0 Broadcast & Scheduler

- **`📰 Feeds` (per Team):** Add any RSS/Atom URL (with instant live probe!), toggle AI-keyword filtering, or enable/disable feeds on the fly.
- **Publication Masthead & RSS 2.0 Broadcast:** Set your publication's Masthead inline at the top of **Drafts & Docs** (or click **`🏷 Name Blog`** to ask the crew to pitch names in Chat!). Your Masthead automatically updates the live RSS 2.0 XML broadcast at **`http://127.0.0.1:8350/feeds/ai-newsroom.xml`**!
- **Built-In Flight Scheduler (`🕒 Schedules`):** Schedule recurring interval, daily (`HH:MM` local), or one-shot sweeps with a built-in **"Nothing New? Stand Down!"** change-detection gate (tracks `seen_urls` so quiet hours burn zero GPU cycles!).

---

*Next: [06 · Native MCP Server & Hybrid Cloud/Local Fleet →](06-mcp-api-and-hybrid-fleet.md)*

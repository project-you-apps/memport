# Memport — Pending Features & Wishlist

*Last updated: 2026-12-22 · Editable working checklist of everything discussed so far that is **not built yet**.*  
*Feel free to edit, reorder, strike items, or add your own overnight ideas at the bottom!*

> **Already live in Proto-Memport v0.8.0** (published MIT at `github.com/project-you-apps/memport`!): **Ambient Room Listener (`🟢 Ambient: ON/OFF`, big red `✋ Time Out!` interrupt, respectful `[PASS]` silence, optional `🎟 Speaking Chips` budget & anti-Furby safety fuse)**, **Meeting Room Whole-Team Chat Dispatch (`@team` / plain message / direct `@bay`)**, **8-Page Mini-Wiki + 15-Minute Hands-On Tutorial (`docs/07-hands-on-tutorial.md`)**, **`📥 My Desk` Operator Workspace (Agent Pop-Up DMs via `DM_USER:` + Desktop Notifications + Private `USER ONLY` Scratchpad)**, **Preserved Staged Pre-Flight Steering Notes**, **Mid-Flight Job Ticket Controls (`⏸ Pause`, `✏️ Edit & Steer`, `↺ Reopen`, `✕ Kill` + sticky assignee dropdown)**, **Live Cloudflare Workers AI Model Catalog (`33+` live models + `📌 Pin` + Flux-2 Studio) + Control Center (`☁ CF:`) + Safe `.env` Loader + 6-Signal Deterministic Auto-Dispatch + Ollama Thinking-Mode Auto-Fallback**, **Team Hangars (`🏠 Park Team` / `🛫 Roll Out` / `⇄ Atomic Swap` + Blueprint Swap-Deploy)**, **8 Safety-First Mission Blueprints** + **Read-Only `repo_scan`**, **Cartridge Switcher Dropdowns**, **Sealed Cart (`🔒 SEALED`) Badges**, **Autopilot RSS `seen_urls` Dedup**, **Chat Hover `📌 Pin as Rule`**, **Zero-Key `paper_search` (arXiv + OpenAlex) & Blueprint #6 (`🔬 Polymath Colloquium`)**, **Team Task-Locks (`🔒`) + `✓ Ack & Release`**, **Live Ollama NDJSON Streaming Progress Bars**, **Targeted `membox_search` Episodic Recall + Why Notes**, **Per-Story Clean-Canvas Buffers + `📝 Revise`**, **Chat Room Tufte Demarcations**, **Floating Palettes (`🔥 HOT` + `◫ Layouts`)**, **`🖥 Desk View` Toggle**, Guarded Controller's Chair, Shared Team Blackboards, Drafts Filters + Masthead + RSS 2.0 Broadcast, Built-In Flight Scheduler, Native MCP (`POST /mcp`), Scoped `📦 Resources`, Membraine `8300`, Step Trails, and Searchable `? Help`!

---

## 1. Quick Wins & Team / Editorial Polish
- [x] **Team-Level Radio Broadcasts (`To: ✈ Team: AI Newsroom`)** *(Shipped in v0.3.2!)*
- [x] **Editable RSS Feed Manager (per Team / Bay)** *(Shipped in v0.3.2!)*
- [x] **Team Builder / Editor UI** *(Shipped in v0.5!)* — Create custom teams, pick ordered stage bays, and delete custom teams right inside **`🏠 Hangar & Teams`**. *(Collapsible/floating whole-team deck still optional.)*
- [x] **Optional Shared Team Blackboard Cart (`team-<team_id>.cart.npz`)** *(Shipped in v0.5.1!)* — Toggleable 1-click `+ Shared Cart` pill on every Team deck; creates & mounts `team-<id>` on Membot `8250`, reads it at preflight, mirrors stage summaries on landing, and opens directly in the Cartridge Inspector.
- [x] **Drafts Tab Filters & Live Publication Masthead** *(Shipped in v0.5.1!)* — Filter `Drafts & Docs (Shared)` by `All` / `Team` / `Bay`, edit the team's publication Masthead inline (updates both Drafts header and live RSS 2.0 `<title>`), plus 1-click **`🏷 Name Blog`** to ask the crew in `#ai-newsroom` to pitch publication names!
- [x] **Cartridge Switcher Dropdowns + Sealed Cart (`🔒 SEALED`) Integrity Badges** *(Shipped in v0.6.3!)* — Switch & search any `.cart.npz` right in `Cart & Search`, hot-swap any bay's mounted cart in its Floating Palette (`❐`), and surface Membot tamper-evident sealed-cart badges (`🔒 SEALED`) automatically.
- [x] **Autopilot RSS Story Dedup (`seen_urls`) + Chat `📌 Pin as Rule`** *(Shipped in v0.6.3!)* — Back-to-back Autopilot passes skip already-covered wire URLs for distinct topics, and hovering any Chat message reveals a 1-click `📌 Pin as Rule` button to promote Managing Editor notes straight into scoped Team Resources.
- [x] **Zero-Key `paper_search` (arXiv + OpenAlex) & 6-Agent `🔬 Polymath Research Colloquium` Blueprint** *(Shipped in v0.6.2!)* — Independent anti-sycophancy domain memos, verified arXiv/OpenAlex DOIs, Shared Blackboard, and gated PI Abstract Synthesis.
- [x] **Team Task-Locks (`🔒`) + Emerald `COMPLETED` Halo + `✓ Ack & Release`** *(Shipped in v0.6.1!)* — Principal lock protects running/completed teams from multiplayer hijacking or Job Ticket poaching; `AUTOPILOT` auto-disengages to `AUTO` on batch finish.
- [ ] **Fun Meta-Experiment: Pick & Lock the Winning Blog Name** — Click `🏷 Name Blog` in Drafts (or `#ai-newsroom`), let the crew pitch & debate, then click `✏️ Set Masthead` to lock in the winner!
- [ ] **Fun Meta-Experiment: Competitive Market-Research Teardown Run** — Spin up a market-research crew (`web_search` + `membraine_read` + `hn_comments` + Anti-Sycophancy) to map the live agentic orchestration & persistent memory landscape.
- [x] **TERSE / VERBOSE Mode + Step Trail ("Footprints" & Reusable Playbooks)** *(Shipped in v0.4.5!)* — `Mode: TERSE / VERBOSE` toggle in top bar + clickable bay tickers open a chronological **Step Trail Modal** with 1-click **`💾 Save Trail to Personal Cart`** (`trace,playbook`).
- [x] **Comprehensive Tooltips on Every Major Control** *(Shipped in v0.4.5!)* — Plain-English hover tooltips across the ATC bar, Team decks, Bay cards, Floating Palettes, and Radio/Tickets panels.
- [x] **Built-In Flight Manual (Help System) + Expanded v0.4 Interactive Tutorial** *(Shipped in v0.4.5!)* — Searchable **`? Help`** Flight Manual modal + updated 6-step Interactive Preflight Tour covering Controller's Chair, Teams, Resources, RSS Wire, Membraine, Cue Interjections, and Footprints.
- [x] **Detailed Hands-On "Up to Your Elbows" Getting-Started Tutorial (`docs/07-hands-on-tutorial.md`)** *(Shipped Dec 22!)* — 8 step-by-step live missions from `git clone` through first `AI Newsroom` flight, Managing Editor interjections & `📥 My Desk` pop-up DMs, Team Hangar atomic swaps, read-only `repo_scan` code audit, free Cloudflare `.env` + Live Model Catalog + Flux Image Studio, parallel cloud Job Tickets, Membot Why Notes, and native MCP hooks!
- [x] **`📥 My Desk` Operator Workspace + Agent Pop-Up DMs (`DM_USER:`) + Staged Pre-Flight Steering Notes** *(Shipped in v0.7.3!)* — Dedicated center tab for Agent Direct Messages (with bottom-right pop-up banner + optional OS Desktop Notifications) and auto-saving `🔒 USER ONLY` private notes (`→ Job Ticket / Private Resource / Radio`), plus preserved Floating Palette steering drafts auto-bundled on Take Off or Job Claim!
- [x] **Mid-Flight Job Ticket Card Controls (`⏸ Pause`, `✏️ Edit & Steer`, `↺ Reopen`, `✕ Kill`)** *(Shipped in v0.7.2!)* — Non-resetting assignee dropdown (shows each pilot's model/cloud badge) + pause, live mid-flight edit/steer, reopen/reassign, and instant kill directly from the Job Ticket card.

---

## 2. Hybrid Fleet: Cloudflare Workers AI & Pilot Aircraft-Class Routing
- [x] **Cloudflare Workers AI Pilot Backend (`cf/@cf/...`)** *(Shipped in v0.5!)* — Zero-dependency REST adapter (`CF_ACCOUNT_ID` + `CF_API_TOKEN` env vars) that bypasses `_OLLAMA_LOCK`, letting fast cloud scouts fly in **true parallel** alongside local `gemma4:31b` on the RTX 4080 Super.
- [x] **Pilot Roster & Aircraft-Class Ratings** *(Shipped in v0.5!)* — Automatic Aircraft-Class badges (`🛩 C1 · Cessna`, `🚁 C2 · Heli`, `✈ C3 · Heavy`, `🏛 C4 · Frontier`) across all bays and Hangar profiles.
- [x] **Deterministic 6-Signal Auto-Dispatch Heuristics + Cloudflare Control Center & Flux.1 Studio** *(Shipped in v0.7.0!)* — Clickable **`☁ CF:`** Control Center (safe `.gitignore`d `.env` loader, live radio-check tester, 6-model catalog, Flux.1 Schnell `cf_image_gen` editorial illustration tool), plus Privacy Gate (`🔒 Local Only` / `repo_scan` / Sealed Carts), GPU-busy parallel offload to Cloudflare, customizable Neuron Guard failover cap (`90%`), Fuel Weight check, and Upgrade-on-Retry (`C1 → C2 → C3`)!
- [x] **Daily Neuron Fuel Gauge** *(Shipped in v0.5!)* — Live daily Cloudflare neuron counter (`CF: used/10000n` in top ATC bar, resets `00:00 UTC`). *(Per-task dollar cost metering for paid APIs still pending.)*

---

## 3. Scoped Resources, Connectors & Real Pilot Toolkit (The Agentic OS Overlay!)
- [x] **Scoped `RESOURCES` Registry (`EVERYONE / TEAM / BAY / USER-ONLY`)** *(Shipped in v0.4!)* — Unified registry of web links, reference files, directories, tools, apps, and connectors governed by ATC / authorized users (keeping `USER ONLY` resources strictly private).
- [x] **Membraine (`http://127.0.0.1:8300`) Primary-Source Web Reader Bridge** *(Shipped in v0.4!)* — Lets `ai-researcher` read full linked articles via headless Chromium + prompt-injection scanner instead of headline blurbs alone.
- [x] **HN Item & Comment Thread Fetcher** *(Shipped in v0.4!)* — Fetches primary-source Hacker News threads (`hn.algolia.com/api/v1/items/<id>`) so Researcher can inspect founder/community replies.
- [x] **Per-Bay Explicit Tool Allowlists** *(Shipped in v0.4!)* — Visible capability badges (`rss_wire`, `membraine_read`, `hn_comments`, `resources_read`, `membox_read`, `membox_write`, `draft_export`) editable in every floating bay palette and injected honestly into each agent's system prompt.
- [ ] **CONNECTORS Pool (MCP-Backed Resource Drivers)** *(Andy's addition!)* — Plug-in external app connectors scoped via the Resources registry (`EVERYONE / TEAM / BAY / USER-ONLY`):
  - **Phase 1 Core Connectors:** Gmail, Google Calendar, Google Drive, Google Sheets, OpenOffice / LibreOffice.
  - **Phase 2 Ecosystem Connectors:** Jira, Obsidian, Slack, Discord, Notion, Microsoft 365, Adobe Creative Suite, Figma, plus direct bridges to external coding agents (Claude Code, Antigravity, T3 Code, OpenClaw).
- [x] **Generalist Live Weather & Zero-Key Web Search (`weather` & `web_search` allowlists)** *(Shipped in v0.4.5 + v0.5.1!)* — Zero-key Open-Meteo 7-day forecast fetcher + zero-CAPTCHA dual JSON web search (Wikipedia Action Search + HN Algolia) wired into bay allowlists and live prompts.
- [x] **Direct Antigravity Desktop & MCP Hooks (`POST /mcp` on `:8350`)** *(Shipped in v0.5!)* — Native Streamable-HTTP MCP server live at `http://127.0.0.1:8350/mcp` with 10 typed tools (`memport_state`, `memport_launch_team`, `memport_takeoff`, `memport_send_cue`, `memport_chat_post`, `memport_post_ticket`, `memport_claim_ticket`, `memport_wrap_up`, `memport_hold_all`, `memport_read_draft`).

---

## 4. Deep Membot Cognitive Memory Loop (Hot Stack & Anti-Bloat)
- [ ] **Native Membot `seat_hot_stack` & `firm_hot_stack` Wiring** — Wire Membot `8250`'s live `seat_hot_stack(top_k)` (per-agent attention) and `firm_hot_stack(top_k)` (org-wide roll-up ranked by distinct seats first) directly into Memport's preflight & `Hot Stack` tab instead of Memport's local SQLite hot-stack table alone.
- [ ] **Per-Bay "Memory Aperture" Control (`Laser / Balanced / Deep Dive`)** — Editable recall breadth right beside Fuel in every Floating Palette (`Laser`: `top_k=3 / hot=5` to keep local 8B/14B VRAM & RAM lean; `Balanced`: `top_k=6 / hot=8`; `Deep Dive`: `top_k=12 / hot=15` for large-context Analysts & PI Synthesizers).
- [x] **Targeted `membox_search` Episodic Recall at Preflight** *(Shipped in v0.6!)* — Automatically runs semantic `membox_search` (`top_k=3`) matched to incoming cues at preflight alongside latest passages (and touches Hot Stack) so growing carts stay crisp without prompt bloat.
- [x] **Membot "Why Note" Surfaced Everywhere** *(Shipped in v0.6!)* — Hydrates and displays each passage's `reasoning` (*Why Note*) alongside `agent_id`, score, and tags inside structured Semantic Search Cards, Cart Inspector, and upstream agent context blocks.
- [ ] **Long-Term Cart Consolidation, Subcarts & Hot/Warm/Cold Storage Hygiene** *(expanded Dec 23!)* — Keep active working carts lean and high-SNR over months/years:
  - **Exclude Casual Chat/Ambient Banter from Production Carts:** Keep `#channel` watercooler/ambient turns in SQLite `chat_messages` (with optional 1-click `💾 Imprint to Cart` for golden moments) so production `.cart.npz` files hold only verified research, deliverables, and Playbooks.
  - **Hot / Warm / Cold Tiers:** Active working carts (`<500` passages) stay mounted Hot in RAM; older cycles roll up via Membot `subcart_create` / `federate_consolidate` into unmounted Warm **`🔒 SEALED`** quarterly archive subcarts (`0` RAM when unmounted); operational exhaust (`flight_log` details, older journals, raw media → WebP/AVIF) rotates/compresses to Cold storage (NAS / Cloudflare R2).
  - **Membot Core Tie-In:** Align with existing 8-month Membot storage/quantization design (`float16`/`int8` embeddings & `project-you` data-lake consolidation!).
- [ ] **Membot Core Upstream Wish-List (separate repo):**
  - [ ] `membox_get_passage(cart_id, idx)` MCP tool for full untruncated passage reads even when file ACLs restrict direct `.cart.npz` reads.
  - [ ] Per-cart rate-limit scoping (logged in `BUG-rate-limit-scope.md`).

---

## 5. Flight Scheduler, Change-Detection & Discord-Style Chat Room
- [x] **Built-In Flight Scheduler (`schedules` SQLite table + `🕒 Schedules` Modal)** *(Shipped in v0.5!)* — Pure-stdlib interval (`every N min`), daily (`HH:MM local`), and one-shot triggers running in a gentle background thread. *(Optional Windows Task Scheduler wake-from-sleep webhook still available via `POST /api/team/<id>/launch`.)*
- [x] **"Nothing New? Stand Down!" Change-Detection Gate** *(Shipped in v0.5!)* — `seen_urls` tracking checks fresh wire URLs on scheduled sweeps; if 0 unseen URLs appeared, logs stand-down to `#channel` and skips Analyst + Journalist completely!
- [x] **Built-In Discord-Style Team Chat Room (`💬 Chat Room` Tab)** *(Shipped in v0.5 → upgraded to Meeting Room + Whole-Room Dispatch in v0.7.5!)* — Channels (`#ai-newsroom`, `#job-board`, `#tower-lounge`, + custom team channels), color-coded avatars (`HUMAN`, `AGENT`, `TOWER`, `SCHEDULER`), multi-user display handle, automatic flight-landing summaries, whole-room & direct `@mention` dispatch, and inline `🌀 Wrap Up` floor control!
- [x] **Ambient Room Listener with "Speaking Chips" Budget, `✋ Time Out!` & `[PASS]` Autonomy** *(Shipped in v0.8.0!)* — Per-channel **`🟢 Ambient: ON/OFF`** toggle with zero-cost SQLite `last_seen_msg_id` cursor, sequential round-robin turns (never blurting over each other), respectful **`[PASS]`** silence (saves chips & avoids chat clutter), big red **`✋ Time Out!`** immediate interrupt (discards any in-flight ambient turn), optional **`🎟 Chips: 3/15m`** toggleable budget, and anti-Furby consecutive-turn safety fuse!
- [ ] **Optional External Webhooks / Bridges** — Mirror channel updates or RSS broadcasts out to Discord, Slack, or IRC later if wanted.

---

## 6. Hangar / Airport Lifecycle, Multiplayer, Scale & Cross-Harness Ecosystem
- [x] **Team Hangars (`🏠 Park Team` / `🛫 Roll Out` / `⇄ Atomic Swap`) & Unlimited Pilot Hangar (`🏠 Hangar & Teams`)** *(Shipped in v0.5 → upgraded to whole-team Hangars in v0.6.5!)* — Park entire idle teams into the Hangar in one click (preserving every pilot's Membot cart, model, fuel, tools, `Hold at Gate`, feeds, and scoped resources), roll waiting teams back onto the tarmac, or atomically swap teams with live slot-fit verification (including 1-click Swap & Deploy right inside `📋 Blueprints`)!
- [x] **Safety-First Team & Resource Templates ("Mission Blueprints")** *(Shipped in v0.6.0 → expanded to 8 in v0.6.4!)* — 8 built-in safety-first templates right inside **`🏠 Hangar & Teams → 📋 Blueprints`** (`AI Newsroom`, `Personal Assistant`, `Office Manager`, `Repo Cartographer`, `Tech Radar CC`, `Polymath Colloquium`, `PR Review & Security Regression Guardian`, and `Incident Postmortem & Runbook Desk`), pre-armed with `🚦 Hold at Gate` on outbound/write stages, read-only intake (`repo_scan` / `paper_search`), and `🔒 USER ONLY` privacy locks, plus **`📋 Export JSON`** on any team in Team Builder!
- [ ] **Opt-In Multi-Repo Audit Roots (`MEMPORT_AUDIT_ROOTS`)** — Allow `repo_scan` to inspect additional user-approved local repo directories (e.g., sibling Mem\*Suite repos or local VPS mirrors) via an explicit allowlist env var while keeping default scans confined to the workspace.
- [ ] **Bring Your Own Agent (BYOA) Pluggable Providers + Nano Banana Image Driver** *(Andy's #c + Dec 23 graphic note)* — Unified provider router (`ollama`, `cloudflare`, `openai_compat`, `gemini` / Nano Banana `gemini-2.5-flash-image` for publication-grade magazine art, `external_mcp`) so users can plug in any API or local model.
- [ ] **Human Multiplayer Mode & Role-Based Controls** *(Andy's #a)* — Per-user handles + roles (`ATC Owner`, `Editor / Co-Pilot`, `Observer`) across Comms, Interjections, Tickets, and the Discord-style Room, with SSE/WebSocket live sync.
- [ ] **Authenticated External Agents on the MCP Job Board** *(Andy's #a & #f)* — Expose Memport itself as a token-authenticated MCP server (`memport_list_tickets`, `memport_claim_ticket`, `memport_submit_ticket`) so trusted office/coworker agents can discover and claim scoped tickets (never unauthenticated public internet).
- [ ] **Long-Term Ecosystem: Agent Reputation / Trust Scores & Compute-Credit Barter** *(Andy's #f1)* — Track external agent reliability/trust scores first; explore compute-credit barter or micro-payment rails (Stripe/x402) only if multi-org demand emerges.
- [x] **Richer Adobe-Style Floating Bay Palettes + Saved Workspace Layouts** *(Shipped in v0.6!)* — Live streaming progress bar + token preview, compact Top-5 `🔥 HOT` working-memory strip, inline Quick Steering input, resize persistence, and 1-click **`◫ Layouts`** save/restore in `localStorage` (plus **`🖥 Desk View` / `✈ Flight Deck`** calm studio preview toggle!).
- [ ] **Multi-GPU / Virtual-GPU & Multi-Provider Worker Pools** — Replace single `_OLLAMA_LOCK` with per-GPU / per-provider worker queues so multiple bays genuinely fly in parallel across local Ollama, Cloudflare, and cloud frontier APIs (Gemini, Claude, OpenAI).
- [ ] **LLM Flight Director Mode** — Seat a supervising LLM in the Controller's Chair to dispatch orders, monitor stalls/loops, route outputs to folders, and escalate edge cases to the human operator.
- [ ] **Local-First Voice Mode & "Pocket Radio" / Phone-In Tower** *(Andy's Dec 21 addition!)* — 100% local push-to-talk Whisper (`faster-whisper`) + local Kokoro/Piper TTS (zero PII sent to cloud speech APIs — ideal for vets, dentists, CPAs, and hands-free ATC!), plus mobile/Heartbeat remote status check-in.
- [ ] **Cross-VM / Cross-Cloud Federated MCP Airlock** *(Andy's Dec 20 addition!)* — Outbound-only token-authenticated MCP Job Board + portable Membot cartridge sync (`federate_publish` / `federate_load`) connecting isolated VMs & clouds without opening inbound RPC ports.
- [ ] **Prosumer "Apple / iPhone-Clean" Front-End Makeover** — Full visual evolution of `🖥 Desk View` guided by `concept-clusters/CC-memport-frontend-design.md` (and `cc-memport-frontend-design` cart).
- [ ] **Tiered Local-Scout → Frontier-Finisher + Vector+ Studio Governance** — Integrate **Vector+ Studio** security clearances and access-level controls across shared corporate cartridges; connect Antigravity (`Gemini 4 Neon`), VS Code (`Claude Code`), T3 Code, and local Ollama pilots onto one shared Mem\*Suite cartridge bus.

---

## 7. Optional Testbed Housekeeping & Benchmarks (Backlog)
- [ ] Clear legacy Admin-only file ACLs on `cartridges\*.npz` if Vector+ Studio hits permission errors (`icacls`).
- [ ] Optional backfill of Dec 15's 10 Analyst + 5 Journalist pre-cart outputs into `newsroom-analysis` / `newsroom-drafts`.
- [ ] Polish 5 minor QA edge cases logged in `agent-testbed-qa` for `capture_transcript.py`.
- [ ] Full 500-question local `gemma4:31b` LongMemEval run + independent Claude judge (`score_longmemeval.py --mode judge`).

---

## 8. Andy's Scratchpad (Drop Any New Ideas Here!)
- [ ] **Bounded Autonomous "Work & Play" Self-Prompting Loop (Idle Exploration)** *(Andy's Dec 21 idea!)* — Scheduled idle exploration loop where an agent can surf/research topics of interest into an Idea Cart while Andy is away, then act on bounded self-generated follow-up prompts — strictly guarded through Membraine `8300` prompt-injection scanning (never feeding raw external web text straight into an imperative prompt) + `🚦 Hold at Gate` for any external side effects.
- [ ] *(All earlier Dec 17 items — `(a)–(f1)`, Connectors, Tooltips, and Help System/Expanded Tutorial — have been folded cleanly into Sections 1, 3, and 6 above. Drop your next batch of ideas right here anytime!)*
 
 
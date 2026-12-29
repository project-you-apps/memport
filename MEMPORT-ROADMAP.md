# Memport Mission Control — Living Roadmap & Design Notes

*Last updated: 2026-12-28 · Living roadmap from Proto-Memport v0.2 through hardened v0.9.11 and the `v1.x` series*

---

## 0. Current Baseline: Proto-Memport v0.2 (Live & Verified)

Built and running at `http://127.0.0.1:8350` (`antigravity-testbed/memport-proto/`):

- **10-Bay ATC Flight Deck** with **Adobe Photoshop/InDesign-style detachable floating palettes** (`❐` detach, drag, resize, `◧ Dock`, positions saved in `localStorage`).
- **Live Local Ollama Pilots** (`gemma4:31b` default, per-bay selectable from all installed Ollama models) behind a single-GPU serialization lock (`_OLLAMA_LOCK`) + cooldown breather so the RTX 4080 Super stays calm and never trips the UPS.
- **Full Bay Lifecycle:** `[+ Dock Agent]`, `[▸ Take Off]`, `[Land]`, `[Clear Bay]`, per-bay model & capability config, and optional `Auto-Claim` toggle.
- **Comms & Steering Radio + Atomic Job Tickets:** `[Encourage]`, `[Elaborate]`, `[Order]`, `[Question]`, `[Handoff]`, `[Reply]` with `RED / YELLOW / GREEN / BLUE` priorities, `Ack / Resolve`, non-interrupting queued supplemental orders, and `OPEN → CLAIMED → DONE` Job Tickets.
- **Inspector Deck:** Cart Browse & Semantic `membox_search` (with MCP fallback for elevated Windows ACLs), Hot Stack view, Flight Log & Antigravity Transcript viewer (with scroll-preserving polling), and Editorial Drafts viewer (auto-exporting `.md` + `.email.html` via `md-to-email.py`).
- **Interactive Preflight Walkthrough:** Built-in 5-step dismissible onboarding tutorial.

### What Live Dogfooding Already Proved (Dec 15 Newsroom Run)
In a single live session, three local `gemma4:31b` bays (`ai-researcher` → `ai-analyst` → `ai-journalist`) carried an emergent 14-message editorial exchange (`#6–#20`):
- **Researcher** surfaced live stories (**AgentJam (YC W25)**, **Webrail**, **Zerogravity**, **Varde**) and imprinted `newsroom-research#0..2`.
- **Analyst** and **Journalist** genuinely debated editorial framing (*"Universal Agent Protocol"* vs. *"AI-Native Web Architecture"* → coined **"The Machine-First Web"**) and exported `newsroom-post-2026-12-15_133927.md` (+ `.email.html`).
- **Zero hallucination under pressure:** When the Analyst asked for technical details from the 45 HN comments on AgentJam (`item?id=50891739`), both agents honestly refused to fabricate quotes and escalated the missing scraper gap—handing us our exact next engineering priorities.

---

## 0.5 Strategic Edge: Why Membot + Memport + Vector+ Studio Stand Out

1. **Tiered "Local Scout Fleet → Frontier Finisher" Compute Model:**
   - **Zero-token memory retrieval:** Membot search uses local `sentence-transformers` embeddings—zero LLM tokens spent just to browse or search memory.
   - **$0 marginal-cost local scouts:** Local Ollama models (`gemma4:31b`, `qwen2.5:14b`) handle the 90% continuous background workload—scanning feeds, summarizing, deduplicating, tagging, and drafting into shared cartridges.
   - **High-leverage frontier handoff:** Each team member keeps their own frontier seat or pay-as-you-go API key for complex coding, architecture, and final synthesis—inheriting pre-distilled, attributed cartridges instead of burning personal quotas on raw grunt work.
   - **Compounding Corporate Knowledge + Vector+ Studio Access Levels:** Every cycle builds a durable, searchable institutional knowledge asset rather than evaporating into isolated chat logs—with **Vector+ Studio** providing security clearances and access-level controls so organizations can safely govern department-scoped or sensitive cartridges.
2. **Membot's "Why Note" (Reasoning Built Right Into Search Results):**
   - Unlike standard RAG / vector stores that only return raw text chunks, Membot stores and surfaces **why** an entry was imprinted (`reasoning` / *Why Note*) alongside `agent_id` and timestamps directly inside search results.
   - Downstream agents—and frontier models picking up a local scout's cartridge—inherit both the **facts** and the **epistemic rationale** (why a lead mattered, what decision it informed, or what caveat applied).
3. **Portable Cross-Harness Cartridges + Visible Hot Stack Steering:**
   - Single-file `.cart.npz` cartridges mount simultaneously across local Ollama pilots, Antigravity (`Gemini 4 Neon`), VS Code (`Claude Code`), and tools like T3 Code—paired with visible working memory (**Hot Stack**) and directional editorial cues (`[Encourage]` / `[Elaborate]`) inside a creative-studio palette UI.

---

## 1. Phase v0.3 — Teams, Flight Modes & Bounded Autonomy

### 1.1 Named Teams / Squadrons & Dedicated "Controller's Chair" (ATC Tower)
- **Controller's Chair (Immutable Tower Panel):** Pull `Mission Control` (`antigravity-control` verbatim transcript) and `Core Memory / Carryover` (`antigravity-agent` curated memory) **out of the 10 worker Flight Bays** into a visually haloed, pinned **Control Tower / Controller's Chair** header zone.
  - Protected & all-but-immutable: cannot be cleared, reassigned to worker roles, or accidentally dispatched onto Job Tickets / milkrun tasks.
  - Clicking either Tower cart still opens the Inspector for live search/browsing, while freeing all **10 Flight Bays** exclusively for active worker pilots!
- **Named Teams / Squadrons:** Group worker bays into named **Teams** (e.g., `AI Newsroom`: `ai-researcher`, `ai-analyst`, `ai-journalist`), with a single **`▸ Launch Team`** button, shared mission brief, and collapsible/floating team groups.

### 1.2 Deterministic Pipeline Topology + Bounded Follow-Ups
- Separate **deterministic stage routing** from **free-form LLM `HANDOFF_TO:` notes**:
  - The Team defines an explicit runbook order (`Stage 1 → Stage 2 → Stage 3`) so relays never silently stall if an LLM omits or misspells a `HANDOFF_TO:` line.
  - LLM handoff notes still travel alongside deliverables as steering context.
  - **Bounded follow-up budget (`max_followups` / `max_hops`, e.g. 2–3):** Allows productive back-and-forths (like `#10 → #16` on AgentJam vs. Varde) while preventing infinite ping-pong loops (like `#18 → #20` when a tool is missing), automatically escalating to the Managing Editor or forwarding to the final stage when the cap hits.

### 1.3 Flight Modes (Team-Level) + Per-Bay Gate Checkpoints
To avoid precedence confusion, keep the 3-way mode at the **Team level** and give individual bays a simple **`Hold at Gate`** checkpoint toggle:

| Mode | Behavior | Best For |
| :--- | :--- | :--- |
| **`MANUAL`** | Every takeoff waits for an explicit ATC click. | Active steering, debugging, `[Encourage]` / `[Elaborate]` between every leg. |
| **`AUTO` (1 Pass)** | Click `▸ Launch Team` once → runs one full cycle (`Researcher → Analyst → Journalist`), then parks at `LANDED` and waits (or offers a 1-click `[Run Next Pass]`). | Grabbing coffee and returning to a finished article. |
| **`AUTOPILOT` (Cruise)** | Minimal-oversight recurring / scheduled operation (see v0.6). Operator dips in anytime to inspect status, Hot Stacks, or Logs and drop steering cues without babysitting. | All-day newsroom monitoring, daily morning briefings, long-running multi-pass research. |

- **Per-Bay `Hold at Gate`:** Pause before a specific bay executes (e.g., run Team in `AUTO`, hold only right before Journalist publishes).
- **Master `HOLD ALL / ABORT` switch** in the top ATC bar to halt queued legs immediately.

### 1.4 Task-Adjustable Token Budgets ("Fuel / Length" Caps)
- Configurable `num_predict` per bay and per Order/Ticket—controlling **local GPU latency/depth** today and serving as **hard cost guardrails** in any hosted/paid-API version of Memport.
- Human-friendly presets: **`Brief (~512)` · `Standard (~1.3k)` · `Feature (~3k)` · `Custom`**.

### 1.5 Non-Interrupting Supplemental Orders (Editorial Queueing)
- Already verified safe at the backend (`Auto-launch` unchecked queues `status='open'` cues for the bay's next takeoff without interrupting an active flight).
- Add a clear badge on `IN_FLIGHT` bays showing **"N queued supplemental cues for next run"** so the Managing Editor knows their note landed safely.

### 1.6 Startup Preflight Hangar Check (Cart Discovery & Pilot Roster)
- On first load, Memport scans the working `cartridges/` directory and reconciles it against the **Pilot Roster** (configured bays & available local/external models).
- Any pilot/bay without a backing `.cart.npz` displays a clear amber **`No Cart Yet`** badge with a brief explanation (*agents need a cartridge for persistent memory & Hot Stack continuity*) and an interactive **1-click `[Create Missing Carts]`** prompt (calling Membot `create_cartridge` when `MEMBOT_ALLOW_CREATE=1`, or guiding the user if creation is disabled).

### 1.7 Hybrid Fleet & Pilot Aircraft-Class Routing (Local GPU + Cloudflare Workers AI + Frontier)
- Add **Cloudflare Workers AI** (`cf/@cf/...`) as a zero-dependency REST pilot backend alongside local Ollama—bypassing `_OLLAMA_LOCK` so light scouts fly in true parallel with local `gemma4:31b`.
- Tag every model/pilot with a **Pilot Rating / Aircraft Class** (`Milkrun / Scout`, `Utility / Helicopter`, `Heavy / Fighter Jet`, `Frontier Command`) plus a daily **Neuron / Budget Meter** so human or LLM ATC can route tasks by complexity, latency, context size, privacy, and cost.

---

## 2. Phase v0.4 — Cognitive Memory Loop (Hot Stack + Self-Cart Continuity)

Eliminate both **prompt bloat** and **cart bloat** over long sessions by wiring Membot's native primitives into a clean **3-tier memory hierarchy** at every bay's preflight:

1. **Tier 1 — Working Memory (Top-5 Hot Stack, ~150–250 tokens):**
   - Once Membot's native Hot Stack (`seat_hot_stack` / `firm_hot_stack`) is complete, every bay browses its **Top-5 Hot Stack** entries first on launch.
   - Tells the agent immediately: *what active threads are in flight, what decisions were already made, and which cart addresses to query next*.
2. **Tier 2 — Episodic Recall (`membox_search`, top-3 hits + latest 1–2 own passages):**
   - Every bay checks its **own cart** (not just upstream carts!) using targeted semantic search against the incoming cue + Hot Stack pointers.
   - **Cumulative Drafts:** Journalist automatically sees its latest previous draft (`v1 → v2 → v3`) and expands/revises iteratively instead of rewriting from scratch.
   - **Decision & Dead-End Memory:** Researcher remembers which URLs it already covered and which fetches failed; Analyst maintains consistent strategic framing across passes.
3. **Tier 3 — Long-Term Archive (`.cart.npz` + Subcarts):**
   - Everything remains permanently attributed and searchable in `.cart.npz`, with periodic rollup/archiving into subcarts (`subcart_create` / `federate_consolidate`) so active carts stay crisp over months of use.

### Membot Core Improvements Discovered During Dogfooding
- **`membox_get_passage(cart_id, idx)` MCP tool:** Lets non-elevated MCP readers fetch full untruncated passages even when elevated Membot leaves Admin-only ACLs (`Errno 13`) on `.cart.npz` files (instead of falling back to `membox_status`'s ~50-char preview).
- **Per-cart rate-limit scoping:** Fix global 60 req/60s bucket so one busy cart never locks out sibling carts (tracked in `BUG-rate-limit-scope.md`).
- **Configurable `MEMBOT_CREATE_MAX_PER_SESSION`:** Raise/configure cleanly in `start-testbed.ps1` so `newsroom-analysis` and `newsroom-drafts` carts can be created directly on `8250`.

---

## 3. Phase v0.5 — Real Pilot Toolkit & Primary-Source Connectors

- **Membraine (`http://127.0.0.1:8300`) Web Reader Bridge:** Let Researcher read full web articles, documentation pages, and blog posts instead of headline blurbs alone.
- **HN Item / Comment Thread Fetcher:** Query `https://hn.algolia.com/api/v1/items/<id>` so Researcher can inspect primary-source founder comments (directly solving the AgentJam 45-comment dead end from `#18–#20`).
- **Generalist Utility Tools (Weather / Live Web Lookup):** Wire lightweight stdlib fetchers (e.g., `api.weather.gov` / `wttr.in` + general search) so open Job Tickets like *"Portland Oregon weather check"* return verified live data.
- **Per-Bay Tool Allowlists:** Explicit capability badges (`hn_feed`, `hn_comments`, `membraine_read`, `weather`, `membox_write`, `draft_export`) so ATC knows exactly what each bay can and cannot do—and tells the agent honestly in its system prompt so it never asks a peer to use a tool it doesn't have!

---

## 4. Phase v0.6 — Flight Scheduler, Change-Detection Gate & Team Chat Room

### 4.1 Built-In Flight Scheduler
- Lightweight SQLite `schedules` table + background ticker (pure stdlib, zero external cron deps):
  - **Interval:** e.g., every 2 hours while running.
  - **Daily wall-clock:** e.g., every day at `06:00 PST`.
  - **One-shot:** e.g., once on Friday at `09:00 PST`.
- Optional one-line **Windows Task Scheduler** hook (`POST /api/team/<id>/launch`) for wake-from-sleep morning briefings when the PC isn't left running overnight.

### 4.2 "Nothing New? Stand Down!" Change-Detection Gate
- On scheduled `AUTOPILOT` sweeps, Stage 1 (Researcher) compares fresh leads against already-covered URLs in `newsroom-research`.
- If nothing genuinely new appeared, it logs *"No new leads — standing down"* and skips Analyst + Journalist completely—saving GPU watts and preventing duplicate blog drafts.

### 4.3 Multi-Agent & Multi-User Team Chat Room
- Dedicated **Team Chat Room** view alongside (or unifying) the Radio bus where multiple agents, human Managing Editors, and an optional **LLM Flight Director** intermingle in real time:
  - Threaded discussions around active drafts, Job Tickets, and editorial angles.
  - Human can drop mid-thread nudges (`"Skip the HN scrape—publish v2 with what we have"`) or tag specific bays (`@ai-analyst`, `@ai-journalist`).

---

## 5. Phase v0.7+ — Expanded Palettes, Multi-GPU Scale & Cross-LLM Interop

- **Expanded Floating Bay Palettes:** Richer per-bay instrument panels once live usage reveals what matters most—streaming thought/output preview, token/fuel gauge, live Top-5 Hot Stack strip, quick `Hold at Gate`, model switcher, and saved multi-palette workspace layouts (like Photoshop Workspaces).
- **Multi-GPU / Virtual-GPU Pool & Hosted Architecture:**
  - Replace single `_OLLAMA_LOCK` with per-provider / per-GPU worker queues so multiple bays genuinely fly in parallel on multi-GPU boxes or hosted cloud virtual GPUs.
  - Support heterogeneous model backends per bay: local Ollama (`gemma4:31b`, `qwen2.5:14b`) + cloud APIs (Gemini, Claude, OpenAI) with per-task token & cost tracking.
  - Multi-user sessions, role-based access control, and safe file/cartridge isolation.
- **LLM Flight Director Mode:** Seat a dedicated supervising LLM in the ATC tower to dispatch tasks, monitor stalls/loops, route deliverables to folders, and escalate edge cases to the human operator.
- **Cross-Harness Mem\*Suite Interoperability:** Bridge Antigravity (`Gemini 4 Neon`), VS Code (`Claude Code`), T3 Code, and local Ollama agents over the same Memport ATC deck and Membot cartridge pool.

---

## 6. The `v1.x` Series — Production Backbone, Consumer Front Door & Proof of Memory

Following the `v0.9.9 → v0.9.11` security hardening sprint (dual-token RBAC, monotonic `Hold at Gate` preservation, pure `HttpOnly` cookie auth, per-request Nonce CSP + local-only `img-src`, allowlist Markdown HTML sanitization, owner-only `0600` token file, fail-closed `secret_guard.py`, and 1-command air-gapped Docker Compose starter kit), the `v1.x` series focuses on three major arcs:

- **`v1.0` — Production Backbone:** Refactor the single-file prototype into clean, zero-dependency Python modules (`auth`, `db`, `flights`, `mcp_server`, `drafts`, `sanitizer`) backed by an automated GitHub Actions `pytest` + adversarial security CI suite and `SECURITY.md`.
- **`v1.1` — The "Apple" Front Door:** Introduce a calm, zero-jargon **Outcome Gallery** (*Personal Homework Tutor*, *YouTube Studio*, *Morning Newsroom*, *GitHub Repo Watchdog*) + **Approach Radar** as Screen 1, paired with a plain-English *"Plug In Your First Brain"* onramp — while keeping the full ATC **Flight Deck** one click away in Pro Mode.
- **`v1.2` — Proof of Memory (Evals):** Build an external, deterministic evaluation & cartridge-grading harness comparing **Day-1 vs. Day-30** persistent-cartridge performance against stateless baselines.

---

## 7. Fun Meta-Experiment Backlog
- **Dogfooding-Our-Dogfooding Feature:** Have `ai-analyst` examine **Membot + Memport** alongside **AgentJam**, **Varde**, **Webrail**, and **Zerogravity** on the **"Machine-First Web"** stack, then let `ai-journalist` weave it into an expanded v2 feature post.

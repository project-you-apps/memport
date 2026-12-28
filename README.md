# ✈ Memport — Air Traffic Control for Autonomous Agent Teams

**Persistent memory, human-in-the-loop safety gates, and local-first multi-agent orchestration — in one zero-dependency Python workbench.**

> *Part of the [project-you-apps](https://github.com/project-you-apps) / Mem\*Suite ecosystem alongside **[Membot](https://github.com/project-you-apps/membot)** (persistent semantic cartridges), **[Membraine](https://github.com/project-you-apps/membraine)** (safe headless-Chromium web reader), and **[Vector+ Studio](https://github.com/project-you-apps/vector-plus-studio)** (drag-and-drop cartridge studio).*

![Memport v0.6 Flight Deck running the 6-Agent Polymath Research Colloquium](docs/assets/memport-polymath-colloquium.jpg)
*Live Flight Deck: Guarded Controller's Chair (`TOWER · GUARDED`), a 6-scientist **Polymath Research Colloquium** (`COMPLETED` emerald halo + Shared Blackboard `team-polymath-lab`), a locally generated Working Paper Abstract with Convergence vs. Clashes table & 3 falsifiable experiments (`qwen2.5:14b` + `gemma4:latest`), and live `Hold at Gate` / ATC Radio handoffs.*

---

## Why Memport Exists

Most multi-agent tools treat agents as **stateless, ephemeral scripts**: close the tab and everything they learned evaporates; let them run unsupervised and they either burn frontier API tokens or take unsafe actions.

**Memport** approaches multi-agent work like an **Air Traffic Control (ATC) Tower**:
- **Memory First (via Membot):** Every pilot flies with its own persistent semantic cartridge (plus optional Shared Team Blackboard carts), carrying `agent_id` attribution, **Why Notes** (`reasoning`), **Hot Stack** working-memory pointers, and configurable **Memory Aperture (`🎯 Laser / ⚖ Balanced / 🔭 Deep Dive`)** across days and model swaps.
- **Safety & Self-Healing First:** Built-in **`🚦 Hold at Gate`** checkpoints, Master **`⏸ HOLD ALL`** emergency brake, **Principal Task-Locks (`🔒`)**, **`🛡️ secret_guard.py` Credential Airlocks** (redacts leaked tokens before cart imprints/drafts and automatically locks credential-bearing prompts off cloud providers onto local GPU!), **`🎮 Live Controller Attribution` & Collision Guard**, **`🚑 Mayday Auto-Recovery Job Tickets`**, **`🔒 USER ONLY`** private resources, and a **Guarded Controller's Chair**.
- **Tactile Mission Control & Preemptive Teams:** Pop open the **Expandable `🎛 Bay Pad`** (drag the corner to grow/shrink from `2×2` up to `6×5`, pulling in more agent tiles live with size/memory-matched animal portraits, `• • •` flight bars, Cloudflare `%` gauge, and `🚨 Hold the Presses!`), inspect **collapsible inline tool & thinking pills** right inside Chat Room messages, run structured multi-step **`📋 Team Tasklists`** (`@bay`, `[parallel]`, `[gate]`), fire **`🚨 Hold the Presses!`** to stash current work and pivot a crew onto breaking priority, or turn on the **Ambient Meeting Room** with hard Anti-Ping-Pong caps, a **3rd-Party Circle-Breaker**, and **`🧹 New Topic`** / **`🌅 Fresh Day`** clean-slate controls.
- **Editorial Desk & Live Draft Editing:** Move articles smoothly across your desk (**`📥 Slush → ✏️ Editing → 👀 Reviewed → ✅ Final → 📰 Published → 📦 Archive`**, auto-promoting scrubbed `.md` + `.email.html` into `drafts/final/`), edit right inside Memport with **`✏️ Edit Here`** (live Split Preview + `Ctrl+S` + `secret_guard`), or pop open **`↗ Open in Editor`** in your preferred desktop app (**Notepad++**, **VS Code**, System Default — auto-reloads when you switch back!).
- **Resilient Local + Cloud Hybrid Fleet:** Let free local Ollama models (`qwen2.5:14b`, `gemma4:latest`) and free **Cloudflare Workers AI** scouts fly in parallel with **Mid-Flight Provider Fallback Cascade** (if Cloudflare hits HTTP `429`/quota exhaustion *or* a local model hits system-memory OOM, Memport switches models mid-flight with **100% of Membot & mission context preserved!**), **`⛽ Fuel Check` & 1-click `⛽ Refuel & Retry`** on token ceilings, and **48h Same-Topic / Entity Dedup** across Autopilot passes — then call in a Frontier LLM (`Claude`, `Gemini`, etc.) *only* when you want a flagship finish.
- **Zero Build Step:** Single Python 3 stdlib server (`server.py` + SQLite WAL) and single-file web UI (`index.html`), plus a **native Streamable-HTTP MCP Server (`POST /mcp`)** so Antigravity, Claude Code, and Cursor can steer your local fleet directly.

```mermaid
flowchart LR
    H["Human / Frontier LLM\n(Controller's Chair)"] -->|Launch / Steer / Interject| MP["Memport ATC Server\n(:8350 · UI + /mcp)"]
    MP -->|"Local GPU (Stream)"| OL["Ollama Pilots\n(qwen2.5:14b · gemma4)"]
    MP -->|"Off-GPU Parallel"| CF["Cloudflare Workers AI\n(10k free neurons/day)"]
    OL <-->|"Imprint / Search + Why Notes"| MB["Membot MCP\n(:8250 · .cart.npz)"]
    CF <-->|"Imprint / Search"| MB
    OL -->|"Safe Primary-Source Read"| MR["Membraine MCP\n(:8300 · Chromium + Injection Scan)"]
```

---

## 🐳 60-Second Docker Quickstart (Recommended for New Users)

Launch **Memport (`:8350`)** + an air-gapped **Membot (`:8000` private)** container wired together in one command — with persistent cartridges, `MEMBOT_API_KEY` auth, and local `./drafts` output:

```bash
git clone https://github.com/project-you-apps/memport.git
cd memport
cp .env.example .env      # Set MEMBOT_API_KEY + MEMBOT_PRINCIPAL (and optional free Cloudflare keys!)
docker compose up --build
```

Open your Operator URL from the owner-only `.memport-tokens.json` file (in Docker: `docker compose exec memport cat /data/memport/.memport-tokens.json`; locally, pass `--print-tokens` or paste `MEMPORT_OPERATOR_TOKEN` from `.env`) and click **`🎓 Tour`** (or **`Create Missing Carts`** in the top banner to mint your starter `.cart.npz` cartridges on the spot!).
- **Local GPU via Host Ollama:** Keep [Ollama](https://ollama.com) running on your host (`ollama pull qwen2.5:14b`) — Docker automatically connects via `host.docker.internal:11434`. *(No local GPU? Drop free `CF_ACCOUNT_ID` + `CF_API_TOKEN` into `.env` to fly Cloudflare Workers AI scouts immediately!)*
- **Security by Default (`v0.9.11` Hardened):** Dual-token RBAC separates the human **Operator Token** (`MEMPORT_OPERATOR_TOKEN`, bound via server-side `302` + `HttpOnly; SameSite=Strict` cookie with **zero `sessionStorage` tokens**) from the least-privilege **Agent Token** (`MEMPORT_AGENT_TOKEN`, restricted to read/ticket/cue/ungated-launch & `ticker`/`last_thought` heartbeats — cannot clear `Hold at Gate`, toggle `HOLD ALL`, or rewrite `cart_id`/`model`/`role`/hangar/editor config); runtime tokens are written to an owner-only `0600` `.memport-tokens.json` file instead of stdout/Docker logs (with an explicit startup warning if legacy `MEMPORT_API_TOKEN` is promoted); rendered Markdown drafts pass through a strict allowlist HTML sanitizer backed by a **per-request nonce CSP** (`script-src 'nonce-…'`, `img-src 'self' data:`, zero `'unsafe-inline'` scripts, zero external image beacons); `secret_guard.py` fails closed at startup; `Hold at Gate` is preserved monotonically across hangar loads and ticket pause/resume and enforced inside `launch_bay_flight()`; Membot runs air-gapped on a private `internal: true` Docker network; and Memport binds strictly to `127.0.0.1:8350`.

---

## Native Python Quickstart (Without Docker)

1. **Clone Memport:**
   ```bash
   git clone https://github.com/project-you-apps/memport.git
   cd memport
   ```
   *(Optional: `pip install -r requirements-optional.txt` for direct `.cart.npz` inspection and rich Markdown draft previews — Memport runs cleanly with Python 3.10+ stdlib alone!)*
2. **Start Ollama** (with at least one local model, e.g., `ollama pull qwen2.5:14b` or `ollama pull gemma4:latest`).
3. **Start [Membot](https://github.com/project-you-apps/membot) on port `8250`** *(recommended — unlocks persistent `.cart.npz` cartridges, Why Notes & Shared Blackboards; Memport still boots with SQLite fallback if skipped)*:
   ```bash
   git clone https://github.com/project-you-apps/membot.git
   cd membot
   python membot_server.py --transport http --port 8250 --writable
   ```
   *(Tip: set `MEMBOT_CARTRIDGE_DIRS` to a dedicated workspace cartridges folder, `MEMBOT_ALLOW_CREATE=1` + `MEMBOT_PRINCIPAL="Your Name"` if you want Memport's 1-click `Create Missing Carts` button to mint new carts, and `MEMBOT_RATE_LIMIT_LOOPBACK_EXEMPT=1` on localhost-only single-machine setups!)*
4. **Start [Membraine](https://github.com/project-you-apps/membraine) on port `8300`** *(optional — enables headless-Chromium full-article reading with 5-layer prompt-injection defense)*.
5. **Launch Memport:**
   ```bash
   python server.py --host 127.0.0.1 --port 8350
   ```
   *(Optional env vars: `MEMPORT_CARTRIDGES_DIR`, `MEMPORT_MEMBOT_URL`, `MEMPORT_MEMBRAINE_URL`, `MEMPORT_OLLAMA_URL`, `MEMPORT_DEFAULT_MODEL`, plus `CF_ACCOUNT_ID` + `CF_API_TOKEN` for parallel Cloudflare Workers AI scouts.)*
6. Open **`http://127.0.0.1:8350`** in your browser — click **`🎓 Tour`** in the top bar for the built-in **10-Step Interactive Spotlight Walkthrough** (video-game style coach marks!), or jump straight into our **[📖 15-Minute Hands-On Tutorial (Up to Your Elbows)](docs/07-hands-on-tutorial.md)**!

---

## 📚 Memport Mini-Wiki

Short, focused guides — pick any topic and read in ~2 minutes:

| Guide | What You'll Learn |
|---|---|
| **[01 · Quickstart & First Flight](docs/01-quickstart.md)** | Prerequisites, startup order, running your first 3-stage `AI Newsroom` pass, Chat Room basics, and VRAM tips |
| **[02 · Flight Deck, Desk View & Floating Palettes](docs/02-flight-deck-and-controls.md)** | Guarded Controller's Chair, Bay Cards, Live Streaming Progress Bars, Adobe-style Floating Palettes (`❐`), `◫ Layouts`, `TERSE/VERBOSE` Footprints, and `🖥 Desk View` |
| **[03 · Teams, Autopilot & Safety Controls](docs/03-teams-autopilot-and-safety.md)** | `MANUAL` / `AUTO` / `AUTOPILOT` (**48h Same-Topic Dedup**), **`📋 Team Tasklists` & `🚨 Hold the Presses!`**, **`🌅 Fresh Day` Reset**, **Ambient Meeting Room** (Anti-Ping-Pong + 3rd-Party Circle-Breaker + `🧹 New Topic` + **`💾 Export` / `📦 Clear Chat`**), **`⛽ Fuel Check` & `⛽ Refuel & Retry`**, `🚦 Hold at Gate`, `🌀 Wrap Up`, `⏸ HOLD ALL`, **`🎮 Controller Attribution`**, and **`🚑 Mayday Recovery Tickets`** |
| **[04 · Persistent Memory, Why Notes & Concept Clusters](docs/04-memory-and-concept-clusters.md)** | Membot cartridges, Why Notes (`reasoning`), **Per-Bay Memory Aperture (`Laser / Balanced / Deep`)**, Targeted `membox_search`, Hot Stacks, Shared Team Blackboard Carts, and Concept Clusters (`CC`) |
| **[05 · Blueprints, Team Hangars, Resources & Tools](docs/05-blueprints-resources-and-tools.md)** | **Team Hangars** (`Park Team` / `Roll Out` / `Atomic Swap`) vs. 10 Active Bays, 8 Safety-First Mission Blueprints (Newsroom, Personal Assistant, Office Manager, Repo Cartographer, Tech Radar CC, Polymath Colloquium, PR Review & Security Guardian, Incident Postmortem), Scoped `📦 Resources`, Per-Bay Tool Allowlists (incl. read-only `repo_scan`, `paper_search`, `cf_image_gen`), RSS Wire/Broadcast, and Flight Scheduler |
| **[06 · Native MCP Server & Hybrid Cloud/Local Fleet](docs/06-mcp-api-and-hybrid-fleet.md)** | Connecting Antigravity / Claude Code / Cursor to `POST /mcp` (10 typed tools), **Cloudflare Workers AI Control Center** (Live Model Catalog, **Mid-Flight 429 & OOM Provider Fallback Cascade** preserving 100% context, 6-Signal Auto-Dispatch, Model-Weighted Neuron Guard, Flux Image Studio), and Ollama VRAM tuning |
| **[07 · Hands-On Tutorial: Up to Your Elbows in 15 Minutes](docs/07-hands-on-tutorial.md)** | **Start here after cloning!** 11 step-by-step live missions: `AI Newsroom` flight, Managing Editor interjections & `📥 My Desk`, Team Hangar swaps, read-only `repo_scan`, free Cloudflare `.env` + Flux art, parallel cloud Job Tickets, Membot Why Notes + Memory Aperture, MCP hooks, Ambient Meeting Room, **`📋 Tasklists` / `🚨 HTP` / `429` Failover**, and **Editorial Desk + In-App/Notepad++ Editing + Expandable Bay Pad** |

---

## Project Planning & Design Notes
- **[MEMPORT-ROADMAP.md](MEMPORT-ROADMAP.md)** — Architecture evolution & milestone log
- **[PENDING-FEATURES.md](PENDING-FEATURES.md)** — Live checklist of shipped vs. upcoming features
- **[concept-clusters/CC-memport-frontend-design.md](concept-clusters/CC-memport-frontend-design.md)** — Concept Cluster on our Apple-meets-Tufte front-end design philosophy

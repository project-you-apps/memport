# ✈ Memport — Air Traffic Control for Autonomous Agent Teams

**Persistent memory, human-in-the-loop safety gates, and local-first multi-agent orchestration — in one zero-dependency Python workbench.**

> *Part of the [project-you-apps](https://github.com/project-you-apps) / Mem\*Suite ecosystem alongside **Membot** (persistent semantic cartridges) and **Membraine** (safe headless-Chromium web reader).*

![Memport v0.6 Flight Deck running the 6-Agent Polymath Research Colloquium](docs/assets/memport-polymath-colloquium.jpg)
*Live Flight Deck: Guarded Controller's Chair (`TOWER · GUARDED`), a 6-scientist **Polymath Research Colloquium** (`COMPLETED` emerald halo + Shared Blackboard `team-polymath-lab`), a locally generated Working Paper Abstract with Convergence vs. Clashes table & 3 falsifiable experiments (`qwen2.5:14b` + `gemma4:latest`), and live `Hold at Gate` / ATC Radio handoffs.*

---

## Why Memport Exists

Most multi-agent tools treat agents as **stateless, ephemeral scripts**: close the tab and everything they learned evaporates; let them run unsupervised and they either burn frontier API tokens or take unsafe actions.

**Memport** approaches multi-agent work like an **Air Traffic Control (ATC) Tower**:
- **Memory First (via Membot):** Every pilot flies with its own persistent semantic cartridge (plus optional Shared Team Blackboard carts), carrying `agent_id` attribution, **Why Notes** (`reasoning`), and **Hot Stack** working-memory pointers across days and model swaps.
- **Safety First:** Built-in **`🚦 Hold at Gate`** checkpoints, Master **`⏸ HOLD ALL`** emergency brake, **Principal Task-Locks (`🔒`)**, **`🔒 USER ONLY`** private resources, and a **Guarded Controller's Chair** that protects your core memory from accidental worker dispatch.
- **Local Scouts → Frontier Finisher Economics:** Let free local Ollama models (`qwen2.5:14b`, `gemma4:latest`, `qwen3:8b`) and free **Cloudflare Workers AI** scouts do 90% of the daily research, synthesis, and drafting into Membot carts — then call in a Frontier LLM (`Claude`, `Gemini`, etc.) *only* when you want a flagship finish.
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

## 60-Second Quickstart

1. **Clone Memport:**
   ```bash
   git clone https://github.com/project-you-apps/memport.git
   cd memport
   ```
   *(Optional: `pip install -r requirements-optional.txt` for direct `.cart.npz` inspection and rich Markdown draft previews — Memport runs cleanly with Python 3.10+ stdlib alone!)*
2. **Start Ollama** (with at least one local model, e.g., `ollama pull qwen2.5:14b` or `ollama pull gemma4:latest`).
3. **Start Membot** on port `8250` *(optional — Memport still runs cleanly with its built-in SQLite fallback if Membot is offline)*.
4. **Start Membraine** on port `8300` *(optional — enables full-article reading with prompt-injection scanning)*.
5. **Launch Memport:**
   ```bash
   python server.py --host 127.0.0.1 --port 8350
   ```
   *(Optional env vars: `MEMPORT_CARTRIDGES_DIR`, `MEMPORT_MEMBOT_URL`, `MEMPORT_MEMBRAINE_URL`, `MEMPORT_OLLAMA_URL`, `MEMPORT_DEFAULT_MODEL`, plus `CF_ACCOUNT_ID` + `CF_API_TOKEN` for parallel Cloudflare Workers AI scouts.)*
6. Open **`http://127.0.0.1:8350`** in your browser — the built-in **6-step Interactive Preflight Tour** walks you through your first live flight, or jump straight into our **[📖 15-Minute Hands-On Tutorial (Up to Your Elbows)](docs/07-hands-on-tutorial.md)**!

---

## 📚 Memport Mini-Wiki

Short, focused guides — pick any topic and read in ~2 minutes:

| Guide | What You'll Learn |
|---|---|
| **[01 · Quickstart & First Flight](docs/01-quickstart.md)** | Prerequisites, startup order, running your first 3-stage `AI Newsroom` pass, Chat Room basics, and VRAM tips |
| **[02 · Flight Deck, Desk View & Floating Palettes](docs/02-flight-deck-and-controls.md)** | Guarded Controller's Chair, Bay Cards, Live Streaming Progress Bars, Adobe-style Floating Palettes (`❐`), `◫ Layouts`, `TERSE/VERBOSE` Footprints, and `🖥 Desk View` |
| **[03 · Teams, Autopilot & Safety Controls](docs/03-teams-autopilot-and-safety.md)** | `MANUAL` / `AUTO` / `AUTOPILOT` (3-pass batching), `🚦 Hold at Gate`, `🌀 Wrap Up`, `⏸ HOLD ALL`, Principal Task-Locks (`🔒`) & `✓ Ack & Release`, Cue Interjections, and Per-Story Draft Buffers |
| **[04 · Persistent Memory, Why Notes & Concept Clusters](docs/04-memory-and-concept-clusters.md)** | Membot cartridges, Why Notes (`reasoning`), Targeted `membox_search` Episodic Recall, Hot Stacks, Shared Team Blackboard Carts, and Concept Clusters (`CC`) |
| **[05 · Blueprints, Team Hangars, Resources & Tools](docs/05-blueprints-resources-and-tools.md)** | **Team Hangars** (`Park Team` / `Roll Out` / `Atomic Swap`) vs. 10 Active Bays, 8 Safety-First Mission Blueprints (Newsroom, Personal Assistant, Office Manager, Repo Cartographer, Tech Radar CC, Polymath Colloquium, PR Review & Security Guardian, Incident Postmortem), Scoped `📦 Resources`, Per-Bay Tool Allowlists (incl. read-only `repo_scan`, `paper_search`, `cf_image_gen`), RSS Wire/Broadcast, and Flight Scheduler |
| **[06 · Native MCP Server & Hybrid Cloud/Local Fleet](docs/06-mcp-api-and-hybrid-fleet.md)** | Connecting Antigravity / Claude Code / Cursor to `POST /mcp` (10 typed tools), **Cloudflare Workers AI Control Center** (Live Model Catalog, 6-Signal Auto-Dispatch, Neuron Guard, Flux Image Studio), and Ollama VRAM tuning |
| **[07 · Hands-On Tutorial: Up to Your Elbows in 15 Minutes](docs/07-hands-on-tutorial.md)** | **Start here after cloning!** 8 step-by-step live missions: `AI Newsroom` flight, Managing Editor interjections & `📥 My Desk` pop-up DMs, Team Hangar atomic swaps, read-only `repo_scan` audit, free Cloudflare `.env` + Flux art, parallel cloud Job Tickets, Membot Why Notes, and MCP hooks |

---

## Project Planning & Design Notes
- **[MEMPORT-ROADMAP.md](MEMPORT-ROADMAP.md)** — Architecture evolution & milestone log
- **[PENDING-FEATURES.md](PENDING-FEATURES.md)** — Live checklist of shipped vs. upcoming features
- **[concept-clusters/CC-memport-frontend-design.md](concept-clusters/CC-memport-frontend-design.md)** — Concept Cluster on our Apple-meets-Tufte front-end design philosophy

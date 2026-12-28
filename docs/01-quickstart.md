# 01 · Quickstart & First Flight

*← [Back to Memport Wiki Home](../README.md) · Next: [02 · Flight Deck, Desk View & Floating Palettes →](02-flight-deck-and-controls.md)*

Get from zero to your first autonomous multi-agent flight in under 5 minutes.

> **Fastest Path (Docker):** Want **Memport + Membot** wired up automatically with zero Python/venv setup? Run:
> ```bash
> git clone https://github.com/project-you-apps/memport.git && cd memport
> cp .env.example .env   # Set MEMBOT_API_KEY + MEMBOT_PRINCIPAL
> docker compose up --build
> ```
> Then open **`http://127.0.0.1:8350`** (host Ollama is auto-bridged via `host.docker.internal:11434`, and finished drafts land right in `./drafts/`). Or follow the native Python steps below!

---

## 1. Prerequisites

- **Python 3.10+** *(tested on Python 3.13; pure standard library! Optional: `numpy` for direct `.cart.npz` inspection and `markdown` for rich draft previews).*
- **Ollama** running locally on `http://127.0.0.1:11434` with 1–2 models installed:
  ```powershell
  ollama pull qwen2.5:14b      # Fast, sharp analyst/researcher (~8.4 GB, fits in 16 GB VRAM)
  ollama pull gemma4:latest    # Strong writer with built-in reasoning (~9.0 GB)
  # Optional ultra-fast 8B scout for tight VRAM:
  ollama pull qwen2.5:7b       # ~4.4 GB
  ```
- *(Recommended)* **[Membot MCP Server](https://github.com/project-you-apps/membot)** running on `http://127.0.0.1:8250/mcp` for persistent semantic `.cart.npz` cartridges, attribution & Why Notes:
  ```powershell
  git clone https://github.com/project-you-apps/membot.git
  cd membot
  # Confine Membot to a dedicated cartridges folder (and allow Memport's "Create Missing Carts" button):
  $env:MEMBOT_CARTRIDGE_DIRS = "$PWD\cartridges"
  $env:MEMBOT_ALLOW_CREATE = "1"
  $env:MEMBOT_PRINCIPAL = "Your Name"
  $env:MEMBOT_RATE_LIMIT_LOOPBACK_EXEMPT = "1"   # localhost-only single-machine setups
  python membot_server.py --transport http --port 8250 --writable
  ```
  *(Memport still starts cleanly with its built-in SQLite fallback if you skip Membot, and warns you before takeoff if `8250` is offline.)*
- *(Optional)* **[Membraine MCP Server](https://github.com/project-you-apps/membraine)** on `http://127.0.0.1:8300/sse` for headless-Chromium primary-source article reading with 5-layer prompt-injection defense.
- *(Optional)* **[Vector+ Studio](https://github.com/project-you-apps/vector-plus-studio)** for drag-and-drop browser ingestion of PDFs, spreadsheets, and screenshots into Membot cartridges.

> **Windows Tip:** Launch Membot and Memport in a **regular (non-elevated)** PowerShell window so created `.cart.npz` files stay readable by all your local tools without Administrator ACL friction.

---

## 2. Start Memport

```powershell
python server.py --host 127.0.0.1 --port 8350
```

You should see a clean preflight readout confirming your live connections:
```text
Proto-Memport ATC listening on http://127.0.0.1:8350
  Native MCP : http://127.0.0.1:8350/mcp
  Membot MCP : http://127.0.0.1:8250/mcp
  Membraine  : http://127.0.0.1:8300/sse (ONLINE)
  Ollama API : http://127.0.0.1:11434 (models: gemma4:latest, qwen2.5:14b, ...)
```

Open **`http://127.0.0.1:8350`** in Chrome, Edge, or Firefox.

---

## 3. Your First 3-Stage Autonomous Flight (`AI Newsroom`)

1. **Check the top status pills:** Confirm `GPU: IDLE`, `Membot 8250: ONLINE`, and `Membraine 8300: ONLINE` (or `offline` if you skipped Membraine — RSS headlines still work!).
2. **Assign fast VRAM-friendly models (if needed):** Click **`❐`** on any Bay Card to open its Floating Palette and pick `qwen2.5:14b` or `gemma4:latest` — or open **💬 Chat Room** and click **`⚡ Fast Chat (14B)`**.
3. **Launch the Team:** On the **`✈ AI Newsroom`** card in the left rail:
   - Make sure mode is set to **`AUTO`** (1 complete pass).
   - Type an optional brief (or leave blank to pull today's live AI RSS wire) and click **`▸ Launch Team`**.
4. **Watch the live streaming progress bars:**
   - **Stage 1 (`ai-researcher`)** fetches live RSS feeds + deep-reads top links via Membraine → imprints to `newsroom-research`.
   - **Stage 2 (`ai-analyst`)** reads Stage 1's leads → synthesizes an industry thesis → imprints to `newsroom-analysis`.
   - **Stage 3 (`ai-journalist`)** reads both upstream carts on a clean canvas → writes a hyperlinked Markdown post → saves to `drafts/newsroom-post-*.md`!
5. **Review & Sign Off:**
   - The `AI Newsroom` card lights up with a **green `COMPLETED` halo**.
   - Open the **`Drafts & Docs (Shared)`** tab to read the finished article (or click **`📡 RSS`** for the live RSS 2.0 feed).
   - Click **`✓ Ack & Release`** on the team card to officially release the task lock back to `IDLE`.

---

## 4. Try the Discord-Style Chat Room (`💬 Chat Room`)

Open the **`💬 Chat Room`** tab (`#ai-newsroom`):
- **Talk directly to a pilot:** Type `@ai-analyst What's the biggest risk in today's stories?` — the pilot auto-launches, reads the last 7 chat messages for context, streams a live progress bar, and replies right in `#ai-newsroom` with clickable links!
- **Casual team check-in:** `@ai-newsroom Are you ready?` stays conversational without triggering a full pipeline.
- **Launch from Chat:** Prefix with `/launch @ai-newsroom Cover local LLM quantization` to start a full editorial cycle from Chat.

---

## 5. Free Local VRAM Speed Boost (16 GB GPU Tip)

If you run Ollama on a 12–16 GB GPU (like an RTX 4080 SUPER), enable Flash Attention and 8-bit KV-cache quantization once in PowerShell, then restart Ollama from the system tray:

```powershell
[Environment]::SetEnvironmentVariable("OLLAMA_FLASH_ATTENTION", "1", "User")
[Environment]::SetEnvironmentVariable("OLLAMA_KV_CACHE_TYPE", "q8_0", "User")
```

This cuts KV-cache VRAM in **half**, keeping `qwen2.5:14b` and `gemma4:latest` 100% inside GPU VRAM with zero host-RAM spillover!

---

*Next: [02 · Flight Deck, Desk View & Floating Palettes →](02-flight-deck-and-controls.md)*

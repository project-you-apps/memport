# 06 · Native MCP Server & Hybrid Cloud/Local Fleet

*← [05 · Blueprints, Resources & Tools](05-blueprints-resources-and-tools.md) · [Wiki Home](../README.md) · Next: [07 · Hands-On Tutorial →](07-hands-on-tutorial.md)*

Memport is designed to play nicely with **both** your frontier coding agents (Antigravity, Claude Code, Cursor, T3 Code) **and** off-GPU cloud worker pools like Cloudflare Workers AI.

---

## 1. Native Streamable-HTTP MCP Server (`POST /mcp`)

Memport exposes a built-in JSON-RPC 2.0 **Model Context Protocol (MCP)** endpoint right alongside the web UI at:

```text
http://127.0.0.1:8350/mcp
```

Add it to your MCP client config (Antigravity, Claude Code, Cursor, etc.) to give your supervising Frontier LLM direct Air Traffic Control over your local fleet:

```json
{
  "mcpServers": {
    "memport": {
      "url": "http://127.0.0.1:8350/mcp"
    }
  }
}
```

### All 10 Built-In MCP Tools

| Tool | What It Does |
|---|---|
| `memport_state` | Live ATC snapshot (teams, bays, GPU lock, Membot/Membraine health, open cues/tickets, newest drafts) |
| `memport_launch_team` | Launch a team cycle (`team_id`, optional `brief`) |
| `memport_takeoff` | Launch a specific worker bay (`bay_id`, optional `mission`, `fuel_preset`) |
| `memport_send_cue` | Send a steering order, `[Encourage]`, `[Elaborate]`, or team broadcast (`to_agent="team:ai-newsroom"`) |
| `memport_chat_post` | Post a message into `#ai-newsroom`, `#job-board`, or `#tower-lounge` as Tower or a human handle |
| `memport_post_ticket` | Post a new open Job Ticket for autonomous `Auto-Claim` bays |
| `memport_claim_ticket` | Assign & launch a specific bay on an open Job Ticket |
| `memport_wrap_up` | Fire the TV-Producer `🌀 Wrap Up` signal to halt follow-up detours on a team |
| `memport_hold_all` | Engage or release the Master `⏸ HOLD ALL` emergency brake |
| `memport_read_draft` | Read a generated Markdown draft cleanly from `drafts/` |

---

## 2. True Parallel Cloud Scouts, 6-Signal Auto-Dispatch & Flux.1 Studio (Cloudflare Workers AI)

Local Ollama runs one GPU flight at a time under `_OLLAMA_LOCK` to protect your desktop GPU from OOM crashes. To fly fast scout/triage bays in **true parallel** right alongside your local GPU — and generate editorial header art — on Cloudflare's **`10,000` free daily neurons** tier:

1. Create a local `.gitignore`d `.env` file in your Memport folder (never committed to git, never exposed to the browser):
   ```dotenv
   CF_ACCOUNT_ID=your-cloudflare-account-id
   CF_API_TOKEN=your-cloudflare-workers-ai-token
   ```
   *(You can create a least-privilege token in 30 seconds in Cloudflare Dashboard → **AI → Workers AI → Use REST API → Create a Workers AI API Token**.)*
2. Click the **`☁ CF:`** pill in the top ATC bar to open the **Cloudflare Workers AI & 6-Signal Auto-Dispatch Control Center**:
   - Click **`🔄 Reload .env`** (zero server restart needed!) and **`⚡ Test Connection`** for a live radio check.
   - Monitor the **Daily Free Neuron Fuel Gauge** (`10,000n/day`, resets `00:00 UTC`) and tune your **Failover Soft-Cap %** (default `90%`).
   - Test any of the **6 curated Workers AI models**: `llama-3.1-8b-instruct-fast`, `llama-3.2-3b-instruct`, `gemma-3-12b-it`, `mistral-small-3.1-24b-instruct`, `qwen2.5-coder-32b-instruct`, and `llama-3.3-70b-instruct-fp8-fast`.
   - Use the built-in **🎨 Flux.1 Schnell Image Studio** (`@cf/black-forest-labs/flux-1-schnell`) — or check **`cf_image_gen`** in any writer bay's Floating Palette (`❐`) to auto-generate and embed a header illustration at the top of every saved Markdown draft!
3. **Deterministic 6-Signal Auto-Dispatch** (runs automatically before takeoff and logs `[DISPATCH]` in every bay's Step Trail):
   1. **Privacy Gate:** Bays marked **`🔒 Local Only`**, holding `repo_scan`, mounted on a **Sealed Cart**, or handling `USER ONLY` / `PII` missions are **hard-locked to your local GPU** (never offloaded to the cloud).
   2. **Direct Override:** Uncheck **`⚡ Auto-Dispatch`** on a bay (or globally) to pin its exact model.
   3. **Neuron Guard:** Automatically fails over from Cloudflare back to local Ollama once daily usage crosses your soft-cap (default `90%`).
   4. **GPU-Busy Parallel Offload:** When your local GPU is busy running a heavy model, eligible `brief` / `standard` / chat flights offload to Cloudflare in **true parallel**!
   5. **Fuel Weight:** Heavy `feature` / `12k` synthesis stays on your local Heavy GPU unless explicitly assigned to a cloud model.
   6. **Upgrade-on-Retry:** Retrying with `upgrade_on_retry=true` steps up one aircraft class (`C1 → C2 → C3`).

---

## 3. Useful REST Endpoints & Automations

Because Memport is a clean local HTTP/1.1 API, you can also trigger workflows from Windows Task Scheduler, cron, or scripts:

- `GET /api/health` — quick liveness + version + Membraine status
- `GET /api/state` — full ATC state snapshot
- `GET /feeds/ai-newsroom.xml` — live RSS 2.0 XML broadcast of completed drafts
- `GET /api/blueprints` & `GET /api/team/<id>/export` — list built-in Blueprints or export any team as JSON
- `POST /api/team/<id>/launch` — launch a team (`{"brief": "...", "principal": "..."}`)
- `POST /api/team/<id>/ack` — acknowledge completion & release Team task-lock

---

## 4. Quick Troubleshooting

| Symptom | Quick Fix |
|---|---|
| `Ollama HTTP 500: model requires more system memory` | Close heavy background RAM hogs (Docker Desktop / `wsl --shutdown`), set `OLLAMA_FLASH_ATTENTION=1` + `OLLAMA_KV_CACHE_TYPE=q8_0` and restart Ollama, or switch the bay to a smaller VRAM-native model (`qwen2.5:7b` / `llama3.1:8b`). *(GGUFs that reject Ollama's `think` flag auto-fallback cleanly in v0.7.0!)* |
| `Ollama HTTP 404: model not found` | Run `ollama pull <model>` or click **`Sync`** and choose an installed model in the bay's Floating Palette (`❐`). |
| `Permission denied` on older `.cart.npz` files (Windows) | Always start Membot & Memport in a **non-elevated** shell; fix legacy Admin-created carts once in an Admin PowerShell with `icacls "<cartridges_dir>\*" /grant "${env:USERNAME}:(F)" /T`. |
| `Membraine 8300: offline` | Memport still works cleanly on RSS headlines & `web_search`! Start Membraine on `8300` anytime and click **`Sync`** to re-enable full-article deep-reading. |

---

*Next: [07 · Hands-On Tutorial: Up to Your Elbows in 15 Minutes →](07-hands-on-tutorial.md) · [Back to Memport Wiki Home](../README.md)*

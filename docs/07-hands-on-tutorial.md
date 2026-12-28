# 07 · Hands-On Tutorial: Up to Your Elbows in 15 Minutes

*← [06 · Native MCP & Hybrid Fleet](06-mcp-api-and-hybrid-fleet.md) · [Wiki Home](../README.md)*

Welcome aboard! This 11-mission walkthrough takes you from a fresh `git clone` to flying local Ollama pilots, interjecting like a Managing Editor, swapping whole teams in the **Team Hangar**, auditing a codebase with **`repo_scan`**, dispatching parallel zero-VRAM **Cloudflare Workers AI** scouts & **Flux** illustrations, running **Ambient editorial meetings**, testing **`📋 Team Tasklists`**, **`🚨 Hold the Presses!`** preemptive interrupts, and **mid-flight `429` failover with 100% preserved context**, and editing drafts across the **Editorial Desk** & **Expandable Flight Bay Pad**.

You can complete **Preflight + Missions 1–4 & 7–11** 100% locally with **zero API keys**, and unlock **Missions 5–6 & live `429` failover** with a free Cloudflare Workers AI token (`10,000` free neurons/day).

---

## Preflight: Clone & Boot (2 Minutes)

### 1. Clone Memport
```bash
git clone https://github.com/project-you-apps/memport.git
cd memport
```
*(Optional but recommended for rich Markdown draft previews and direct `.cart.npz` inspection:)*
```bash
pip install -r requirements-optional.txt
```
> **Zero-dependency fallback:** Memport runs cleanly on Python 3.10+ standard library alone even if you skip `requirements-optional.txt`.

### 2. Have at Least One Local Ollama Model Ready
Make sure [Ollama](https://ollama.com) is running on `http://127.0.0.1:11434` and pull one fast model + one strong writer (or just `qwen2.5:7b` if you're on an 8 GB GPU):
```bash
ollama pull qwen2.5:14b      # fast 14B in-VRAM scout & analyst (~8.5 GB)
ollama pull gemma4:latest    # strong writer & synthesizer (~9 GB)
```
> **32 GB RAM / 12–16 GB VRAM Tip (Windows/Linux):** By default Ollama keeps previously used models loaded in RAM for 5 minutes. Setting `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_FLASH_ATTENTION=1`, and `OLLAMA_KV_CACHE_TYPE=q8_0` keeps RAM crisp when switching models!

### 3. Recommended Companion: Start [Membot](https://github.com/project-you-apps/membot) on `:8250` (Plus Optional [Membraine](https://github.com/project-you-apps/membraine) & [Vector+ Studio](https://github.com/project-you-apps/vector-plus-studio))
All Mem\*Suite companion tools live in **[github.com/project-you-apps](https://github.com/project-you-apps)**:
- **[Membot (`:8250`)](https://github.com/project-you-apps/membot) *(Recommended — powers Mission 7 & persistent memory)*:** Gives every agent a portable, persistent semantic `.cart.npz` cartridge (with `agent_id` attribution, **Why Notes**, and tamper-evident **Sealed Carts**). Start it in a second terminal:
  ```bash
  git clone https://github.com/project-you-apps/membot.git
  cd membot
  # Optional: confine to a dedicated folder & allow Memport's 1-click "Create Missing Carts" button:
  #   export MEMBOT_CARTRIDGE_DIRS="$PWD/cartridges"
  #   export MEMBOT_ALLOW_CREATE=1 MEMBOT_PRINCIPAL="Your Name" MEMBOT_RATE_LIMIT_LOOPBACK_EXEMPT=1
  python membot_server.py --transport http --port 8250 --writable
  ```
- **[Membraine (`:8300`)](https://github.com/project-you-apps/membraine) *(Optional)*:** Headless-Chromium primary-source web reader with a 5-layer prompt-injection defense pipeline.
- **[Vector+ Studio](https://github.com/project-you-apps/vector-plus-studio) *(Optional)*:** Browser front end to drag-and-drop PDFs, spreadsheets, or screenshots straight into Membot cartridges.
- **Want to test Memport first without companions?** Neither is required to boot! If Membot or Membraine isn't running, Memport still flies cleanly using its built-in SQLite deliverables store, live RSS feeds, and zero-key web/arXiv search (and shows a friendly warning before launch when Membot `8250` is offline).

### 4. Start the Air Traffic Control Server
*(On Windows, launch from a **normal, non-elevated** terminal so local file permissions stay clean.)*
```bash
python server.py --host 127.0.0.1 --port 8350
```
Open **`http://127.0.0.1:8350`** in your browser. Click **`🎓 Tour`** in the top bar for the **10-step Interactive Spotlight Walkthrough** — or jump straight into the missions below!

---

## Mission 1 · Your First Multi-Agent Flight (`AI Newsroom`, 3 Min)

1. **Notice the top-left `CONTROLLER'S CHAIR · ATC TOWER` (`TOWER · GUARDED`):**
   - This is *your* protected seat. Memport refuses to send your Controller bay on worker errands unless you explicitly confirm — keeping your core memory safe from accidental dispatch.
2. **Inspect the `✈ AI NEWSROOM` Team Deck on the left:**
   - Three worker bays are pre-wired in sequence: **`ai-researcher` → `ai-analyst` → `ai-journalist`**.
   - Check that the mode toggle in the team header is set to **`AUTO`** (1 clean end-to-end pass, then stops cleanly).
3. **Optional — Pick Your Installed Models First:**
   - Click **`❐`** (Pop Out Floating Palette) on any bay card to pick an installed Ollama model (e.g., `qwen2.5:14b` for Researcher & Analyst, `gemma4:latest` for Journalist).
4. **Click `▸ Launch Team`!**
   - Optionally type a brief in the team brief box first (e.g., *"Focus on open-source AI agents and local inference tooling"*), or leave it blank for today's live wire.
   - **Watch the live telemetry:**
     - Bay `B01` flips to **`IN_FLIGHT`** and shows a real-time Ollama streaming progress bar (`Loading → 💭 Thinking → ✍️ Writing %` + `tok/s` + live text preview).
     - Click the 1-line ticker on any bay card to open its chronological **👣 Step Trail (Footprints)** modal (`TAKEOFF → DISPATCH → RSS_FETCH → MODEL_OUTPUT → DRAFT_SAVED`).
     - When Stage 1 lands, Memport automatically relays a yellow handoff cue to Stage 2 (`ai-analyst`), then Stage 3 (`ai-journalist`).
5. **Read Your Published Draft & Live RSS Broadcast:**
   - When the team card lights up with an **emerald `✓ COMPLETED` halo**, open the **`Drafts & Docs (Shared)`** tab in the center panel.
   - Click **`✏️ Set Masthead`** (or click **`🏷 Name Blog`** to ask the crew in `#ai-newsroom` to pitch publication names!) — then click **`📡 RSS`** on the team card to see your live RSS 2.0 XML broadcast at `http://127.0.0.1:8350/feeds/ai-newsroom.xml`!
6. **Acknowledge & Release the Crew:**
   - Notice the **`🔒 Managing Editor`** task-lock pill on the finished team card (preventing other operators or Job Tickets from hijacking your crew before you review their work).
   - Click **`✓ Ack & Release`** to unlock the team back to `IDLE`.

---

## Mission 2 · Be the Managing Editor (Interjections, Steering & `📥 My Desk`, 2 Min)

Memport isn't a fire-and-forget black box — you're in the tower:

1. **Inspect & Interject on a Yellow Cue:**
   - Anytime a bay shows a pulsing yellow cue pill (e.g. `1 cue`), click the pill to open the **Cue Inspector Modal**.
   - You can read the exact agent-to-agent handoff and inject an inline **Managing Editor Override** (*"Great angle, keep that section to two punchy sentences at the end!"*) right into the handoff before the next stage finishes.
2. **Stage a Pre-Flight Steering Note in a Floating Palette (`❐`):**
   - Click **`❐`** on any bay card to undock its **Adobe-style Floating Palette** (drag it anywhere, resize it, and click **`◫ Layouts`** in the top bar to save your favorite layout!).
   - Type a note in the **`Staged pre-flight / steering note`** box at the bottom of the palette — notice that changing Fuel, Model, or Tool checkboxes **never clears your typed note**.
   - Leave text sitting there *without* clicking Send: the next time you hit **`▸ Take Off`** or assign that bay a **Job Ticket**, Memport automatically bundles your staged note straight into its mission! *(Or click **`Queue`** to store it in the Comms Bus, or **`Send`** to launch immediately.)*
3. **Explore `💬 Chat Room` & `📥 My Desk`:**
   - Open **`💬 Chat Room`** and type `@ai-journalist pitch 3 punchy headlines for today's draft` — mentioning a pilot dispatches a live conversational reply right in `#ai-newsroom`! Hover over any of your own messages and click **`📌 Pin as Rule`** to turn an editorial note into a permanent scoped Team Resource.
   - Open **`📥 My Desk`** (your private operator workspace):
     - **Top pane:** Direct Messages (`DM_USER:`) from agents — whenever an agent sends a `DM_USER:` alert, a pop-up banner slides up in the bottom-right corner (click **`🔔 Desktop Pop-Ups`** if you want native OS notifications too!).
     - **Bottom pane:** Your private `🔒 USER ONLY` scratchpad (auto-saved in local SQLite, never shown to agents) with 1-click **`📋 → Job Ticket`**, **`🔒 → Private Resource`**, and **`📢 → Radio`** buttons.

---

## Mission 3 · Team Hangars & 1-Click Atomic Swaps (2 Min)

Memport keeps **10 active worker bays** on the tarmac so your Flight Deck stays scannable, while storing an **unlimited library of waiting teams** in the **Team Hangar**:

1. **Park a Whole Team in One Click:**
   - On the idle `AI Newsroom` deck (after clicking `✓ Ack & Release`), click **`🏠 Park Team`**.
   - All 3 bays roll cleanly off the tarmac into the **Team Hangar** — freeing 3 slots while keeping 100% of their cartridges, models, tools, `Hold at Gate` flags, RSS feeds, masthead, and scoped resources intact!
   - A compact **`🏠 Team Hangar (1 parked) · Roll Out / Swap →`** shelf appears in the left sidebar.
2. **Deploy a New Safety-First Blueprint (`🏠 Hangar & Teams → 📋 Blueprints`):**
   - Click **`🏠 Hangar & Teams`** in the top bar, then switch to **`📋 Blueprints`**.
   - Browse all **8 Safety-First Blueprints** (`AI Newsroom`, `Personal Assistant`, `Office Manager`, `Repo Cartographer`, `Tech Radar CC`, `Polymath Research Colloquium`, `PR Review & Security Regression Guardian`, and `Incident Postmortem & Runbook Desk`).
   - Click **`▸ Deploy Blueprint`** on **`🛡️ PR Review & Security Regression Guardian`** (`3 bays`).
   - *(Tip: Even when your tarmac is `9/10` full, Blueprints and **`🏠 Team Hangar`** compute exact slot-fit math — `free_bays + freed_bays >= incoming_size` — and offer a 1-click **`⇄ Swap & Deploy`** or **`⇄ Swap onto Tarmac`** atomic swap!)*

---

## Mission 4 · Run a Read-Only Code Audit (`repo_scan` + `🚦 Hold at Gate`, 2 Min)

Let's point **`🛡️ PR Review & Security Regression Guardian`** at Memport's own repository:

1. Check the **`🛡️ PR Review & Security Regression Guardian`** deck on the tarmac:
   - Stage 1 (`pr-diff-scout`) and Stage 2 (`pr-sec-auditor`) hold the strictly read-only **`repo_scan`** tool (runs `git status`/`log`/`diff --stat`, inventories source files, flags stubs/`TODO`s, `eval`/`exec`, `shell=True`, bare `except`, unsafe loads, TLS-off, and `.innerHTML` XSS sinks — while auto-redacting any long token-like strings!).
   - Notice Stage 3 (`pr-verdict`) has **`🚦 Hold at Gate` ARMED** by default!
   - Also notice: any bay holding `repo_scan` is **automatically Privacy-Gated (`🔒 Local Only`)** so your local source code never gets auto-offloaded to external cloud models!
2. Type a brief like *"Audit server.py and index.html for security risks or forgotten stubs"* and click **`▸ Launch Team`**.
3. Watch Stage 1 and Stage 2 complete — then notice the team **pauses cleanly in `HOLDING`** right before Stage 3 (`pr-verdict`)!
4. Inspect Stage 2's findings in **Flight Log** or **Cart & Search**. When you're happy with the audit, click **`▸ Clear Gate (pr-verdict)`** to let Stage 3 write the final **PR Verdict & Fix Plan** into **Drafts & Docs**!

---

## Mission 5 · Add Free Parallel Cloud Scouts & Flux Art (Cloudflare Workers AI, 3 Min)

Want `70B` / `120B` / `Gemma-4-26B` scouts flying in **true parallel** alongside your local GPU — with **0.0 GB local RAM/VRAM** and **10,000 free neurons every day**?

1. **Create a 30-Second Scoped Token:**
   - In the [Cloudflare Dashboard](https://dash.cloudflare.com), go to **AI → Workers AI → Use REST API → Create a Workers AI API Token** (least-privilege, scoped only to your own account).
2. **Save It Strictly Locally (`.gitignore`d):**
   - Create `memport/.env` (already in `.gitignore` — never committed, never sent to the browser):
     ```dotenv
     CF_ACCOUNT_ID=your_account_id_here
     CF_API_TOKEN=your_workers_ai_token_here
     ```
3. **Hot-Reload & Radio-Check Inside Memport:**
   - Click the **`☁ CF:`** pill in the top ATC bar to open the **Cloudflare Workers AI & 6-Signal Auto-Dispatch Control Center**.
   - Click **`🔄 Reload .env`** (no server restart needed!), then click **`⚡ Test Connection`** — within ~1 second you'll see a live radio check reply and your masked Account ID!
4. **Browse the Live Cloudflare Model Catalog & Pin Favorites:**
   - Search your account's live Workers AI catalog (`gemma-4`, `deepseek`, `qwen`, `gpt-oss`, `llama-3.3`, `flux`).
   - Click **`Test`** on any model to latency-check it, or **`📌 Pin`** to add it permanently to every bay's model dropdown!
5. **Try the 🎨 Flux Image Studio:**
   - Pick `flux-1-schnell` or `flux-2-klein-9b`, type *"Minimalist editorial magazine cover of a retro-futuristic AI air traffic control tower at twilight, no text"*, and click **`🎨 Generate (~250n)`**!
   - **Bonus:** Open `ai-journalist`'s Floating Palette (`❐`) and check **`cf_image_gen`** — future Markdown drafts saved by `ai-journalist` will automatically generate and embed a custom header illustration right at the top of the post!
6. **How 6-Signal Auto-Dispatch Works Automatically:**
   - With **`Enable 6-Signal Auto-Dispatch`** checked, whenever your local GPU is busy (`GPU: INFERENCE ACTIVE`), eligible `brief` / `standard` / chat flights on non-private bays automatically offload to Cloudflare in **true parallel** — while **`🔒 Local Only`** bays, `repo_scan`, and **Sealed Carts** stay strictly on local GPU, and any usage above your **Failover Cap (`90%`)** cleanly fails back to Ollama!

---

## Mission 6 · Dispatch & Steer a Parallel Cloud Job Ticket (2 Min)

1. Click **`+ Dock Agent`** (top of left sidebar) — name it `Cloud Scout`, role `generalist`, model `cf/@cf/meta/llama-3.3-70b-instruct-fp8-fast`, and click **`Dock Bay`**.
   - *(Tip: Click **`❐`** on `cloud-scout` and check `weather` + `web_search` if you want it to do live forecasts & web lookups!)*
2. In the right-hand column, switch to the **`Job Tickets`** tab.
3. Post a ticket: Title `Portland 7-day weather & umbrella check`, Capability `weather`, click **`Post Ticket`**.
4. *(Optional)* Pop out `cloud-scout`'s Floating Palette (`❐`) and type a pre-flight note in its steering box without hitting Send: *"Format as a 3-bullet executive brief with emoji."*
5. Back on the Job Ticket card, select **`cloud-scout (☁ meta/llama-3.3-70b-...)`** in the dropdown and click **`Claim & Fly ▸`**!
   - Watch it fly in **~3–5 seconds** with zero local GPU usage (even while a local Ollama team is busy!).
   - Try the mid-flight Job Ticket card controls anytime: **`⏸ Pause`**, **`✏️ Edit`** (sends a live `RED` steering order if mid-flight!), **`↺ Reopen`** (detach & reassign to a different bay), and **`✕ Kill`**.

---

## Mission 7 · Explore Persistent Memory, Why Notes & Shared Blackboards (2 Min)

1. Click the **`Cart & Search`** tab and open the **Cartridge Switcher Dropdown** (top-left of the toolbar) to browse any `.cart.npz` cartridge on disk (including individual bay carts, Shared Team Blackboards, and Concept Clusters!).
2. Type a natural-language query into the search box and click **`Search`**:
   - Each hit displays its semantic score, **`agent_id`** attribution, tags, and hydrated **Why Note (`reasoning`)** explaining *why* that agent wrote the passage.
   - Any cartridge sealed with Membot's tamper-evident seal displays a **`🔒 SEALED`** integrity badge (append-only notes).
3. Click **`+ Shared Cart`** on any Team Deck header to give a team an optional **Shared Team Blackboard** (`team-<id>.cart.npz`) alongside its private per-role carts.
4. **Tune Per-Bay Memory Aperture:** Open any bay's Floating Palette (`❐`) and choose **`🎯 Laser (k=3)`** (lean VRAM/RAM for 8B scouts), **`⚖ Balanced (k=6)`**, or **`🔭 Deep (k=12)`** (wide semantic recall for Analysts & PI Synthesizers) right beside its Fuel dropdown!

---

## Mission 8 · Plug In Your Frontier Coding Agent + Calm `🖥 Desk View` (1 Min)

1. **Connect Antigravity, Claude Code, or Cursor to Memport's Native MCP Server:**
   Add this to your MCP client config:
   ```json
   {
     "mcpServers": {
       "memport": {
         "url": "http://127.0.0.1:8350/mcp"
       }
     }
   }
   ```
   Your frontier coding agent now has 10 typed ATC tools (`memport_state`, `memport_launch_team`, `memport_takeoff`, `memport_send_cue`, `memport_chat_post`, `memport_post_ticket`, `memport_claim_ticket`, `memport_wrap_up`, `memport_hold_all`, `memport_read_draft`) — letting free local/Cloudflare scouts do the legwork while your frontier LLM supervises or finishes flagship drafts!
2. **Switch to Calm Studio Mode:**
   - Click **`🖥 Desk View`** in the top bar anytime you want a calmer, Tufte-meets-Apple workspace focused on reading drafts, chatting with your crew, and working in **`📥 My Desk`** — click **`✈ Flight Deck`** whenever you want full ATC telemetry back!

---

## Mission 9 · Run a Live Ambient Editorial Meeting (2 Min)

1. Open **`💬 Chat Room`** and select **`#ai-newsroom`**.
2. Click **`🧹 New Topic`** (e.g., `"Morning Pitch Session"`) — this drops a gold **`══ NEW TOPIC ══`** cutoff divider so the crew ignores stale yesterday threads!
3. Toggle **`🟢 Ambient: ON`** (click again for **`⏳ Auto-Delay-1m`**) and drop a real question in chat (e.g., *"Which robotics or local-AI angle should lead our next issue?"*).
   - Watch teammates respond sequentially — and notice the **Anti-Ping-Pong cap (`2` replies/agent)** plus the **3rd-Party Circle-Breaker** preventing runaway loops!
   - Hover over any agent's comment to try 1-click **`👍 Encourage`**, **`🌀 Elaborate`**, or **`📌 Pin as Rule`** — or hit the big red **`✋ Time Out!`** button anytime to take the floor immediately!
   - *(Remember: Chat Room is your Meeting Room; casual banter stays in SQLite and never pollutes production `.cart.npz` cartridges. Type **`/launch`** whenever you want Researcher to pull fresh RSS wire and publish!)*

---

## Mission 10 · `📋 Team Tasklists`, `🚨 Hold the Presses!`, & Live `429` Failover (3 Min)

1. **Try a Multi-Step Assignment Checklist:**
   - In the right-hand rail, click the **`📋 Tasklists`** tab.
   - Pick **`✈ AI Newsroom`** and paste:
     ```text
     @ai-researcher: Find 2 fresh local-AI or robotics stories with exact URLs
     [gate] @ai-analyst: Pick the sharpest angle and call out the main trade-off
     ```
   - Click **`+ Launch Tasklist`** — watch Step 1 launch automatically (`🎮 📋 Tasklist #1` badge on the bay card!) and Step 2 pause cleanly at **`🚦 Held at Gate`** until you click **`▸ Clear Gate`**!
2. **Fire `🚨 Hold the Presses!` (Preemptive Stash Stack):**
   - While a tasklist or team cycle is running, click **`🚨 HTP`** on the Team Deck and enter a breaking brief.
   - Watch Memport stash the interrupted work into the amber **`📥 Stashed Work`** banner, run the Priority-0 breaking mission immediately, and automatically pop the stashed tasklist back when HTP lands (or click **`🗑 Clear Stash`** if you no longer need it!).
3. **Watch Mid-Flight `429` Model Switching (Zero Lost Context!):**
   - Click **`☁ CF:`** in the top bar → click **`🧪 Test 429 Failover`** (turns amber `ARMED`).
   - Launch any bay assigned to a `cf/...` model (like `cloud-scout`)!
   - Watch its ticker & Flight Log hit the simulated HTTP `429`, pin the neuron gauge to `100%`, log **`⚡ Mid-flight failover → local Ollama (100% context preserved)`**, and finish the task seamlessly! Click **`↺ Reset Gauge`** inside `☁ CF:` afterward to reset the counter.

---

## Mission 11 · Editorial Desk, In-App / Notepad++ Editing, Spotlight Tour & Expandable Bay Pad (3 Min)

1. **Try the 10-Step Video-Game Spotlight Walkthrough (`🎓 Tour`):**
   - Click **`🎓 Tour`** in the top bar anytime to step through an interactive spotlight tour highlighting the Controller's Chair, Team Decks, `🎛 Bay Pad`, Chat Room, Tasklists, Editorial Desk, and Cartridge Inspector — complete with clickable live objectives!
2. **Move a Story Across Your Editorial Desk & Edit It Live:**
   - Open **`Drafts & Docs (Shared)`**, pick your latest `newsroom-post-*.md`, and move it across **`📥 Slush → ✏️ Editing → 👀 Reviewed → ✅ Final`** (marking `Final` or `Published` automatically copies a `secret_guard`-scrubbed `.md` + `.email.html` into `drafts/final/`!).
   - Click **`✏️ Edit Here`** to edit Markdown right inside Memport (toggle **`◫ Split Preview`** and press `Ctrl+S` to save!), **or** click **`↗ Open in Editor`** to choose **Notepad++**, **VS Code**, or your OS default app — when you save externally and switch back to Memport, the preview auto-reloads!
3. **Expand the `🎛 Flight Bay Pad`:**
   - Click **`🎛 Bay Pad`** in the top bar and **drag the bottom-right corner (`⤡`)** outward or inward — watch the grid smoothly expand from `3×3` up to `6×5` pulling in more agent tiles live, with size- & memory-matched animal portraits (`🐘` heavyweights, `🦊`/`🐙`/`🦉` midweights, `🐦` nimble scouts — auto-color-differentiated when multiples share a species!).
4. **Start Clean Tomorrow (`🌅 Fresh Day` & `📦 Clear Chat`):**
   - Before a new workday, click **`🌅 Fresh Day`** on a Team Deck to clear yesterday's stale cues and stashed tasks in one click, or click **`📦 Clear Chat`** inside `#channel` to non-destructively archive the transcript to `drafts/chat-archives/*.md` and start with a crisp empty room.

---

## Common Gotchas & 10-Second Fixes

| What Happened | 10-Second Fix |
|---|---|
| `Ollama HTTP 500: model requires more system memory` | Set `OLLAMA_MAX_LOADED_MODELS=1` + `OLLAMA_FLASH_ATTENTION=1` + `OLLAMA_KV_CACHE_TYPE=q8_0` and restart Ollama; or offload scouts/analysts to Cloudflare (`0 GB` local RAM!). |
| `Cart 'bay-...' not created yet on 8250` | Click the amber **`Create Missing Carts`** button in the Preflight banner at the top of the left sidebar (requires Membot `8250` running `--writable`). |
| `Team won't park in Team Hangar` | Check if the team shows a green `COMPLETED` halo + `🔒` lock pill — click **`✓ Ack & Release`** first (safety interlock prevents parking unreviewed or in-flight crews!). |
| `UI looks stale after pulling an update` | Hard-reload the browser (`Ctrl+Shift+R` / `Cmd+Shift+R`). |
| `Share a custom team with a friend` | Open **`🏠 Hangar & Teams → 🧩 Team Builder`** and click **`📋 Export JSON`** on any team to copy its complete Blueprint! |

---

*Want deeper reference docs? Head back to the [Memport Mini-Wiki Home](../README.md) or browse [05 · Blueprints, Hangars & Tools](05-blueprints-resources-and-tools.md) and [06 · Native MCP & Hybrid Fleet](06-mcp-api-and-hybrid-fleet.md).*

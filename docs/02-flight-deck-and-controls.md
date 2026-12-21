# 02 · Flight Deck, Desk View & Floating Palettes

*← [01 · Quickstart](01-quickstart.md) · [Wiki Home](../README.md) · Next: [03 · Teams, Autopilot & Safety →](03-teams-autopilot-and-safety.md)*

Memport gives you both **high-density Air Traffic Control telemetry** and a **calm studio view** over the exact same live engine.

---

## 1. The Three-Column Flight Deck

| Column | Purpose |
|---|---|
| **Left — Controller's Chair & Worker Flight Bays** | Top: Protected ATC Tower cartridges (`TOWER · GUARDED`). Below: Teams (`AI Newsroom`, etc.) and up to **10 active worker bays** on the tarmac. |
| **Center — Multi-Tab Workspace** | Switch smoothly between **Cart & Search** (with Why Notes), **💬 Chat Room**, **Hot Stack**, **Flight Log & Transcript**, and **Drafts & Docs (Shared)**. |
| **Right — ATC Radio & Job Board** | **Comms & Steering** (orders, team broadcasts, `[Encourage]`, `[Elaborate]`, cue status) and **Job Tickets** (open task board for autonomous `Auto-Claim` bays). |

---

## 2. Guarded Controller's Chair (`🏛 TOWER · GUARDED`)

High-value core cartridges (like your live conversation transcript `antigravity-control` and carryover memory `antigravity-agent`) live in the **Controller's Chair** zone above the worker bays:
- **Always inspectable & searchable** with one click.
- **Physically excluded** from worker `Auto-Claim` Job Tickets and Team relays.
- **Confirmation guard:** Sending a task to a Tower bay prompts *"Are you sure you want to send the Controller's Chair on this task instead of minding the store?"* so routine errands stay with your worker pilots.

---

## 3. Live Streaming Progress Bars & Fuel Caps

When a local Ollama pilot flies, Memport streams real token-by-token telemetry (NDJSON) into the **Bay Card**, **Chat Room typing bubble**, and **Floating Palette**:
1. **`⚡ Loading model & prefilling prompt…`** — animated cyan glide bar while weights load.
2. **`💭 Thinking · N tok · X.X tok/s · Xs`** — shimmering purple bar for reasoning models (`gemma4`, `qwen3`).
3. **`✍️ Writing · N/M tok (XX%) · X.X tok/s · Xs`** — real percentage progress bar against your **Fuel Cap** (`num_predict`), plus a live streaming text preview!

**Fuel Presets** (set per bay in its Floating Palette `❐`, or per order in Radio):
- **Brief (`640 tok`)** — quick triage, weather, short chat replies.
- **Standard (`1,536 tok`)** — research briefs, analysis memos, code reviews.
- **Feature (`3,072 tok`)** — long-form journalism, ADRs, detailed syntheses.
*(Timeouts scale automatically with Fuel, and if a flight hits an error, cues/tickets roll back to `open` with a 1-click **`↻ Retry Flight`** button.)*

---

## 4. Adobe-Style Floating Bay Palettes (`❐`) & Saved Layouts (`◫`)

Click **`❐`** on any Bay Card to detach it into a draggable, resizable **Floating Palette** (like Photoshop/InDesign panels):
- Switch **Model**, **Fuel Preset**, **`Auto-Claim Tickets`**, **`Hold at Gate`**, and individual **Tool Allowlist** checkboxes on the fly.
- View the bay's **Top-5 `🔥 HOT` Working-Memory Strip**, live streaming progress bar, latest thinking snippet, and last 5 flight-log entries.
- Type directly into the **Quick Steering box** (`Enter` to send) without leaving the palette.
- Click **`🏠 Park`** to store the pilot back in The Hangar (frees its tarmac slot while keeping its profile & Membot cart intact!).

**Saved Workspace Layouts (`◫ Layouts` in the top bar):**
- Arrange your Floating Palettes however you like and click **`◫ Layouts`** to save your layout in `localStorage`.
- Re-dock all palettes and click **`◫ Layouts`** later to restore the exact arrangement in one click!

---

## 5. `TERSE / VERBOSE` & Clickable Step Trails ("Footprints")

- Toggle **`Mode: TERSE / VERBOSE`** in the top bar to switch between clean 1-line tickers and expandable multi-step trails.
- Click **any bay's `▸ ticker` line** to open its chronological **Step Trail Modal** (`TAKEOFF → WEB_FETCH → PRIMARY_READ → EPISODIC_RECALL → MODEL_OUTPUT → MEMBOX_IMPRINT`).
- Click **`💾 Save Trail to Personal Cart`** inside the modal to imprint a successful workflow as a reusable `trace,playbook` passage in Membot!

---

## 6. `🖥 Desk View` vs. `✈ Flight Deck`

Want a calmer, distraction-free workspace (or a friendly screen for a non-technical guest)?
- Click **`🖥 Desk View`** in the top-left bar: hides the right-hand Radio rail, collapses resting bay cards to clean 2-line rows (revealing buttons smoothly on hover/selection), and gives **Chat Room** and **Drafts & Docs** ~75% of the viewport.
- Click **`✈ Flight Deck`** anytime to pop right back into full ATC telemetry.

---

*Next: [03 · Teams, Autopilot & Safety Controls →](03-teams-autopilot-and-safety.md)*

# Concept Cluster: Memport Front-End Design (`CC-memport-frontend-design`)

*Created: 2026-12-18 · Living Concept Cluster (CC) for semantic recall & cartridge search*  
*Topics: UI/UX architecture, Edward Tufte information density, Apple-style visual calm, progressive disclosure, Adobe floating palettes, agentic OS overlay design*

---

## CC-01 · Core Design Tension: "Fighter Jet Cockpit" vs. Calm Clarity
Proto-Memport v0.1–v0.5 proved the functional architecture (Air Traffic Control over persistent Membot cartridges), but like most engineering-first control rooms, its interface currently looks like an F-16 cockpit: dozens of bordered buttons, competing status pills, inputs, and telemetry fields visible at identical visual weight all at once.

**The design challenge:** Memport is genuinely information-rich — multiple autonomous pilots, live GPU/cloud routing, persistent cartridges, Hot Stacks, step trails, RSS wires, scoped resources, schedules, and chat rooms all matter. The goal is **NOT** to dumb Memport down into a toy single-prompt chat box, nor to bury the user in utilitarian developer chrome. The goal is to achieve **Apple-caliber calm and approachability** while preserving **Tufte-caliber analytical depth**.

---

## CC-02 · Why Tufte and Apple Actually Agree (Data-Ink vs. Chrome-Ink)
It feels like Edward Tufte's passion for high information density argues against Apple's minimalist restraint — until you separate **data-ink** from **chrome-ink**:
- **Chrome-ink (bad):** Boxed button borders, repetitive labels, heavy card outlines, 6+ competing neon colors, and idle controls that sit permanently on screen even when untouched. Both Tufte *and* Apple despise chrome-ink!
- **Data-ink (good):** Status signals, sparklines, compact timestamps, clean typographic hierarchy, live model/cost indicators, and real content previews.
- **Synthesis rule:** Strip 80% of visible boxes/borders/buttons at rest so the *actual information* (who is flying, what they found, where a decision is waiting) carries 100% of the visual contrast.

---

## CC-03 · Dual-Surface Architecture: "Desk View" vs. "Flight Deck"
Rather than forcing one compromised layout to serve both a first-time visitor and a power operator, render **two deliberate views over the exact same backend state** (1-click toggle or `⌘K` / `Ctrl+K`):
1. **Desk / Studio View (Friendly Default):**
   - Output and conversation front-and-center (Chat Room or Editorial Drafts taking ~70% of the viewport).
   - A slim, calm crew strip (avatar + name + 1 subtle status dot per pilot — zero bordered buttons at rest).
   - One unified command bar at the bottom (`Ask a pilot, broadcast to a team, or launch a brief...`).
   - Looks immediately welcoming to a friend, executive, or non-technical managing editor.
2. **Flight Deck View (Tufte Pro Mode):**
   - High-density small-multiples across bays, teams, schedules, and cartridges.
   - Inline Tufte sparklines (token velocity, latency trends, daily neuron burn, Hot Stack hit frequency).
   - Full Radio Bus, Job Tickets board, Scoped Resources inspector, and detachable Floating Palettes.

---

## CC-04 · Restrained Color Palette, Typography & Alert Semantics
Right now, `cyan`, `amber`, `green`, `purple`, `red`, and `blue` all appear simultaneously across healthy resting states, causing visual fatigue and masking real alerts.
- **Neutral architectural canvas:** Warm dark slate (or optional crisp Daylight Light Mode!) with subtle hairline dividers (`rgba(255,255,255,0.06)`) instead of heavy glowing boxes.
- **One primary accent color** for interactive focus and active flight motion.
- **Reserve semantic color strictly for real state changes:**
  - Quiet gray = idle / landed / healthy (no bright green badges shouting "everything is normal!").
  - Soft pulsing accent = actively flying / thinking.
  - Warm amber = waiting on human attention (queued cue, Hold at Gate, budget threshold).
  - Crimson = genuine error requiring intervention.
- **Typography carries hierarchy:** Generous line-height for readable drafts/chat; crisp tabular monospace strictly for IDs, timestamps, token counts, and costs.

---

## CC-05 · Progressive Disclosure for Bay Cards, Crew & The Hangar
Every worker bay has rich metadata (model, aircraft class, fuel preset, tool allowlist, auto-claim, Hold-at-Gate, cart pattern count, run duration, ticker, thought preview, recent logs) — none of which all need to appear simultaneously in the left rail.
- **Resting state (2 lines max):** Pilot name + tiny status dot + subtle 1-line live ticker/role.
- **Hover / Selected state:** Reveal 2–3 primary actions (`Take Off`, `Inspect`, `Detach ❐`) smoothly without shifting layout.
- **Deep configuration:** Lives cleanly inside the **Floating Palette (`❐`)** or right-hand Inspector drawer (model selector, fuel preset, tool allowlist checkboxes, `Hold at Gate`, `Auto-Claim`, `Park in Hangar`).
- **The Hangar separation:** Keep the active tarmac clean (only the pilots currently needed for today's work), while unlimited specialist aircraft wait calmly in The Hangar until loaded.

---

## CC-06 · Adobe-Style Floating Palettes & Saved Workspace Layouts
Power users managing multiple autonomous crews benefit from spatial memory — knowing *where* a pilot or monitor lives on screen (like Photoshop / InDesign / Logic Pro palettes).
- Detachable floating bay palettes should evolve into clean, frosted-glass (`backdrop-filter: blur`) inspector panels featuring:
  - Live streaming thinking/output tokens.
  - Compact Top-5 Hot Stack strip.
  - Fuel/latency micro-gauge and mini steering input (`Encourage` / `Elaborate` / custom note).
- **Saved Workspace Layouts:** Let users save & switch named layouts (e.g., *"Morning Editorial"*, *"Deep Coding Review"*, *"Multi-Team Monitor"*) stored locally so arranging palettes is a one-time investment.

---

## CC-07 · Designing Trust: The Guarded Controller's Chair (ATC Tower)
High-value core memory cartridges (`antigravity-control`, `antigravity-agent`) and frontier supervising LLMs must *look and feel* architecturally distinct from disposable worker bays:
- Elevated placement ("Tower" vs. "Tarmac") with subtle prestige styling (soft halo, restrained gold/violet hairline) rather than noisy warning tape.
- Physically excluded from worker automation (`Auto-Claim`, Team relays) by default.
- Gentle, respectful confirmation guard (*"Are you sure you want to send the Controller's Chair on this task instead of minding the store?"*) — protective without feeling patronizing or locked-down.

---

## CC-08 · Visualizing Persistent Memory Without Clutter (Hot Stack, Footprints & Why Notes)
Memory is Memport's superpower — the UI should make *continuity* tangible and intuitive, not look like a raw SQL dump:
- **Hot Stack ("Working Memory"):** Render as a compact horizontal pill strip or Tufte heat-bar of the Top-5 active concepts/passages — click any item to peek at the exact passage and its **Why Note** (`reasoning`).
- **Footprints ("Step Trails"):** Keep the bay ticker concise (`TERSE` default), and let clicking the ticker expand a crisp vertical timeline of footprints (tool fetches → cart reads → model run → imprint) with 1-click **`Save Trail as Playbook`**.
- **Attribution & Epistemic Provenance:** Always attach lightweight `agent_id` + model + Why Note metadata on hover/expand so humans and Frontier Finishers immediately trust *why* a memory exists.

---

## CC-09 · Conversational Steering & Managing Editor Flow
Managing autonomous teams feels most natural when it mirrors a real newsroom or studio, not a batch job queue:
- **Discord-style Team Chat Room** as the natural social hub where humans, multiple local/cloud pilots, and the Controller's Chair converse in shared context (with clickable Markdown links, live typing indicators, and inline `Wrap Up` floor control).
- **Managing Editor Interjections:** Clicking a yellow peer handoff cue lets the human steer *how* the handoff executes (*"Great idea — add 2 sentences at the end, don't rewrite the piece!"*) without killing the running workflow.
- **Non-interrupting notes:** Queue supplemental orders behind an `IN_FLIGHT` pilot cleanly so the user never has to wait for a flight to finish just to leave feedback.

---

## CC-10 · Onboarding Without Overwhelm (Self-Demoing App)
Even an Apple-clean interface needs gentle orientation when introducing new mental models (Cartridges, Teams, Hold-at-Gate, Hot Stacks):
- **Game-style Interactive Preflight Walkthrough** on first launch that walks the user through a live demo using the app itself (skippable anytime, re-launchable from `? Help`).
- **Plain-English hover tooltips** on every non-obvious control — zero unexplained acronyms or internal jargon.
- **Searchable Flight Manual (`? Help`)** that answers questions in 2 seconds without leaving the app.

---

## CC-11 · Open Design Questions & Future Visual Explorations
- **Daylight / Editorial Light Theme:** Would a crisp paper-white / warm-alabaster light mode make Editorial Drafts, Newsroom reading, and business demos feel dramatically less "cyberpunk terminal"?
- **Unified Command Palette (`⌘K` / `Ctrl+K`):** Could a single Raycast/Linear-style command bar replace half the top-bar buttons (`Hangar`, `Resources`, `Schedules`, `Feeds`, `Switch View`, `Launch Team`)?
- **Visual Team Pipeline Graph:** Instead of text arrows (`ai-researcher → ai-analyst → ai-journalist`), render a calm horizontal node strip where an animated light pulse glides from node to node during `AUTO` relays (and pauses visually at a glowing amber gate icon when `Hold at Gate` is armed).
- **Ambient Motion Discipline:** Keep idle state 100% still; use motion strictly to communicate live inference, relay handoffs, or newly landed drafts.

---

## CC-12 · The 3-Layer Progressive Disclosure Pyramid & Modular Templates *(Added Dec 23, 2026)*
As Memport grows richer (Team Hangars, 8 Safety-First Blueprints, Cloudflare Hybrid Auto-Dispatch, Ambient Room Listener, My Desk Pop-Up DMs, Flux/Nano Banana Art, Sealed Carts, Native MCP), a consumer-friendly front end cannot show every switch on day one. Follow the **GarageBand → Logic Pro / Raycast** progressive-disclosure pyramid — **one core engine, three user-selected lenses**:

1. **Layer 1 · Studio / Consumer Surface (Default `🖥 Desk View`):**
   - Pick a modular Mission Template (*Newsroom*, *Personal Assistant*, *Office Desk*, *Research Seminar*), converse in **Chat / My Desk**, read **Drafts & Deliverables**, and press **Go / Pause**.
   - Zero bay slot math, zero neuron gauges, zero raw tool allowlists, zero ATC telemetry exposed until the user opts in.
2. **Layer 2 · Modular Switches (Grow Detail On Demand):**
   - Templates ship modularly so users flip capability switches as they get comfortable: *Team Hangars*, *Cloudflare Parallel Fleet*, *Ambient Room + Speaking Chips*, *Flight Schedules*, *Image Gen (Flux / Nano Banana)*, *Shared Team Blackboards*.
   - Each switch unlocks only its own clean controls without cluttering the base desk.
3. **Layer 3 · Full Pro / Commercial ATC Tower (`✈ Flight Deck`):**
   - Full mission control: Adobe-style Floating Bay Palettes, Saved Workspace Layouts, Cue Interjections, Step Trails, Per-Bay Tool Allowlists, 6-Signal Auto-Dispatch, Native MCP Server (`POST /mcp`).
   - Natural commercial / small-office tier boundary: **MIT Open-Source Core** (local-first Desk + Flight Deck) vs. **Commercial / Local-First Office Pro** (Vector+ Studio security clearances, tamper-evident Sealed Cart compliance logs for vets/dentists/solo CPAs/gov contractors, multi-user seats, managed MCP connectors, and local voice mode).
   - *Key insight:* Building the full ATC engine first is the right order — hiding complexity cleanly on top of a rock-solid memory & safety-gate engine is 10× easier than bolting real orchestration onto a simplified toy UI later.

---

## CC-13 · Competitive UI Study ("Agent Studio") & Memport's Signature Identity *(Added Dec 24, 2026)*
From reviewing live mobile keyframes of an emerging multi-agent chat UI (`AGENT STUDIO · REVIEW` — running cross-harness `Hermes-WindowsPC` and `OpenClaw` agents in a shared group chat):

### 4 High-Craft Patterns Worth Adopting into Memport's Chat Room & Desk View
1. **Collapsed 1-Line Inline Tool & Thinking Pills:** Render every tool call and reasoning trace as a quiet, single-line expandable pill directly above the agent's message (e.g., `🔍 Search files ✓ 1.1 s ▸`, `>_ Terminal ✓ exit 0 · 0.7 s ▸`, `🌐 Browser exec ✓ exit 0 · 12 s ▸`, `▸ Thought for 8.7 s`). Keeps Layer-1 chat as readable as Slack while preserving 1-click Layer-2/3 provenance for `weather`, `repo_scan`, `rss_wire`, `membox_search`, `cf_image_gen`, and Ollama thinking traces.
2. **Cross-Harness Runtime Badges:** Display a compact runtime/provider badge + host/model tag next to each speaker's name (e.g., local Ollama vs. Cloudflare vs. Gemini BYOA vs. external MCP agent) so multi-model, multi-machine collaboration is instantly legible at a glance.
3. **Voice & Stop Controls Native in the Composer:** Place **`🎙 Mic`**, **`🎧 Live Voice`**, and an unmistakable **`■ Stop`** button directly inside the chat input bar, paired with subtle **Copy** + **`🔊` Read-Aloud (TTS)** icons on every message (directly supporting Memport's local-first Whisper/Kokoro voice mode and phone-in status checks).
4. **Ad-Hoc Group Chats + Right-Edge Timeline Minimap:** Offer lightweight **`+ Create Group Chat` ("Put any agents together")** alongside structured Team channels, a slim right-edge scroll tick minimap for long threads, and a calm 5-item mobile bottom nav (`Desk / Agents / Chat / Hangar / More`) for pocket check-ins.

### Standing Out in a Crowded Wave: Memport's Visual Moat
- **Don't out-cute the pixel-office Slack clones:** Dozens of retro-avatar virtual-office chat wrappers are launching every week — copying that aesthetic blends into the crowd.
- **Own "Tactile Mission Control" (`Linear × Teenage Engineering × ATC`):** Crisp, restrained, high-craft instrumentation that feels calm at rest and unmistakably serious for real work.
- **Make Persistent Memory & Safety *Physically Visible*:** Almost every rival UI is just chat bubbles + hidden shell execution with zero guardrails. Memport's unforgettable signature is letting users *see* portable **Membot Cartridges** snap into bays, watch tamper-evident **`🔒 SEALED`** locks engage, roll teams out of the **Hangar** onto the **Tarmac**, and see **`🚦 Hold at Gate`** safety interlocks pause an agent until the human clears it for takeoff.
- **Two-part rule:** *Visual calm & craft* makes people stop scrolling; *visible memory + visible human authority* makes them remember which tool Memport is.

---

## CC-14 · Tactile Bay Pad & Physical Hardware Deck Bridge (`MX Console / Stream Deck`) *(Added Dec 25, 2026)*
Inspired by a custom **Logitech MX Creative Keypad** (`3×3` LCD key grid + `<` / `>` paging buttons) wired as a physical Agent Command Deck:

### 1. On-Screen `🎛 Tactile Bay Pad` (Layer-1 Desk View / Pocket Remote)
A compact, ultra-calm `3×3` or `4×3` hardware-inspired tile surface (usable as a Desk View toggle, floating mini-deck, or mobile pocket remote):
- **Peripheral-Vision Clarity at Rest:** Every bay is one tactile LCD-style tile: distinct geometric pilot glyph + short name + quiet recency pill (`2m`, `11h`, `2d`) — zero borders or button clutter when idle.
- **Strict State-Only Color Discipline:**
  - Quiet slate + recency = `READY / LANDED`
  - Glowing electric blue bar with animated `• • •` = `IN_FLIGHT`
  - Pulsing amber bar = **`🚦 HOLD AT GATE`** (awaiting human clearance)
  - Crimson bar = **`🚑 MAYDAY / ERROR`**
- **Bottom-Row Telemetry & Emergency Tiles:** Compact live quota/fuel tiles mirroring real cockpit gauges: **`☁ CF Neurons %` + `reset 00:00 UTC`**, **`GPU Status`**, **`🚨 HOLD THE PRESSES`**, and **`⏸ HOLD ALL`** (with `<` / `>` paging across Teams & Team Hangar!).

### 2. Optional Physical Hardware Bridge (Elgato Stream Deck / Logitech MX Creative Console)
Because Memport already exposes a clean local REST API (`GET /api/state`, `POST /api/bay/<id>/takeoff`, `POST /api/team/<id>/hold-the-presses`, `POST /api/hold-all`), a lightweight companion plugin can mirror every Bay Tile & Telemetry Gauge onto real physical LCD buttons on the operator's desk:
- Press a real physical glowing red key for **`🚨 Hold the Presses!`** or **`⏸ HOLD ALL`**!
- Watch `AI Newsroom` or `Polymath Colloquium` bays pulse blue on physical keys while you work in another window, and glance at live Cloudflare neuron / Claude / Gemini quotas without switching tabs.
- Unmistakable visual signature for demos and power-user ergonomics — true **Tactile Mission Control** in both software and hardware.

---

## CC-15 · ATC Approach Radar, Two-Tier Surface Architecture & Voice Callsigns *(Added Dec 27, 2026 — Concept / Future Design)*
An original visual instrument born directly from Memport's Air Traffic Control metaphor — designed to sit alongside the Expandable Bay Pad inside the **calm, Apple-like visual studio surface**, never cluttering or replacing the deep control panel:

### 1. Two-Tier Front-End Surface Model ("Calm Visual Studio" ↔ "Deep Control Panel")
- **Surface 1 · Visual Studio (Default Calm / Consumer-Friendly Screen):** Clean, high-glanceability instruments — the **ATC Approach Radar**, the **Expandable Flight Bay Pad** (with toggleable **Menagerie vs. Clean ATC Callsign** badges for creator vs. enterprise skins), **Drafts / Editorial Desk**, and **Chat Room**. Keeps everyday monitoring effortless and approachable.
- **Surface 2 · Deep Control Panel (Full Flight Deck Tab):** One click away whenever the operator wants hands-on, nitty-gritty engineering control (Floating Palettes, per-bay tool allowlists, Memory Aperture, Fuel presets, Cloudflare 6-Signal Dispatch, Tasklists, Raw Cart Search, and Step Trails).

### 2. The ATC Approach Radar Instrument (Semantic Distance-to-Landing)
An interactive, glanceable circular radar scope (companion to the Bay Pad & future Hot Stack radar view):
- **Radius = Remaining Workload:** The more tasks or pipeline steps an agent still has queued, the farther out its blip sits on the outer range rings. As it completes steps, its blip glides inward toward the center tarmac until it finishes and **lands**!
- **Orbiting Holding Pattern:** Bays paused at **`🚦 Hold at Gate`** or waiting on the GPU queue (`HOLDING_GPU`) gently orbit their ring in amber until cleared — instantly distinguishable from airborne progress.
- **Alert & Team Geometry:** Team bays cluster cleanly by compass quadrant (`AI Newsroom`, `Polymath`, `Solo`), labeled with crisp aerospace callsigns (`B01 BAY`, `B02 AXT`, `B03 JRN`), with crimson `MAYDAY` blips on `ERROR`.
- **Calm, Interactive Pacing:** Slow, restrained phosphor sweep (**~6–10 seconds per full rotation**, resting completely still when all bays are `IDLE` and honoring `prefers-reduced-motion`) so operators can calmly read and **click blips directly** to inspect status, steer, or clear gates — zero distracting arcade strobe.

### 3. Long-Term Delight: Local Voice ATC Callsigns (Pairs with Local Whisper / Kokoro TTS)
Once Memport's 100% local push-to-talk Whisper + Kokoro TTS voice layer lands, operators can literally address agents on the Approach Radar by callsign — *"Tower to Bay, clear gate and climb to Feature 3K — over!"* — turning the ATC metaphor into a genuinely joyful, hands-free workflow (and an unforgettable live product demo).

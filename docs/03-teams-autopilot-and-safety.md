# 03 · Teams, Autopilot & Safety Controls

*← [02 · Flight Deck & Controls](02-flight-deck-and-controls.md) · [Wiki Home](../README.md) · Next: [04 · Memory & Concept Clusters →](04-memory-and-concept-clusters.md)*

Memport treats autonomy as a **graduated dial**, never an all-or-nothing cliff — always erring toward human control and safety.

---

## 1. Three Team Flight Modes

Every Team card (e.g., `✈ AI Newsroom`) has a 3-way flight mode switch:

| Mode | Behavior | Best For |
|---|---|---|
| **`MANUAL`** | Step-by-step ATC. Each pilot lands and waits for your explicit `▸ Take Off` click before the next stage launches. | Debugging prompts, learning the pipeline, high-stakes reviews |
| **`AUTO`** | Runs **one complete pass** (`Stage 1 → Stage 2 → Stage 3`) with bounded peer follow-up hops (`hops 0/2`), then parks safely at **`COMPLETED`**. | Everyday editorial cycles, single reports, code reviews |
| **`AUTOPILOT`** | Runs a **bounded multi-pass batch** (default **`Pass 0/3 → 3/3`** — e.g., 3 distinct articles back-to-back!), posting dotted pass dividers into `#channel`, then **automatically disengages back to `AUTO`** and parks at **`COMPLETED`**! | Batch content creation, overnight/errands research sweeps |

---

## 2. Four Built-In Safety Brakes

1. **`🚦 Hold at Gate` (Per-Bay Pre-Flight Checkpoint):**
   - Arm `🚦 Gate` on any bay (or let a safety-first Blueprint pre-arm it on outbound/write stages like `Reply Drafter` or `Status Reporter`).
   - When an `AUTO` or `AUTOPILOT` relay reaches that bay, the team pauses cleanly at **`HOLDING`** and notifies you. Inspect upstream output, add any Managing Editor notes, and click **`▸ Clear Gate`** when ready.
2. **TV-Producer `🌀 Wrap Up`:**
   - Agents getting chatty or debating tangents? Click **`🌀 Wrap Up`** on the Team card (or inside `#channel`). It immediately caps remaining follow-up hops and queues a producer signal telling downstream stages to synthesize and close cleanly into their final deliverable.
3. **Master `⏸ HOLD ALL` (Top-Bar Emergency Brake):**
   - Halts all queued team relays, scheduled sweeps, and `Auto-Claim` ticket takeoffs globally until you click **`⛔ HOLDING ALL (RESUME)`**.
4. **Principal Task-Lock (`🔒`) & `✓ Ack & Release`:**
   - Launching a Team stamps **`🔒 <Principal>`** (from your display handle) on the Team.
   - While `RUNNING`, `HOLDING`, or awaiting sign-off at **`COMPLETED`**, other operators cannot hijack the team and background Job Tickets will not poach its pilots.
   - When finished, the Team card lights up with a **glowing emerald `COMPLETED` halo**. Once you've reviewed its drafts, click **`✓ Ack & Release`** to unlock the crew back to `IDLE`.

---

## 3. Steering, Managing Editor Interjections & `Ack` vs. `Resolve`

- **Clickable Yellow Cue Badge (`1 cue`):** Click the yellow cue pill on any bay card to open the **Cue Inspector Modal**. Read the exact peer handoff, **`Ack`** it (received/working), **`Resolve`** it (done), or type a **Managing Editor Interjection** (e.g., *"Great angle — add 2 sentences at the end, don't rewrite the whole piece!"*) to steer how the bay handles that handoff!
- **`[Enc]` (Encourage) & `[Elab]` (Elaborate):**
  - **Encourage** pushes a pilot deeper along its current trajectory.
  - **Elaborate** broadens sideways into adjacent comparisons or angles.
- **Non-Interrupting Supplemental Notes:** Uncheck `Auto-launch` in the Radio composer to queue an editorial note safely behind an `IN_FLIGHT` pilot (shows as a cyan `N queued` badge).
- **Team Radio Broadcasts:** Pick **`To: ✈ Team: AI Newsroom`** in the Radio composer to send one order visible to every member of that team.

---

## 4. Per-Story Clean-Canvas Draft Buffers, Same-Topic Dedup & Editorial Desk

To prevent yesterday's finished article from bleeding into today's new blog post (or 3 different outlets covering the same headline from spawning duplicate pieces):
- **Fresh Team Pass → Clean Canvas + 48h Same-Topic Dedup:** `ai-journalist` automatically starts with an empty draft buffer, while `ai-researcher` deduplicates **both** exact seen URLs (`seen_urls`) **and** different outlets covering the same story/entities published in the last 48 hours (`48H RECENTLY COVERED TOPICS` blocklist + Jaccard/entity overlap filter).
- **Targeted Revision → Pulls *That* Exact Story:** Open any past draft in **Drafts & Docs (Shared)** and click **`📝 Revise`** (or name its `.md` file in a cue/chat message). Memport loads **only that specific draft** into `ai-journalist`'s buffer so it can bounce cleanly between revisions and brand-new stories!
- **Editorial Desk & Live Editing (`v0.9.6–v0.9.8`):** Move drafts across **`📥 Slush → ✏️ Editing → 👀 Reviewed → ✅ Final → 📰 Published → 📦 Archive`** (promoting to `Final` or `Published` auto-copies scrubbed `.md` + `.email.html` into `drafts/final/`). Edit directly inside Memport via **`✏️ Edit Here`** (with Split Preview + `Ctrl+S` + `secret_guard`) or launch your preferred desktop app via **`↗ Open in Editor`** (auto-detects Notepad++, VS Code, or System Default, and auto-reloads on window focus!).
- **`🌅 Fresh Day` Reset & Chat Archiving:** Click **`🌅 Fresh Day`** on any Team Deck to clear stale open cues, discard paused/stashed tasks, release lingering `COMPLETED` locks, and drop a morning divider — without ever touching your `.cart.npz` cartridges or drafts. Use **`💾 Export`** and **`📦 Clear Chat`** inside `#channel` to archive transcripts cleanly to `drafts/chat-archives/*.md`.
- **`⛽ Fuel Check Before Takeoff` & `⛽ Refuel & Retry`:** When a brief requests long-form output (`1,200+ words`, `feature`, `working paper`) while a writer bay is still on `Brief` (`640`) or `Standard` (`1.5k`), Memport offers a 1-click fuel bump to `Feature` (`3k`) before launch; if any flight ever hits `FUEL_CAP`, the bay card displays a 1-click **`⛽ Refuel & Retry`** button (`Brief → Standard → Feature → Deep 4k`)!

---

## 5. Structured `📋 Team Tasklists` & `🚨 Hold the Presses!` (Preemptive Stash Stack)

For multi-step assignments beyond a single brief — or urgent breaking-news pivots:

- **`📋 Tasklists` Tab (Right Rail):** Paste a multi-line checklist (`one step per line`) and let the gentle 4s SQLite background runner (`0` GPU when idle) walk your team down the list automatically:
  ```text
  @ai-researcher: Pull 3 breaking robotics stories
  [parallel] @ai-analyst: Map key hardware trade-offs
  [gate] @ai-journalist: Draft crisp 500-word brief
  ```
  - Steps run sequentially by default (`[parallel]` runs concurrently; `[after #N]` sets an explicit dependency; `[gate]` pauses at **`🚦 Hold at Gate`** until you click **`▸ Clear Gate`**!).
- **`🚨 Hold the Presses!` (`🚨 HTP` on every Team Deck):**
  1. Click **`🚨 HTP`** and enter the urgent brief (or launch from `📋 Tasklists`).
  2. Memport **stashes** any active tasklist or running cycle into that team's **`📥 Stashed Work`** folder and halts ambient chatter.
  3. The crew pivots immediately onto the **Priority-0** breaking tasklist.
  4. When HTP completes, stashed work automatically pops back onto the active runway — or use the inline **`▶ Resume Stash`** / **`🗑 Clear Stash`** buttons on the Team Deck anytime!

---

## 6. Ambient Meeting Room, Anti-Ping-Pong & 3rd-Party Circle-Breaker

Inside **`💬 Chat Room`**:
- **Meeting Room Mode vs. Production Wire:** Chatting in `#team` stays clean and conversational (casual banter stays in SQLite and never pollutes your production `.cart.npz` cartridges). Type **`/launch`** or click **`▶ Launch Team`** whenever you want to pull fresh RSS wire and publish drafts — a quiet blue strip shows the team's last pipeline run timestamp!
- **3-State Ambient Listener (`⚪ OFF → 🟢 ON → ⏳ Auto-Delay-1m`):** Crew members take sequential turns listening for new teammate messages and can respectfully stay silent with **`[PASS]`** (zero chat clutter). Includes the big red **`✋ Time Out!`** hard-stop button and optional **`🎟 Speaking Chips`** (`3/15m`).
- **Hard Anti-Ping-Pong Fuse + 3rd-Party Circle-Breaker:** Each agent is hard-capped at **`2` replies since the last human message** (`0` tokens/neurons once capped). When 2 teammates both hit their cap, a **3rd colleague** gets one single **Circle-Breaker Moderator** turn to call out circling or propose a concrete ruling before the floor settles quietly (`🛑 Anti-Ping-Pong Settled`).
- **`🧹 New Topic` Clean-Slate Divider & Inline Hover Steering:** Click **`🧹 New Topic`** to insert a gold `══ NEW TOPIC ══` cutoff divider (agents only read messages *after* that line — zero stale-thread gravity!). Hover any agent message for 1-click **`👍 Encourage`**, **`🌀 Elaborate`**, and **`📌 Pin as Rule`**.

---

## 7. `🎮 Live Controller Attribution`, Collision Guard & `🚑 Mayday Recovery Tickets`

- **`🎮 Controller` Badges:** Every flying bay card, Floating Palette, and `TAKEOFF` log shows who has the stick (`🎮 👤 Managing Editor`, `🎮 📋 Tasklist #1`, `🎮 🚨 Hold the Presses`, `🎮 🤖 Ambient Room`, `🎮 ⚙ Auto-Claim`, `🎮 🛰 Tower / MCP`).
- **Collision Guard:** If a second operator or automation tries to launch a bay already `IN_FLIGHT` under a different controller, Memport refuses the conflicting launch cleanly (`HTTP 409`) instead of clobbering the active flight.
- **`🚑 Mayday Auto-Recovery Job Tickets`:** If a production flight still hits hard `ERROR` after exhausting its 3-step Fallback Cascade, Memport posts a `🚑 [MAYDAY]` alert in chat and automatically spawns a scoped **`RED` Recovery Job Ticket** (tagged `[EXCLUDE_BAY:<crashed>]` so a healthy teammate picks up the baton instead of the crashed bay looping on itself!).

---

*Next: [04 · Persistent Memory, Why Notes & Concept Clusters →](04-memory-and-concept-clusters.md)*

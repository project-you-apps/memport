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

## 4. Per-Story Clean-Canvas Draft Buffers & `📝 Revise`

To prevent yesterday's finished article from bleeding into today's new blog post:
- **Fresh Team Pass → Clean Canvas:** `ai-journalist` automatically starts with an empty draft buffer plus a compact `ALREADY PUBLISHED ARTICLES` dedup list (shared with Researcher & Analyst too!) so every new pass writes a brand-new topic.
- **Targeted Revision → Pulls *That* Exact Story:** Open any past draft in **Drafts & Docs (Shared)** and click **`📝 Revise`** (or name its `.md` file in a cue/chat message). Memport loads **only that specific draft** into `ai-journalist`'s buffer so it can bounce cleanly between revisions and brand-new stories!

---

*Next: [04 · Persistent Memory, Why Notes & Concept Clusters →](04-memory-and-concept-clusters.md)*

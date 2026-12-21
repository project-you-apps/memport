# 04 · Persistent Memory, Why Notes & Concept Clusters

*← [03 · Teams, Autopilot & Safety](03-teams-autopilot-and-safety.md) · [Wiki Home](../README.md) · Next: [05 · Blueprints, Hangar & Resources →](05-blueprints-resources-and-tools.md)*

Persistent memory via **Membot** is what separates Memport from stateless agent runners: **agents leave durable, searchable footprints behind them** that survive closed tabs, overnight restarts, and even model swaps.

---

## 1. Per-Bay Cartridges & Optional Shared Team Blackboards

Every worker bay mounts a dedicated **Membot `.cart.npz` cartridge** (e.g., `newsroom-research`, `newsroom-analysis`, `newsroom-drafts`):
- **Attribution built-in:** Every imprint records `agent_id` (e.g., `gemma4-latest/ai-journalist`), `written_at`, `origin`, `tags`, and a **`reasoning` ("Why Note")**.
- **Preflight Hangar Check:** If a bay's cartridge doesn't exist yet on Membot `8250`, Memport displays a top banner with a 1-click **`+ Create Carts`** button (and falls back cleanly to SQLite `deliverables` if `8250` is offline).
- **Optional Shared Team Blackboard Cart (`+ Shared Cart`):** Click **`+ Shared Cart`** on any Team card to create & mount a shared `team-<team_id>.cart.npz` alongside private per-role carts. All stages read from it at preflight and mirror concise summaries to it on landing — click the purple `📋 team-...` pill anytime to inspect it (Shift-click to unlink).

---

## 2. Membot "Why Notes" (`reasoning`) Everywhere

Facts without rationale decay quickly. Memport surfaces every passage's **Why Note (`reasoning`)**:
- **Cartridge Inspector (`Cart & Search`):** Every passage card shows `agent_id`, timestamp, tags, and its highlighted **`💡 Why Note:`**.
- **Semantic Search Cards:** Typing a query into `Cart & Search` runs `membox_search` (powered by local `sentence-transformers` — zero LLM tokens spent!) and hydrates every ranked match with its **similarity score, full text, tags, and `💡 Why Note:`**.
- **Upstream Agent Context:** Downstream stages and Frontier Finishers inherit both the facts *and* the epistemic rationale explaining why a prior agent wrote them.

---

## 3. Targeted `membox_search` Episodic Recall & Hot Stack

To prevent **prompt bloat** as cartridges grow to hundreds or thousands of passages:
- **Targeted Episodic Recall at Preflight:** Whenever a bay launches with a cue or mission, Memport automatically runs a fast semantic `membox_search(cart_id, query, top_k=3)` matched to the incoming order (keeping hits `>= 0.42`) alongside only the latest 1–2 recent passages — logging `EPISODIC_RECALL` in the bay's Step Trail.
- **Hot Stack ("Working Memory"):** Tracks the most active concepts and recently touched `cart#idx` passage pointers (`Hot Stack` tab + compact **`🔥 HOT`** strip inside Floating Palettes `❐`).

---

## 4. Concept Clusters (`CC`)

A **Concept Cluster (CC)** is a focused, atomic notes document paired with a dedicated searchable Membot cartridge (`role=concept_cluster`) on a specific topic — for example, [CC-memport-frontend-design.md](../concept-clusters/CC-memport-frontend-design.md) mounted as `cc-memport-frontend-design`.

**Why developers love CCs:**
- Each section (`CC-01`, `CC-02`, …) is ~100–200 words — ideal embedding granularity for `sentence-transformers` semantic search (`score > 0.80` in ~40ms!).
- You can edit the human-readable Markdown file anytime *and* semantically query the live cartridge from **Memport**, **Antigravity**, **Claude Code**, or **Cursor** weeks later.
- Use the built-in **`🧠 Tech Radar → Concept Cluster Builder`** Blueprint (`🏠 Hangar & Teams → 📋 Blueprints`) to turn live ArXiv/HN/web research into reusable CCs automatically!

---

## 5. Local Scouts → Frontier Finisher Economics

Because Membot cartridges are plain, portable, model-agnostic `.cart.npz` files:
1. **Free local models** (`qwen2.5:14b`, `gemma4:latest`, `qwen2.5:7b`) + **free Cloudflare Workers AI** scouts do 90% of the daily gathering, deduplication, and synthesis at **$0 API cost**.
2. **A single Frontier LLM** (`Claude Sonnet`, `Gemini`, etc.) mounts those distilled cartridges (complete with verified URLs and **Why Notes**) to turn a 500-word local draft into a 1,250-word flagship feature or architecture spec in **one surgical API call for pennies**!

---

*Next: [05 · Blueprints, Hangar, Resources & Tools →](05-blueprints-resources-and-tools.md)*

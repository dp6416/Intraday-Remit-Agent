# Decisions

One row, one decision: what was chosen, what else was considered, why, and when to revisit it. Newest decisions at the bottom of each table.

## Corpus: what gets indexed

Page numbers are **printed** page numbers (what a reader sees), not PDF page numbers. The offset is PDF page minus printed page; `corpus.py` uses it to convert.

| doc_source | File | Pages indexed (printed) | Offset | Why |
|---|---|---|---|---|
| `alpiq_ar_2025` | `Alpiq_Annual_Report_2025.pdf` | 5–17 (Key Moments, About us); page 18 comes from the curated file below | +1 (cover is PDF page 1) | Holds the portfolio, the Gösgen outage and the BESS projects. The installed-capacity table is on printed page 18 (pages 15–17 are graphics), and the curated copy replaces the scrambled PDF text of that page. The rest of the report is governance, financial statements and sustainability reporting, which the user doesn't ask about. |
| `alpiq_ar_2025` (curated) | `data/curated/alpiq_capacity_table_2025.txt` | 18 | n/a | Hand-checked copy of the capacity table, because PDF extraction scrambles tables. Answers seed row 1. |
| `alpiq_interim_2026` | `alpiq_interim_report_2026_en.pdf` | 1–8 (key figures, financial review, outlook, value-chain review) | +1 | The narrative pages hold the 2026 updates (Gösgen restart, BESS portfolio). Pages 9–18 are financial statements and publishing details. |
| `swissgrid_bg_v3_11` | `Swissgrid Technical BG Regulations V3.11 (EN).pdf` | all (1–60) | 0 | Every section can answer a nomination or schedule question; the intraday deadlines are on pp. 28–31. |
| `remit_reg_consolidated_2024` | `REMIT_Regulation_consolidated_2024-11-08.pdf` | all (1–44) | 0 | The binding legal text; short. Article 2 starts p. 3, Article 3 p. 9, Article 4 p. 11. Cite by article. |
| `acer_remit_guidance_6_1` | `ACER_REMIT_Guidance_6.1_2024.pdf` | 12–137 (whole body, from the Introduction) | 0 | See the 2026-12-20 decision below: coverage first, then measure precision. Pages 1–11 are the cover, contents and preface. |

## Design decisions

| Date | Decision | Options considered | Why | Revisit when |
|---|---|---|---|---|
| 2026-12-18 | Lean scope: one RAG corpus, Tavily plus ENTSO-E for live data | Broader corpus, more tools | About four working days; evals and deployment matter more than breadth | After Task 5 |
| 2026-12-19 | No pause-approve-resume human-in-the-loop flow; advisory banner and escalation route instead | LangGraph `interrupt()` approval flow | Intraday decisions are time-critical; the agent has no tool that can act; an approval flow adds state and test risk | If execution tools are ever added |
| 2026-12-19 | Keep the ENTSO-E tool despite 4–16 s calls; warn the user, cache results, report P95 separately | Tavily only; drop live data | Tavily can't return exact prices or flows; ENTSO-E is the authoritative source | If cache hit rates are low in Task 5 |
| 2026-12-20 | REMIT sources: consolidated Regulation (2024) plus ACER Guidance 6.1; dropped the 2011 original | 2011 Regulation only; Guidance only | The 2011 text lacks the 2024 amendments; the Guidance is non-binding, so the Regulation is cited for obligations and the Guidance for interpretation | When ACER publishes a new edition |
| 2026-12-20 | Index the **whole** ACER Guidance (pp. 12–137), not only chapters 3–5 | Chapters 3–5 only (pp. 34–72) | Chapter 2 (scope, including geographical scope) matters to a Swiss desk; chapter 6 (market manipulation) is part of REMIT compliance; the extra pages cost little to embed. The risk is lower retrieval precision. | Task 5: if precision drops on REMIT questions, restrict by chapter via `section_heading` and compare in Task 6 |
| 2026-12-20 | Deploy FastAPI on Vercel (`api/index.py`, `vercel.json`, `requirements.txt`) | Render, FastAPI Cloud | The course deployed FastAPI to Vercel (Session 2); Git integration deploys on every push; Vercel supports Python 3.14 | If function duration limits are too short for ENTSO-E calls |
| 2026-12-20 | Memory lives in the browser (history and preferences sent with each request); server is stateless | Server-side checkpointer; Vercel KV or Postgres | Serverless instances don't share memory; browser storage needs no extra service | After the deadline, add Postgres for per-user memory |
| 2026-12-20 | Qdrant in memory, loaded from a prebuilt index file (`data/index/`) built offline | On-disk Qdrant rebuilt at startup; plain numpy index | No embedding calls at cold start; no disk needed; Qdrant is the course's vector store | If the index file grows past a few tens of MB |
| 2026-12-20 | Python 3.14 | Pin 3.13 | Vercel supports 3.12 to 3.15; the venv already runs 3.14 | If a dependency has no 3.14 wheel |
| 2026-12-20 | Guard and agent both on Haiku 5.5; larger models only on evidence | Haiku 4.5 guard; Sonnet 5.5 or Opus 5.5 agent | The guard has the strictest target (100% on must-refuse rows), so it shouldn't get the older model; cost and latency targets favour the small model for the agent | Task 5: if traces show reasoning failures, test Sonnet 5.5 as the agent (Task 6 model swap) |
| 2026-12-20 | Chunking: about 1800 characters (about 450 tokens), 240 overlap, split per page | Token-based splitting; larger chunks | Per-page splitting keeps the page number exact for citations; character counts need no tokenizer | Task 6, if retrieval misses clause boundaries |
| 2026-12-20 | Tunables: `TOP_K = 4`, `MAX_HISTORY_MESSAGES = 10`, `MAX_AGENT_STEPS = 6`, `MAX_TOOL_CHARS = 3000`, `ENTSOE_CACHE_TTL_S = 600` | Larger `TOP_K`, longer history | Keeps each request inside the 12 s and USD 0.05 targets | Task 6 experiments |

## Open decisions

- `TAVILY_DOMAINS`: which trusted domains (Phase 7). The README promises a restricted list.
- Eval judge model (Task 5): Sonnet 5.5 is the candidate; if chosen, update the README's evaluation framework line.
- Vercel `maxDuration`: check the default and the maximum for the plan before setting it.

## Update 22 Dec 2026
- **Deployment: local only.** The LiteLLM gateway is reachable only from the company network and its keys expire daily, so Vercel is not used. `vercel.json` and `api/index.py` stay for a future public model provider. The demo is a recorded video.
- **Tunables now in `config.py`:** `MAX_TOOL_CHARS` 8000, `ENTSOE_TIMEOUT_S` 30, `LLM_TIMEOUT_S` 25, `LLM_MAX_RETRIES` 1, `MAX_MESSAGE_CHARS` 1000.
- **Guard prompt:** the injection category is described abstractly, because the gateway rejected the earlier prompt that quoted an injection example (all 12 checks returned `guard_unavailable`). After the change `check_guard` passes 12/12.
- **Measured latency:** one hybrid question with live ENTSO-E took 70 s, above the 20 s target. Reported in Task 5.
- **Task 6 (22 Dec):** `RETRIEVAL_MODE` defaults to `hybrid` (BM25 + dense, RRF k=60, 20 candidates each) and `HARNESS_V2` to `1` (exact `[doc, p.N]` tags in the prompt, gate reads extended tags). Set `RETRIEVAL_MODE=dense HARNESS_V2=0` to reproduce the Task 5 baseline. Open issue: the guard is non-deterministic at temperature 1 on borderline messages.

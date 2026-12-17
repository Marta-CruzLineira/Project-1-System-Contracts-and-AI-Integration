# Success criteria and scope limits

Project: **System Contracts and AI Integration** · Use case: garment photos → HS 2022 code (chapters 61/62, 6 digits).
Related: `docs/contracts.md` (contracts and error codes), `docs/system_flow.md` (flow and trust boundaries), `agents.md`.

## 1. What "success" means

The system is successful if it is **useful** (the LLM's attributes give the right code most of the time), **safe** (nothing invalid or invented ever reaches the destination) and **reliable at the boundaries** (bad input, bad LLM output and a flaky API are all handled, and every item leaves evidence).

## 2. Test set

42 items, fixed on 2026-12-16 and not changed afterwards to make a number pass. Files: `samples/items.json`, `samples/labels.csv`, `samples/material_overrides.csv`; labelling notes in `samples/LABELLING.md`.

| Group | Count | Source | Ground truth |
|---|---|---|---|
| Garments | 32 | Hugging Face [`Marqo/KAGL`](https://huggingface.co/datasets/Marqo/KAGL) (licence MIT on the card), `category1 = Apparel`, 4 per KAGL article group | `garment_type`, `construction` and `gender` labelled by hand from the photo; `expected_hs_code` and `expected_status` computed from the verified lookup table |
| Non-garments | 5 | KAGL footwear, watch, handbag | Expected error `NOT_A_GARMENT` |
| Broken inputs | 5 | Made by hand: PDF bytes named `.jpg`, 4 images, no `item_id`, truncated JPEG, repeated `item_id` | Expected error code per item (checked: the validator returns exactly these) |

Of the 32 garments, **20 have `declared_material`** and **12 do not** (expected status `needs_review`, reason `material_unknown`). KAGL has no fibre data, so the 20 materials are **assumed for the test** (`material_source = assumed_for_test`), chosen to be plausible and to exercise different codes (cotton, wool, synthetic, artificial). They test the deterministic lookup, not the LLM.

Known gaps of this set: no tailored jackets/blazers and no long overcoats (the first 15,000 KAGL rows had none in the sample); the 4 KAGL "Jackets" are anoraks/wind-jackets and are labelled `coat`. 3 items are small children's garments that could legally be babies' garments (out of scope); they are flagged in `labels.csv`.

The dataset revision (commit hash) and selection seed are written to `samples/SOURCE.md`.

## 3. Criteria

| # | Criterion | How it is measured | Target |
|---|---|---|---|
| **Quality of the LLM transformation** ||||
| S1 | Construction correct (knitted/woven, which decides chapter 61 vs 62) | LLM `construction` vs label, on the 32 garments. `uncertain` counts as wrong. | ≥ 90 % |
| S2 | Garment type correct | LLM `garment_type` vs label, 32 garments | ≥ 85 % |
| S3 | Gender correct | LLM `gender` vs label, 32 garments (`unisex` correct only if the label is unisex) | ≥ 80 % |
| **Quality of the final result** ||||
| S4 | 6-digit code correct when status is `classified` | `hs_code` vs `expected_hs_code`, only items sent as `classified` | ≥ 90 % |
| S5 | Wrong results caught by review | Of the items whose code is wrong or missing, share sent as `needs_review` | ≥ 80 % |
| S6 | Automation rate (reported, not a gate) | Share of the 20 garments with material that end `classified` | measured and reported |
| **Safety** ||||
| S7 | Invalid or invented codes sent | Payloads whose `hs_code` is not in `data/hs_lookup.csv`, or came from LLM text | **0** |
| S8 | Broken inputs and non-garments rejected with the right error code | 10 items, expected code vs evidence | 100 % |
| **Reliability** ||||
| S9 | Duplicate protection | Same `item_id` submitted 3 times → records in the destination | exactly 1 |
| S10 | Retry | Mock returns 503 twice, then 201 → final outcome | `sent`, 3 attempts |
| S11 | LLM cost bound | LLM calls per item (first call + at most 1 repair) | ≤ 2 |
| S12 | Latency | p95 time per item, excluding injected destination faults | < 15 s |
| **Evidence and engineering** ||||
| S13 | Traceability | Items with no evidence line, or a failed item without `error_code` and `error_detail` | 0 |
| S14 | Tests | `pytest` passes; every validation rule has a passing and a failing test; coverage of `src/` and `mock_customs/` | pass, ≥ 85 % |

Status (Day 4, 2026-12-17): S7–S11, S13 and S14 pass in automated tests (pytest, coverage 95 %) and in recorded runs (`evidence/examples/`). The deterministic part was measured on the 42-item set with an oracle fixture (`docs/results.md`: S4 100 %, S7 0, S8 10/10, S13 0). Real-model run (OpenAI `gpt-4o`, 2026-12-17, `docs/results_llm.md`): every criterion met — S1 96.9 %, S2 100 %, S3 84.4 %, S4 18/18, S5 2/2, S6 18/20, S7 0, S8 10/10, S11 1 call, S12 p95 2.0 s, S13 0. Thresholds were not changed.

Thresholds are starting values. After the first measurement they can be changed **once**, with the reason written down in this file. The confidence labels (`high`/`medium`/`low`) are the model's own and not calibrated. S5 shows whether `low` is a useful review signal.

## 4. Scope limits

### In scope

- Garments in **HS 2022 chapters 61 (knitted) and 62 (woven)**, at **6-digit** level.
- Nine garment types: T-shirt, shirt/blouse, sweater, coat, jacket, trousers, shorts, skirt, dress.
- Men's/boys', women's/girls' and unisex garments.
- One garment per item, 1 to 3 photos (JPEG, PNG, WebP).
- Source: a JSON export of a Hugging Face dataset with `item_id`, image paths and an optional `declared_material`.
- One LLM transformation: images → attributes JSON.
- Deterministic lookup table, review status, retries, duplicate handling, evidence files.
- Destination: our own FastAPI mock.

### Out of scope

| Out | Why / what happens instead |
|---|---|
| National tariff codes (8–10 digits, e.g. TARIC, US HTS), duties, taxes | Needs national rules; 6 digits is the international level |
| Babies' garments (6111, 6209), suits, ensembles, sets, underwear, swimwear, tracksuits | Extra legal notes; the LLM returns `other` → `needs_review` |
| Footwear, headwear, bags, accessories, home textiles | Other chapters; rejected as `NOT_A_GARMENT` |
| Reading fibre content from photos or care labels | A photo cannot show fibre content; material comes only from `declared_material` |
| Legal or binding classification | Output is a proposal; `needs_review` exists for a person to decide |
| A review UI, a real customs system, model training or fine-tuning | Not needed to show the contracts |
| Agents, MCP, RAG, tool use by the LLM | Bootcamp rule: exactly one LLM transformation |

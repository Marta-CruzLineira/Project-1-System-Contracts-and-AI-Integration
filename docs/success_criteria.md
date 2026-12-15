# Success criteria and scope limits

Project: **System Contracts and AI Integration** · Use case: garment photos → HS 2022 code (chapters 61/62, 6 digits).
Related: `docs/contracts.md` (contracts and error codes), `docs/system_flow.md` (flow and trust boundaries), `agents.md`.

## 1. What "success" means

The system is successful if it is **useful** (the LLM's attributes give the right code most of the time), **safe** (nothing invalid or invented ever reaches the destination) and **reliable at the boundaries** (bad input, bad LLM output and a flaky API are all handled, and every item leaves evidence).

## 2. Test set

40 items, fixed before the first measurement and not changed afterwards to make a number pass.

| Group | Count | Source | Ground truth |
|---|---|---|---|
| Garments | 30 | Hugging Face [`Marqo/KAGL`](https://huggingface.co/datasets/Marqo/KAGL) (licence MIT on the card), `category1 = Apparel`, about 3–4 per garment type, mixed men/women | `garment_type` and `gender` from KAGL, checked by hand; `construction`, `declared_material` and `expected_hs_code` labelled by hand in `samples/labels.csv` |
| Non-garments | 5 | KAGL `category1 = Footwear` or `Accessories` | Expected error `NOT_A_GARMENT` |
| Broken inputs | 5 | Made by hand: a PDF renamed `.jpg`, a record with 4 images, a record without `item_id`, a corrupt image, a repeated `item_id` | Expected error code per item |

Of the 30 garments, **20 have `declared_material`** and **10 do not**. That way the "material unknown → Needs review" path is measured too.

The dataset revision (commit hash) and selection seed are written to `samples/SOURCE.md`.

## 3. Criteria

| # | Criterion | How it is measured | Target |
|---|---|---|---|
| **Quality of the LLM transformation** ||||
| S1 | Construction correct (knitted/woven, which decides chapter 61 vs 62) | LLM `construction` vs label, on the 30 garments. `uncertain` counts as wrong. | ≥ 90 % |
| S2 | Garment type correct | LLM `garment_type` vs label, 30 garments | ≥ 85 % |
| S3 | Gender correct | LLM `gender` vs label, 30 garments (`unisex` correct only if the label is unisex) | ≥ 80 % |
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

Status today (end of Day 2, without the LLM): S7–S11, S13 and S14 already pass in automated tests and in a live run with canned LLM answers. S1–S6 and S12 are measured on Day 4 with the real model.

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

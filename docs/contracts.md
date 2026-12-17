# Contracts — Garment photo → HS 2022 code

Project: **System Contracts and AI Integration** (5-day bootcamp).
Version: `contracts 2.0` · HS version: `HS2022` · Chapters: **61 (knitted) and 62 (woven)** · 6 digits only.

## Use case

Customs teams must give every garment a **Harmonized System (HS) code**. The right code depends on whether the garment is knitted or woven, its garment type, who it is for, and its main fibre. Many catalogs only have product photos, and a photo cannot show fibre content. This project proposes a **6-digit HS 2022 code (chapters 61 and 62)** from 1–3 photos plus the material declared by the source system, and sends doubtful cases to *Needs review*.

## Systems

| Role | System | Provides / expects |
|---|---|---|
| **Source** | Product catalog, simulated by a JSON export of the Hugging Face dataset `Marqo/KAGL` (`samples/items.json` + image files) | `item_id`, 1–3 image paths, optional `declared_material` |
| Integration | This repository (Python 3.11+) | Validates, calls the LLM once, validates, looks up the code, sends, writes evidence |
| LLM | A vision-capable model (one call per item, plus at most one repair) | Images → attributes JSON (C2) |
| Reference data | `data/hs_lookup.csv` | The only source of HS codes |
| **Destination** | Customs/ERP system, simulated by `mock_customs/` (FastAPI) | `POST /classifications` → 201 Created / 409 Duplicate |
| Evidence | `evidence/<run_id>.jsonl` + `ledger.sqlite` | One line per item per run |

The pipeline has three contracts, one per boundary:

| # | Contract | Boundary | Producer → consumer | Machine-readable schema |
|---|---|---|---|---|
| C1 | `InputRecord` | Source → integration | Hugging Face export (JSON) → our code | `contracts/input_record.schema.json` |
| C2 | `GarmentAttributes` | LLM → integration | Vision LLM → our code | `contracts/llm_output.schema.json` |
| C3 | `ClassificationRequest` | Integration → destination | Our code → `POST /classifications` | `contracts/classification.schema.json` |

Core rule: **the LLM describes, the code decides.** The LLM returns visual attributes only. It never returns an HS code, a material or an ID, and it never sees `item_id` or `declared_material`, so it cannot echo or invent them. The HS code comes from a lookup table (`data/hs_lookup.csv`), because HS codes are identifiers, not descriptions.

---

## C1. Input contract — `InputRecord`

**Source system:** the Hugging Face dataset [`Marqo/KAGL`](https://huggingface.co/datasets/Marqo/KAGL) (44,434 product photos, licence **MIT** on the dataset card), exported to `samples/items.json` by `scripts/export_hf_dataset.py`. KAGL has no fibre data, so `declared_material` is added by hand in `samples/material_overrides.csv` (or left out).

File format: a JSON array of records. One record per garment.

| Field | Type | Required | Allowed values / rule |
|---|---|---|---|
| `item_id` | string | yes | 1–64 chars, `^[A-Za-z0-9._-]+$`. Unique within the file. |
| `image_paths` | array of string | yes | **1 to 3** paths, relative to the items file. Each file must exist, have extension `.jpg`, `.jpeg`, `.png` or `.webp`, **and** real content of that type (checked by magic bytes, not by extension), be ≤ 5 MB, and have a short side ≥ 64 px. No duplicate paths. |
| `declared_material` | string or null | no | The **main fibre by weight**, as declared by the source system. One of: `cotton`, `wool`, `cashmere`, `silk`, `linen`, `polyester`, `polyamide`, `acrylic`, `elastane`, `viscose`, `modal`, `lyocell`, `other`. Missing, `null` and `"unknown"` all mean *not declared*. Case-insensitive, trimmed. |

No other fields are allowed (`additionalProperties: false`). Unknown fields are a rejection, so a typo like `declared_matrial` is caught instead of silently ignored.

### Valid examples

```json
{ "item_id": "15970", "image_paths": ["images/15970.jpg"], "declared_material": "cotton" }
```

```json
{ "item_id": "SKU-1042", "image_paths": ["images/1042_front.jpg", "images/1042_back.png"] }
```

### Invalid examples

| Record | Rejected with |
|---|---|
| `{ "image_paths": ["images/1.jpg"] }` | `MISSING_FIELD` (`item_id`) |
| `{ "item_id": 15970, "image_paths": ["images/1.jpg"] }` | `INVALID_TYPE` (`item_id` must be a string) |
| `{ "item_id": "A1", "image_paths": [] }` | `INVALID_IMAGE_COUNT` (0 images) |
| `{ "item_id": "A1", "image_paths": ["a.jpg","b.jpg","c.jpg","d.jpg"] }` | `INVALID_IMAGE_COUNT` (4 images) |
| `{ "item_id": "A1", "image_paths": ["spec.pdf"] }` | `INVALID_FILE_TYPE` (extension) |
| `{ "item_id": "A1", "image_paths": ["fake.jpg"] }` where the bytes are a PDF | `INVALID_FILE_TYPE` (magic bytes) |
| `{ "item_id": "A1", "image_paths": ["missing.jpg"] }` | `IMAGE_NOT_FOUND` |
| `{ "item_id": "A1", "image_paths": ["1.jpg"], "declared_material": "100% cotton" }` | `INVALID_VALUE` (not an allowed fibre) |
| `{ "item_id": "A 1", ... }` | `INVALID_VALUE` (space not allowed) |
| A second record with `item_id` `"A1"` in the same file | `DUPLICATE_ITEM` |

### Rejection rules (C1)

Checks run in this order and stop at the first failure. A rejected record **never reaches the LLM**.

| # | Check | Error code |
|---|---|---|
| 1.1 | Record is a JSON object | `INVALID_TYPE` |
| 1.2 | `item_id` and `image_paths` present | `MISSING_FIELD` |
| 1.3 | No unknown fields | `UNKNOWN_FIELD` |
| 1.4 | Field types correct | `INVALID_TYPE` |
| 1.5 | `item_id` pattern, `declared_material` in the allowed list | `INVALID_VALUE` |
| 1.6 | 1–3 image paths, no repeats | `INVALID_IMAGE_COUNT` |
| 1.7 | Extension is `.jpg`, `.jpeg`, `.png` or `.webp` | `INVALID_FILE_TYPE` |
| 1.8 | Path stays inside the source folder (`INVALID_VALUE` otherwise) and the file exists | `IMAGE_NOT_FOUND` |
| 1.9 | Size ≤ 5 MB (`INVALID_IMAGE`); magic bytes are an allowed image type **and** match the extension (`INVALID_FILE_TYPE`); decodable with short side ≥ 64 px (`INVALID_IMAGE`) | see left |
| 1.10 | `item_id` not seen earlier in this file, and not already sent in an earlier run (local ledger) | `DUPLICATE_ITEM` |

---

## C2. LLM contract — `GarmentAttributes`

**One transformation:** 1–3 images → one JSON object. The LLM has no tools, no retrieval and no say in what happens next.

**What the LLM receives:** a fixed prompt (`prompt_version`) and the images, re-encoded by our code (EXIF stripped). Nothing else: no `item_id`, no `declared_material`, no file names.

| Field | Type | Allowed values | Meaning |
|---|---|---|---|
| `garment_type` | string | `t_shirt`, `shirt_blouse`, `sweater`, `coat`, `jacket`, `trousers`, `shorts`, `skirt`, `dress`, `other`, `not_a_garment` | `t_shirt` includes tops/vests; `sweater` includes pullovers, cardigans, sweatshirts; `coat` includes anoraks, windcheaters and **padded, quilted, wind, rain and track jackets** (HS 61.01/62.01); `jacket` means only **tailored jackets and blazers** (the suit-type jackets of 61.03/61.04/62.03/62.04). `other` = a garment outside the list (underwear, swimwear, suit…). `not_a_garment` = shoes, bags, accessories, or no clear garment. |
| `construction` | string | `knitted`, `woven`, `uncertain` | Knitted (jersey, rib, fleece, knitwear) vs. woven (denim, poplin, twill, chiffon). |
| `gender` | string | `men`, `women`, `unisex`, `unknown` | `men` = men's or boys'; `women` = women's or girls'. |
| `short_description` | string | 10–200 chars | Type, colour, neckline, sleeves, closure, fit. No brand, no material claims. |
| `confidence` | string | `high`, `medium`, `low` | The model's own overall confidence. Not calibrated; it is measured against the test set. |

`additionalProperties: false`. **Any extra field is a contract violation**, including `hs_code`, `material` or `item_id`. That is how "never invent HS codes, materials or IDs" is enforced in code, not just asked for in the prompt.

### Valid example

```json
{
  "garment_type": "t_shirt",
  "construction": "knitted",
  "gender": "men",
  "short_description": "Navy short-sleeve crew-neck T-shirt, plain jersey, regular fit.",
  "confidence": "high"
}
```

### Invalid examples

| LLM response | Rejected with |
|---|---|
| `Sure! Here is the JSON: {"garment_type": ...` | `LLM_INVALID_JSON` |
| `{"garment_type": "t_shirt", "construction": "knitted", "gender": "men", "confidence": "high"}` | `LLM_MISSING_FIELD` (`short_description`) |
| `{ ..., "construction": "jersey" }` | `LLM_INVALID_VALUE` (not in enum) |
| `{ ..., "hs_code": "610910" }` | `LLM_INVALID_VALUE` (extra field: the LLM may not propose codes) |
| `{ ..., "material": "cotton" }` | `LLM_INVALID_VALUE` (extra field: the LLM may not claim material) |
| `{ ..., "confidence": 0.9 }` | `LLM_INVALID_VALUE` (wrong type) |

### Rejection rules (C2)

| # | Check | Error code | Retry? |
|---|---|---|---|
| 2.1 | Response parses as a single JSON object (no prose, no code fences) | `LLM_INVALID_JSON` | 1 repair retry, then reject |
| 2.2 | All 5 fields present | `LLM_MISSING_FIELD` | 1 repair retry, then reject |
| 2.3 | Types, enums, lengths correct; no extra fields | `LLM_INVALID_VALUE` | 1 repair retry, then reject |
| 2.4 | `garment_type` is not `not_a_garment` | `NOT_A_GARMENT` | no |
| 2.5 | Provider error or timeout | `LLM_UNAVAILABLE` | up to 3 with backoff |

Maximum LLM calls per item: **2** (first call + one repair). The repair message contains the validation error only, never the item data.

---

## Deterministic step — attributes + material → HS code

This step is plain code (`src/garment_hs/lookup.py`) and is fully unit-tested without an LLM.

1. **Material group.** `declared_material` → fibre group via a fixed map: `cotton`→cotton; `wool`→wool; `cashmere`→cashmere; `silk`→silk; `polyester`, `polyamide`, `acrylic`, `elastane`→synthetic; `viscose`, `modal`, `lyocell`→artificial; `linen`, `other`→other. Not declared → `none`.
2. **Gender rule.** For headings that are split by gender: `unisex` → women's heading (HS Chapter 61 Note 9 / Chapter 62 Note 9: garments that cannot be identified as men's or women's go to women's), and a review reason is added. For gender-neutral headings (6109 T-shirts, 6110 sweaters) gender is ignored.
3. **Lookup.** Key = `construction | garment_type | gender | fibre_group`. A key with no row gives no code (for example a woven T-shirt or a men's skirt).
4. **Code check.** The code found must match `^(61|62)\d{4}$`, exist in the table, and its chapter must match the construction (61 = knitted, 62 = woven). Failing this is a bug in our table → `HS_CODE_INVALID`, nothing is sent.
5. **Status.** `needs_review` if **any** reason below applies, otherwise `classified`.

| Review reason | When | `hs_code` sent |
|---|---|---|
| `construction_uncertain` | LLM `construction` = `uncertain` | `null` |
| `material_unknown` | No `declared_material` | `null` |
| `low_confidence` | LLM `confidence` = `low` | the code, if one was found |
| `gender_unknown` | `gender` = `unknown` and the heading is gender-split | `null` |
| `gender_unisex_note9` | `gender` = `unisex` and the heading is gender-split | women's code |
| `garment_type_other` | `garment_type` = `other` | `null` |
| `no_table_match` | Attributes are known but no row exists | `null` |

`needs_review` records **are** sent to the destination, so a person can finish them there. `classified` requires a non-null `hs_code`.

---

## C3. Output contract — `POST /classifications`

**Destination:** mock customs/ERP API, FastAPI, `mock_customs/`.

Request headers: `Content-Type: application/json`, `Authorization: Bearer <CUSTOMS_API_KEY>`.

| Field | Type | Allowed values / rule |
|---|---|---|
| `item_id` | string | Copied from the input, never from the LLM. Same pattern as C1. |
| `hs_code` | string or null | `^(61\|62)\d{4}$`, from the lookup table. `null` only when `status` = `needs_review`. |
| `hs_version` | string | `"HS2022"` |
| `status` | string | `classified`, `needs_review` |
| `review_reasons` | array of string | Empty if `classified`, at least one if `needs_review`. Values from the table above. |
| `garment_type` | string | C2 enum, minus `not_a_garment` |
| `construction` | string | `knitted`, `woven`, `uncertain` |
| `gender` | string | `men`, `women`, `unisex`, `unknown` |
| `declared_material` | string or null | Copied from the input |
| `fibre_group` | string | `cotton`, `wool`, `cashmere`, `silk`, `synthetic`, `artificial`, `other`, `none` |
| `short_description` | string | From the LLM, 10–200 chars |
| `confidence` | string | `high`, `medium`, `low` |
| `trace` | object | See *Traceability* |

### Valid examples

```json
{
  "item_id": "15970",
  "hs_code": "610910",
  "hs_version": "HS2022",
  "status": "classified",
  "review_reasons": [],
  "garment_type": "t_shirt",
  "construction": "knitted",
  "gender": "men",
  "declared_material": "cotton",
  "fibre_group": "cotton",
  "short_description": "Navy short-sleeve crew-neck T-shirt, plain jersey, regular fit.",
  "confidence": "high",
  "trace": {
    "run_id": "2026-12-15T13-02-11Z_a1b2c3",
    "lookup_key": "knitted|t_shirt|any|cotton",
    "table_version": "3f9a0c1d2e4b",
    "prompt_version": "attr-v1",
    "model": "openai/gpt-4o",
    "input_sha256": "9c1e…"
  }
}
```

```json
{
  "item_id": "SKU-1042",
  "hs_code": null,
  "hs_version": "HS2022",
  "status": "needs_review",
  "review_reasons": ["material_unknown"],
  "garment_type": "trousers",
  "construction": "woven",
  "gender": "women",
  "declared_material": null,
  "fibre_group": "none",
  "short_description": "Blue straight-leg denim jeans, five pockets, button fly.",
  "confidence": "medium",
  "trace": { "...": "..." }
}
```

### Invalid examples (rejected before sending, or by the API with 422)

| Body | Why |
|---|---|
| `"status": "classified", "hs_code": null` | `classified` needs a code |
| `"status": "classified", "review_reasons": ["low_confidence"]` | `classified` must have no reasons |
| `"status": "needs_review", "review_reasons": []` | `needs_review` needs a reason |
| `"hs_code": "6109.10"` or `"hs_code": 610910` | Code must be a 6-digit string |
| `"hs_code": "640299"` | Not chapter 61/62 |

### Destination responses and behaviour

| Response | Meaning | Integration action |
|---|---|---|
| `201 Created` | New classification stored | Evidence `sent`, save `classification_id`, add `item_id` to the ledger |
| `409 Conflict` | `item_id` already exists (the **duplicate key**; the client also sends it as the `Idempotency-Key` header, which must equal `item_id`, else 422) | Evidence `duplicate` (`DUPLICATE_ITEM`), **no retry**, add to ledger |
| `422 Unprocessable` | Body breaks the contract | Evidence `rejected` (`DESTINATION_REJECTED`), no retry. Should never happen: we validate C3 before sending. |
| `401 / 403` | Bad credentials | `DESTINATION_AUTH`, no retry, stop the run |
| `429`, `5xx`, timeout, connection error | Temporary | Retry up to **3** times, backoff `0.5 s × 2^n` + random jitter (0–0.25 s). Then `DESTINATION_UNAVAILABLE`. |

---

## Error codes (complete list)

| Code | Stage | Retry |
|---|---|---|
| `MISSING_FIELD`, `UNKNOWN_FIELD`, `INVALID_TYPE`, `INVALID_VALUE` | input | no |
| `INVALID_IMAGE_COUNT`, `INVALID_FILE_TYPE`, `IMAGE_NOT_FOUND`, `INVALID_IMAGE` | input | no |
| `DUPLICATE_ITEM` | input (same file or ledger) / destination 409 | no |
| `LLM_INVALID_JSON`, `LLM_MISSING_FIELD`, `LLM_INVALID_VALUE` | llm | 1 repair |
| `LLM_UNAVAILABLE` | llm | 3 with backoff |
| `NOT_A_GARMENT` | llm | no |
| `HS_CODE_INVALID` | lookup | no (table bug) |
| `DESTINATION_REJECTED`, `DESTINATION_AUTH` | destination | no |
| `DESTINATION_UNAVAILABLE` | destination | after 3 retries |

Adding a code means updating this file, the code and a test in the same change.

---

## Traceability and evidence

Every item processed in a run produces **one evidence line** in `evidence/<run_id>.jsonl`, whatever the outcome. A run also writes `evidence/<run_id>.summary.json` with counts per outcome and per error code.

| Evidence field | Content |
|---|---|
| `run_id` | `<UTC timestamp>_<6 hex>` |
| `item_id` | From the input (or `null` if missing) |
| `outcome` | `sent`, `duplicate`, `rejected` |
| `stage` | `input`, `llm`, `lookup`, `destination` |
| `error_code`, `error_detail` | `null` when the outcome is `sent` |
| `input_sha256` | sha256 of the record JSON + sha256 of each image's bytes |
| `llm_raw` | Raw LLM text (truncated to 2,000 chars); never image bytes |
| `llm_calls` | 0, 1 or 2 |
| `llm_latency_ms` | Time from the first LLM call to a validated C2 object (sent items) |
| `llm_served_model`, `llm_stop_reason`, `llm_tokens` | Real LLM only: model that answered (can differ from `model` if the server-side refusal fallback was used), stop reason, input/output tokens |
| `attributes` | The validated C2 object |
| `lookup_key`, `hs_code`, `status`, `review_reasons` | Result of the deterministic step |
| `request_body` | The C3 body that was sent |
| `destination` | `http_status`, `classification_id`, `attempts`, `latency_ms` |
| `table_version`, `prompt_version`, `model`, `contracts_version` | Versions used |
| `timestamp` | UTC ISO 8601 |

Never written to evidence or logs: image bytes or base64, API keys, `Authorization` headers.

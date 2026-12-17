# Test-set labels (`labels.csv`)

Labelled on 2026-12-16 by looking at each photo. 42 records: 32 garments, 5 non-garments, 5 broken inputs.

## Columns

| Column | Meaning |
|---|---|
| `item_id`, `kagl_category3`, `kagl_gender`, `kagl_text` | From the dataset, unchanged |
| `group` | `garment`, `non_garment`, `broken_input` |
| `expected_garment_type`, `expected_construction`, `expected_gender` | Hand labels from the photo (what the LLM should return) |
| `declared_material`, `material_source` | Main fibre given to the pipeline as input. KAGL has no fibre data, so these are `assumed_for_test`. Empty = not declared. |
| `expected_hs_code`, `expected_status`, `expected_reasons` | Computed from the hand labels + material with the verified `data/hs_lookup.csv` (same code path as the pipeline) |
| `expected_error` | For non-garments and broken inputs |
| `labeller_confidence`, `note` | How sure the label is, and why |

## Decisions worth knowing

- **KAGL "Jackets" → `coat`.** All 4 are padded, quilted, wind or track jackets. In HS 2022 those are anoraks/wind-jackets (61.01/62.01). The `jacket` heading (61.03/62.03 "jackets and blazers") is for tailored, suit-type jackets.
- **25700 (KAGL "Top") → `shirt_blouse`, woven.** It is a printed tunic blouse with a button placket, not a T-shirt. A good trap for the LLM.
- **13092 is ambiguous on purpose** (`labeller_confidence = low`): an adidas track top that looks knitted but could be woven, and could also be read as a zip sweatshirt (61.10).
- **Children's items 27225, 12830 and 12834** could be babies' garments (61.11/62.09) if made for a body height of 86 cm or less. Babies are out of scope; labelled as women's/unisex and flagged in `note`.
- **Unisex:** only 12834 (a T-shirt, so gender does not change the code).
- Every label in `expected_construction` comes from visual cues (jersey/rib vs. denim/poplin/twill/taffeta). A customs expert should confirm the `medium`/`low` ones before final scoring.

## Counts

- Garments 32: construction 23 woven, 9 knitted. With material 20 → `classified` 20; without material 12 → `needs_review` (`material_unknown`).
- Non-garments 5 → `NOT_A_GARMENT`.
- Broken inputs 5 → `INVALID_FILE_TYPE`, `INVALID_IMAGE_COUNT`, `MISSING_FIELD`, `INVALID_IMAGE`, `DUPLICATE_ITEM` (checked against the validator).

# Repo structure and HS lookup table

## Repository layout

```text
garment-hs/
├── README.md
├── agents.md                     # rules for AI coding assistants
├── pyproject.toml                # deps + ruff + pytest config
├── .env.example                  # CUSTOMS_URL, CUSTOMS_API_KEY, LLM_PROVIDER, LLM_API_KEY, LLM_MODEL (no real values)
├── .gitignore                    # .env, evidence/, samples/images/ (dataset images are not committed)
├── docs/
│   ├── contracts.md              # C1 input, C2 LLM, C3 output, error codes, evidence
│   ├── repo_structure.md         # this file
│   ├── success_criteria.md       # S1-S14, test set, scope limits
│   ├── hs_verification.md        # HS table checked against WCO HS 2022
│   ├── sources/                  # official WCO chapter 61/62 text
│   ├── system_flow.md            # zones, steps, trust boundaries TB1-TB5
│   ├── flow.mmd                  # diagram source
│   └── flow.png                  # rendered diagram
├── contracts/                    # JSON Schemas, the machine-readable contracts
│   ├── input_record.schema.json
│   ├── llm_output.schema.json
│   └── classification.schema.json
├── data/
│   └── hs_lookup.csv             # the ONLY source of HS codes
├── src/garment_hs/
│   ├── config.py                 # settings from environment variables
│   ├── errors.py                 # ErrorCode enum + PipelineError
│   ├── validation.py             # Pydantic errors -> contract error codes
│   ├── models.py                 # Pydantic models for C1, C2, C3
│   ├── source.py                 # load items.json, validate C1 (Day 2)
│   ├── lookup.py                 # attributes + material -> HS code + status (Day 2)
│   ├── destination.py            # httpx client, retries with backoff (Day 2)
│   ├── evidence.py               # evidence/<run_id>.jsonl writer (Day 2)
│   ├── llm.py                    # the ONE LLM call site (Day 3)
│   ├── pipeline.py               # wires the steps; pluggable attribute provider (Day 2 fixture, Day 3 LLM)
│   └── cli.py                    # python -m garment_hs.cli ...
├── mock_customs/
│   └── main.py                   # FastAPI: POST /classifications -> 201 / 409 / 422
├── scripts/
│   ├── export_hf_dataset.py      # Marqo/KAGL -> samples/items.json + images
│   ├── make_demo_samples.py      # offline demo export with every failure case
│   ├── make_oracle_fixture.py    # labels.csv -> tests/fixtures/oracle_attributes.json
│   ├── evaluate.py               # evidence + labels -> success criteria S1-S13 (Day 4)
│   └── verify_hs_table.py        # checks hs_lookup.csv against the WCO HS 2022 text
├── samples/
│   ├── items.json                # source-system export (C1 records)
│   ├── material_overrides.csv    # hand-declared main fibre per item_id
│   └── labels.csv                # ground truth for evaluation (Day 4)
├── tests/                        # pytest; no test calls a real LLM or the network
│   ├── fixtures/attributes.json  # canned LLM answers for Day 2 runs
│   └── fixtures/oracle_attributes.json  # answers = human labels ("perfect LLM")
└── evidence/                     # run outputs (gitignored), except:
    └── examples/                 # recorded runs, committed as Day 4 evidence
```

## Test-set source: Hugging Face `Marqo/KAGL`

- Dataset: [`Marqo/KAGL`](https://huggingface.co/datasets/Marqo/KAGL), 44,434 rows, one split `data`, not gated.
- Columns used: `item_ID`, `image`, `gender` (Men, Women, Boys, Girls, Unisex), `category1` (Apparel / Footwear / Accessories…), `category3` (e.g. Tshirts, Shirts, Jeans, Dresses).
- **Licence: MIT**, as declared on the dataset card (`license: mit`). The card also says: *"We do not own this dataset. KAGL dataset is a public dataset which can be accessed through Kaggle"* (the Kaggle "Fashion Product Images" dataset by Param Aggarwal). So: credit both, keep the images out of the public repo, and use them for the bootcamp evaluation only. Record the dataset revision (commit hash) used in `samples/README.md`.
- What it does **not** have: fibre composition, knitted/woven, HS codes. That is why `declared_material` comes from `material_overrides.csv` and the ground truth for construction and HS code in `labels.csv` is labelled by hand.

## HS lookup table (`data/hs_lookup.csv`)

Columns: `construction, garment_type, gender, fibre_group, hs_code, heading_text, verified`.
Key: `construction | garment_type | gender | fibre_group` (unique). 182 rows, 86 distinct codes.
`gender = any` is used for headings that are not split by gender (6109, 6110).

> **Verified.** All 182 rows were checked against the official WCO HS 2022 text of chapters 61 and 62 on 2026-12-16 (`verified = yes`). See `docs/hs_verification.md` and `scripts/verify_hs_table.py`.

How fibres map to groups (`declared_material` → `fibre_group`): cotton→cotton; wool→wool; cashmere→cashmere; silk→silk; polyester, polyamide, acrylic, elastane→synthetic; viscose, modal, lyocell→artificial; linen, other→other.

Combinations with **no row**, so they always go to `needs_review` with `no_table_match`: woven T-shirts, woven sweaters, men's skirts and dresses. Babies' garments (6111, 6209), suits, underwear, swimwear and tracksuits are out of scope (the LLM returns `other`).

| Construction | Garment type | Gender | cotton | wool | cashmere | silk | synthetic | artificial | other |
|---|---|---|---|---|---|---|---|---|---|
| knitted | coat | men | 610120 | 610190 | 610190 | 610190 | 610130 | 610130 | 610190 |
| knitted | coat | women | 610220 | 610210 | 610210 | 610290 | 610230 | 610230 | 610290 |
| knitted | jacket | men | 610332 | 610331 | 610331 | 610339 | 610333 | 610339 | 610339 |
| knitted | trousers | men | 610342 | 610341 | 610341 | 610349 | 610343 | 610349 | 610349 |
| knitted | shorts | men | 610342 | 610341 | 610341 | 610349 | 610343 | 610349 | 610349 |
| knitted | jacket | women | 610432 | 610431 | 610431 | 610439 | 610433 | 610439 | 610439 |
| knitted | dress | women | 610442 | 610441 | 610441 | 610449 | 610443 | 610444 | 610449 |
| knitted | skirt | women | 610452 | 610451 | 610451 | 610459 | 610453 | 610459 | 610459 |
| knitted | trousers | women | 610462 | 610461 | 610461 | 610469 | 610463 | 610469 | 610469 |
| knitted | shorts | women | 610462 | 610461 | 610461 | 610469 | 610463 | 610469 | 610469 |
| knitted | shirt_blouse | men | 610510 | 610590 | 610590 | 610590 | 610520 | 610520 | 610590 |
| knitted | shirt_blouse | women | 610610 | 610690 | 610690 | 610690 | 610620 | 610620 | 610690 |
| knitted | t_shirt | any | 610910 | 610990 | 610990 | 610990 | 610990 | 610990 | 610990 |
| knitted | sweater | any | 611020 | 611011 | 611012 | 611090 | 611030 | 611030 | 611090 |
| woven | coat | men | 620130 | 620120 | 620120 | 620190 | 620140 | 620140 | 620190 |
| woven | coat | women | 620230 | 620220 | 620220 | 620290 | 620240 | 620240 | 620290 |
| woven | jacket | men | 620332 | 620331 | 620331 | 620339 | 620333 | 620339 | 620339 |
| woven | trousers | men | 620342 | 620341 | 620341 | 620349 | 620343 | 620349 | 620349 |
| woven | shorts | men | 620342 | 620341 | 620341 | 620349 | 620343 | 620349 | 620349 |
| woven | jacket | women | 620432 | 620431 | 620431 | 620439 | 620433 | 620439 | 620439 |
| woven | dress | women | 620442 | 620441 | 620441 | 620449 | 620443 | 620444 | 620449 |
| woven | skirt | women | 620452 | 620451 | 620451 | 620459 | 620453 | 620459 | 620459 |
| woven | trousers | women | 620462 | 620461 | 620461 | 620469 | 620463 | 620469 | 620469 |
| woven | shorts | women | 620462 | 620461 | 620461 | 620469 | 620463 | 620469 | 620469 |
| woven | shirt_blouse | men | 620520 | 620590 | 620590 | 620590 | 620530 | 620530 | 620590 |
| woven | shirt_blouse | women | 620630 | 620620 | 620620 | 620610 | 620640 | 620640 | 620690 |

# System flow and trust boundaries

Diagram: `docs/flow.png` (source: `docs/flow.mmd`). Red arrows cross a trust boundary.

![System flow](flow.png)

## Zones

| Zone | What | Trust |
|---|---|---|
| A · Source | Hugging Face `Marqo/KAGL` export: `items.json` + image files | **Untrusted.** Fields can be missing, wrong type, duplicated; files can be fake, corrupt, huge, or contain text meant as instructions. |
| B · Integration | Our Python code, `hs_lookup.csv`, ledger | **Trusted.** The only zone that decides codes, status and what is sent. |
| C · LLM provider | External vision model | **Output untrusted.** Can return prose, missing fields, invented codes or materials, overconfidence. |
| D · Destination | Mock customs/ERP API | Trusted to enforce its own contract, but reached over a network that can fail. |
| E · Evidence | `evidence/*.jsonl`, summaries, logs | Restricted. Holds business data, so it must not hold secrets or images. |

## Steps

1. **Validate input (C1).** Required fields, types, `item_id` pattern, 1–3 images, extension + magic bytes, size, decodable, path inside the source folder, `item_id` not repeated in the file or already sent (ledger). Fail → evidence with error code; nothing goes to the LLM.
2. **Call the vision LLM.** Images only, re-encoded without EXIF. The model never sees `item_id`, `declared_material` or file names.
3. **Validate LLM output (C2).** One JSON object, 5 required fields, allowed values only, **no extra fields** (an `hs_code` or `material` from the LLM is rejected). One repair retry, then reject.
4. **Deterministic lookup.** `construction | garment_type | gender | fibre_group` → `hs_code` from `data/hs_lookup.csv`. Sets `classified` or `needs_review` with reasons.
5. **Validate request (C3).** Pydantic model; the destination validates again against the same JSON Schema.
6. **Send.** `POST /classifications`; 201 → sent, 409 → duplicate, retry only 429/5xx/timeouts.

Every item, at every exit, writes exactly one evidence line.

## Trust boundaries

| TB | Crossing | Risks | Controls |
|---|---|---|---|
| **TB1** | Source → integration | Missing/extra fields, wrong types, more than 3 images, fake file types (PDF named `.jpg`), corrupt or huge images, path traversal (`../`), duplicate `item_id`, prompt injection written inside an image | Strict C1 schema (`extra="forbid"`, strict types); magic-byte check that must match the extension; 5 MB and 64 px limits; decode test; paths must stay inside the source folder; duplicate check against the file and the ledger; reject before any LLM call |
| **TB2** | Integration → LLM provider | Product images and identifiers leave our system; cost | Send only the images (re-encoded, EXIF stripped); no `item_id`, material or file names; max 2 calls per item; check the provider's data-retention policy |
| **TB3** | LLM → integration | Not JSON, missing fields, values outside the enums, invented HS code / material / ID, instructions copied from an image, overconfidence | C2 schema with `additionalProperties: false`; the LLM has no tools; code never reads a code or material from LLM text; HS code only from the lookup table; status computed by code; `uncertain` / `low` / unknown material → `needs_review` |
| **TB4** | Integration → destination | Network errors, 5xx, credential leaks, duplicates, invalid bodies | Body validated against C3 before sending; `Authorization: Bearer` key from an environment variable; timeout 10 s; retry only 429/5xx/timeout, max 3, exponential backoff + jitter; 409 treated as duplicate, never retried; ledger + destination uniqueness on `item_id` |
| **TB5** | Integration → evidence and logs | Secrets or images written to disk; unreadable failures | Evidence writer refuses `authorization`, `api_key`, image bytes/base64 fields; LLM text truncated to 2,000 chars; every failure has `error_code` + `error_detail`; `evidence/` is gitignored |

Trusted reference data: `hs_lookup.csv` is checked at load time (unique keys, 6-digit codes, chapter 61 = knitted, 62 = woven), and its sha256 (`table_version`) is stored with every result, so each code can be traced to the exact table that produced it.

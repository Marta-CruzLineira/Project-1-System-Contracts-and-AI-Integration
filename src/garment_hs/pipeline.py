"""Wires the steps together. The attribute provider is pluggable:

- Day 2: a fixture provider (canned LLM responses from a JSON file), so the source and the
  destination can be tested end to end without any LLM.
- Day 3: llm.py provides the real vision call with the same signature.
"""

import json
from collections.abc import Callable
from pathlib import Path

from pydantic import ValidationError

from .destination import CustomsClient
from .errors import ErrorCode, PipelineError
from .evidence import EvidenceWriter, Ledger
from .lookup import LookupTable, classify
from .models import ClassificationRequest, GarmentAttributes, Trace
from .source import ValidItem, load_items
from .validation import llm_error

# Takes a validated item, returns the raw text the LLM produced.
AttributeProvider = Callable[[ValidItem], str]


def parse_attributes(raw: str) -> GarmentAttributes:
    """Validate raw LLM text against C2 (rules 2.1-2.3)."""
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        raise PipelineError(ErrorCode.LLM_INVALID_JSON, f"not valid JSON: {exc}", "llm") from None
    if not isinstance(data, dict):
        raise PipelineError(ErrorCode.LLM_INVALID_JSON, "JSON is not an object", "llm")
    try:
        return GarmentAttributes.model_validate(data)
    except ValidationError as exc:
        code, detail = llm_error(exc)
        raise PipelineError(code, detail, "llm") from None


def fixture_provider(path: Path) -> AttributeProvider:
    """Canned LLM responses keyed by item_id. A value may be an object or a raw string."""
    canned = json.loads(path.read_text(encoding="utf-8"))

    def provide(item: ValidItem) -> str:
        value = canned.get(item.record.item_id)
        if value is None:
            raise PipelineError(ErrorCode.LLM_UNAVAILABLE, "no fixture for this item", "llm")
        return value if isinstance(value, str) else json.dumps(value)

    return provide


def run(
    items_path: Path,
    provider: AttributeProvider,
    client: CustomsClient,
    table: LookupTable,
    evidence: EvidenceWriter,
    ledger: Ledger,
    *,
    prompt_version: str,
    model: str,
) -> dict:
    loaded = load_items(items_path, already_sent=ledger.ids())
    for rej in loaded.rejected:
        evidence.write(
            rej.item_id,
            "rejected",
            rej.stage,
            error_code=rej.code,
            error_detail=rej.detail,
            llm_calls=0,
        )

    for item in loaded.valid:
        rec = item.record
        common = {"input_sha256": item.input_sha256}
        raw = None
        try:
            raw = provider(item)
            attrs = parse_attributes(raw)
            result = classify(attrs, rec.declared_material, table)
            body = ClassificationRequest(
                item_id=rec.item_id,  # from the input, never from the LLM
                hs_code=result.hs_code,
                status=result.status,
                review_reasons=result.review_reasons,
                garment_type=attrs.garment_type,
                construction=attrs.construction,
                gender=attrs.gender,
                declared_material=rec.declared_material,
                fibre_group=result.fibre_group,
                short_description=attrs.short_description,
                confidence=attrs.confidence,
                trace=Trace(
                    run_id=evidence.run_id,
                    lookup_key=result.lookup_key,
                    table_version=table.version,
                    prompt_version=prompt_version,
                    model=model,
                    input_sha256=item.input_sha256,
                ),
            )
        except PipelineError as err:
            evidence.write(
                rec.item_id,
                "rejected",
                err.stage,
                error_code=err.code,
                error_detail=err.detail,
                llm_raw=(raw or "")[:2000],
                **common,
            )
            continue

        dest = client.send(body)
        if dest.outcome in ("sent", "duplicate"):
            ledger.add(rec.item_id, dest.classification_id, evidence.run_id)
        evidence.write(
            rec.item_id,
            dest.outcome,
            "destination",
            error_code=dest.error_code,
            error_detail=dest.error_detail,
            llm_raw=raw[:2000],
            attributes=attrs.model_dump(),
            lookup_key=result.lookup_key,
            hs_code=result.hs_code,
            status=result.status,
            review_reasons=result.review_reasons,
            request_body=body.model_dump(mode="json"),
            destination={
                "http_status": dest.http_status,
                "classification_id": dest.classification_id,
                "attempts": dest.attempts,
                "latency_ms": dest.latency_ms,
            },
            **common,
        )
    return evidence.close()

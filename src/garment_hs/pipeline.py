"""Wires the steps together. The attribute provider is pluggable:

- Day 2: a fixture provider (canned LLM responses from a JSON file), so the source and the
  destination can be tested end to end without any LLM.
- Day 3: llm.ClaudeAttributeProvider makes the real vision call with the same signature.

A provider is a callable item -> raw text. It may also have a repair(item, raw, error) method
that makes the single repair call allowed by C2 (returns None when it cannot repair).
"""

import json
import logging
import time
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

log = logging.getLogger(__name__)

# Takes a validated item, returns the raw text the LLM produced.
AttributeProvider = Callable[[ValidItem], str]

# C2 rules 2.1-2.3: one repair call is allowed, then the item is rejected.
REPAIRABLE = {ErrorCode.LLM_INVALID_JSON, ErrorCode.LLM_MISSING_FIELD, ErrorCode.LLM_INVALID_VALUE}
MAX_LLM_CALLS = 2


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


class FixtureProvider:
    """Canned LLM responses keyed by item_id. A value may be an object or a raw string.

    A key "<item_id>#repair" holds the answer to the repair call; without it, no repair.
    """

    def __init__(self, path: Path):
        self.canned = json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _text(value) -> str:
        return value if isinstance(value, str) else json.dumps(value)

    def __call__(self, item: ValidItem) -> str:
        value = self.canned.get(item.record.item_id)
        if value is None:
            raise PipelineError(ErrorCode.LLM_UNAVAILABLE, "no fixture for this item", "llm")
        return self._text(value)

    def repair(self, item: ValidItem, previous: str, error: PipelineError) -> str | None:
        value = self.canned.get(f"{item.record.item_id}#repair")
        return None if value is None else self._text(value)


def fixture_provider(path: Path) -> FixtureProvider:
    return FixtureProvider(path)


def get_attributes(
    item: ValidItem, provider: AttributeProvider
) -> tuple[GarmentAttributes, str, int]:
    """First call + at most one repair call (S11: <= 2 LLM calls per item).

    Returns (attributes, raw text of the accepted answer, number of LLM calls).
    On failure raises PipelineError with .raw and .llm_calls set for the evidence line.
    """
    raw = provider(item)
    calls = 1
    try:
        return parse_attributes(raw), raw, calls
    except PipelineError as first_err:
        repair = getattr(provider, "repair", None)
        if first_err.code not in REPAIRABLE or repair is None:
            first_err.raw, first_err.llm_calls = raw, calls
            raise
        repaired = repair(item, raw, first_err)
        if repaired is None:
            first_err.raw, first_err.llm_calls = raw, calls
            raise
        log.warning(
            "item %s: %s (%s), sent one repair call",
            item.record.item_id,
            first_err.code,
            first_err.detail,
        )
        calls += 1
        try:
            return parse_attributes(repaired), repaired, calls
        except PipelineError as second_err:
            second_err.detail = f"after repair: {second_err.detail}"
            second_err.raw, second_err.llm_calls = repaired, calls
            raise second_err from None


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
    log.info(
        "loaded %s: %d valid, %d rejected at input",
        items_path.name,
        len(loaded.valid),
        len(loaded.rejected),
    )
    for rej in loaded.rejected:
        log.error(
            "item %s rejected at input: %s - %s",
            rej.item_id or "(no item_id)",
            rej.code,
            rej.detail,
        )
        evidence.write(
            rej.item_id,
            "rejected",
            rej.stage,
            error_code=rej.code,
            error_detail=rej.detail,
            llm_calls=0,
        )

    abort: str | None = None  # set by a configuration error (bad key, unknown model)
    for item in loaded.valid:
        rec = item.record
        if abort:
            evidence.write(
                rec.item_id,
                "rejected",
                "llm",
                error_code=ErrorCode.LLM_UNAVAILABLE,
                error_detail=f"skipped, run stopped: {abort}",
                llm_calls=0,
                input_sha256=item.input_sha256,
            )
            continue
        common = {"input_sha256": item.input_sha256}
        raw = None
        calls = 0
        started = time.perf_counter()
        try:
            attrs, raw, calls = get_attributes(item, provider)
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
            raw = getattr(err, "raw", raw)
            calls = getattr(err, "llm_calls", calls or (1 if err.stage == "llm" else 0))
            log.error(
                "item %s rejected at %s: %s - %s", rec.item_id, err.stage, err.code, err.detail
            )
            if getattr(err, "fatal", False):
                abort = err.detail
                log.error("configuration error, no more LLM calls in this run: %s", err.detail)
            evidence.write(
                rec.item_id,
                "rejected",
                err.stage,
                error_code=err.code,
                error_detail=err.detail,
                llm_raw=(raw or "")[:2000],
                llm_calls=calls,
                **common,
                **_llm_meta(provider),
            )
            continue

        llm_ms = round((time.perf_counter() - started) * 1000)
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
            llm_calls=calls,
            llm_latency_ms=llm_ms,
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
            **_llm_meta(provider),
        )
        if dest.outcome == "sent":
            log.info(
                "item %s sent: hs_code=%s status=%s attempts=%s",
                rec.item_id,
                result.hs_code,
                result.status,
                dest.attempts,
            )
        else:
            log.warning(
                "item %s %s: %s %s",
                rec.item_id,
                dest.outcome,
                dest.error_code,
                dest.error_detail or "",
            )
    summary = evidence.close()
    if abort:
        summary["aborted"] = abort
    return summary


def _llm_meta(provider: AttributeProvider) -> dict:
    """Served model and token usage when the provider reports them (real LLM only)."""
    info = getattr(provider, "info", None)
    if info is None:
        return {}
    return {
        "llm_served_model": info.served_model,
        "llm_stop_reason": info.stop_reason,
        "llm_tokens": {"input": info.input_tokens, "output": info.output_tokens},
    }

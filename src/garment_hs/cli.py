"""Command line entry point.

python -m garment_hs.cli validate samples/items.json                      # C1 only
python -m garment_hs.cli send-fixture tests/fixtures/attributes.json samples/demo/items.json
python -m garment_hs.cli run samples/items.json                           # full pipeline + LLM

Add -v for debug logs. Logs go to stderr and to evidence/<run_id>.log; the JSON summary goes
to stdout. Logs never contain API keys or image data.
"""

import argparse
import json
import logging
import sys
from pathlib import Path

from .config import Settings, load_settings
from .destination import CustomsClient
from .errors import HINTS, ErrorCode, PipelineError
from .evidence import EvidenceWriter, Ledger, new_run_id
from .lookup import load_table
from .pipeline import AttributeProvider, fixture_provider, run
from .source import load_items

log = logging.getLogger("garment_hs")


def setup_logging(verbose: bool, log_file: Path | None = None) -> None:
    fmt = logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s", "%H:%M:%S")
    root = logging.getLogger("garment_hs")
    root.handlers.clear()
    root.setLevel(logging.DEBUG if verbose else logging.INFO)
    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(fmt)
    root.addHandler(console)
    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        fh = logging.FileHandler(log_file, encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
    # httpx logs full URLs at INFO; keep them out of the user's console.
    logging.getLogger("httpx").setLevel(logging.WARNING)


def print_report(summary: dict, evidence_path: Path) -> None:
    """Human-readable end of run: counts and what each error code means."""
    print(json.dumps(summary, indent=2))
    out = sys.stderr
    print("\n--- run summary ---", file=out)
    for outcome, n in sorted(summary.get("outcomes", {}).items()):
        print(f"  {outcome:<10} {n}", file=out)
    for code, n in sorted(summary.get("error_codes", {}).items()):
        hint = HINTS.get(ErrorCode(code), "") if code in ErrorCode.__members__ else ""
        print(f"  {code} x{n}: {hint}", file=out)
    if summary.get("aborted"):
        print(f"RUN STOPPED: {summary['aborted']}", file=out)
    print(f"evidence: {evidence_path}", file=out)


def cmd_validate(args: argparse.Namespace, settings: Settings) -> int:
    result = load_items(Path(args.items))
    ev = EvidenceWriter(settings.evidence_dir, new_run_id(), mode="validate-only")
    for item in result.valid:
        ev.write(item.record.item_id, "valid", "input", input_sha256=item.input_sha256)
    for rej in result.rejected:
        log.error("item %s rejected: %s - %s", rej.item_id or "(no item_id)", rej.code, rej.detail)
        ev.write(rej.item_id, "rejected", rej.stage, error_code=rej.code, error_detail=rej.detail)
    print_report(ev.close(), ev.path)
    return 0


def _run_pipeline(
    args: argparse.Namespace,
    settings: Settings,
    provider: AttributeProvider,
    prompt_version: str,
    model: str,
) -> int:
    if not settings.customs_api_key:
        log.error("CUSTOMS_API_KEY is not set. Add it to .env (any value works for the mock).")
        return 2
    table = load_table(settings.lookup_path)
    run_id = new_run_id()
    setup_logging(args.verbose, settings.evidence_dir / f"{run_id}.log")
    log.info("run %s: model=%s prompt=%s table=%s", run_id, model, prompt_version, table.version)
    ev = EvidenceWriter(
        settings.evidence_dir,
        run_id,
        table_version=table.version,
        prompt_version=prompt_version,
        model=model,
    )
    ledger = Ledger(settings.evidence_dir / "ledger.sqlite")
    client = CustomsClient(settings.customs_url, settings.customs_api_key)
    try:
        summary = run(
            Path(args.items),
            provider,
            client,
            table,
            ev,
            ledger,
            prompt_version=prompt_version,
            model=model,
        )
    finally:
        client.close()
        ledger.close()
    print_report(summary, ev.path)
    return 0


def cmd_send_fixture(args: argparse.Namespace, settings: Settings) -> int:
    provider = fixture_provider(Path(args.fixture))
    return _run_pipeline(args, settings, provider, "fixture", "fixture")


def cmd_run(args: argparse.Namespace, settings: Settings) -> int:
    from .llm import PROMPT_VERSION, make_provider

    provider = make_provider(
        args.provider or settings.llm_provider,
        args.model or settings.llm_model,
        settings.llm_api_key,
    )
    model = f"{provider.name}/{provider.model}"
    return _run_pipeline(args, settings, provider, PROMPT_VERSION, model)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="garment_hs")
    parser.add_argument("-v", "--verbose", action="store_true", help="debug logs")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("validate", help="validate the source export (C1) only")
    p.add_argument("items")
    p.set_defaults(func=cmd_validate)
    p = sub.add_parser("send-fixture", help="lookup + destination with canned attributes, no LLM")
    p.add_argument("fixture")
    p.add_argument("items")
    p.set_defaults(func=cmd_send_fixture)
    p = sub.add_parser("run", help="full pipeline with the vision LLM")
    p.add_argument("items")
    p.add_argument("--provider", choices=["openai", "anthropic"], help="override LLM_PROVIDER")
    p.add_argument("--model", help="override LLM_MODEL")
    p.set_defaults(func=cmd_run)
    args = parser.parse_args(argv)
    setup_logging(args.verbose)
    settings = load_settings()
    try:
        return args.func(args, settings)
    except PipelineError as err:  # e.g. items file unreadable: a clear message, no traceback
        log.error("%s: %s", err.code, err.detail)
        print(f"Error: {HINTS.get(err.code, err.detail)} ({err.detail})", file=sys.stderr)
        return 1
    except FileNotFoundError as err:
        log.error("file not found: %s", err.filename)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

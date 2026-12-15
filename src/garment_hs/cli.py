"""Command line entry point.

python -m garment_hs.cli validate samples/items.json
python -m garment_hs.cli send-fixture tests/fixtures/attributes.json samples/items.json
"""

import argparse
import json
import sys
from pathlib import Path

from .config import load_settings
from .destination import CustomsClient
from .evidence import EvidenceWriter, Ledger, new_run_id
from .lookup import load_table
from .pipeline import fixture_provider, run
from .source import load_items


def cmd_validate(args: argparse.Namespace) -> int:
    settings = load_settings()
    result = load_items(Path(args.items))
    ev = EvidenceWriter(settings.evidence_dir, new_run_id(), mode="validate-only")
    for item in result.valid:
        ev.write(item.record.item_id, "valid", "input", input_sha256=item.input_sha256)
    for rej in result.rejected:
        ev.write(rej.item_id, "rejected", rej.stage, error_code=rej.code, error_detail=rej.detail)
    summary = ev.close()
    print(json.dumps(summary, indent=2))
    print(f"evidence: {ev.path}", file=sys.stderr)
    return 0


def cmd_send_fixture(args: argparse.Namespace) -> int:
    settings = load_settings()
    if not settings.customs_api_key:
        print("CUSTOMS_API_KEY is not set", file=sys.stderr)
        return 2
    table = load_table(settings.lookup_path)
    run_id = new_run_id()
    ev = EvidenceWriter(
        settings.evidence_dir,
        run_id,
        table_version=table.version,
        prompt_version="fixture",
        model="fixture",
    )
    ledger = Ledger(settings.evidence_dir / "ledger.sqlite")
    client = CustomsClient(settings.customs_url, settings.customs_api_key)
    try:
        summary = run(
            Path(args.items),
            fixture_provider(Path(args.fixture)),
            client,
            table,
            ev,
            ledger,
            prompt_version="fixture",
            model="fixture",
        )
    finally:
        client.close()
        ledger.close()
    print(json.dumps(summary, indent=2))
    print(f"evidence: {ev.path}", file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="garment_hs")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("validate", help="validate the source export (C1) only")
    p.add_argument("items")
    p.set_defaults(func=cmd_validate)
    p = sub.add_parser("send-fixture", help="lookup + destination with canned attributes, no LLM")
    p.add_argument("fixture")
    p.add_argument("items")
    p.set_defaults(func=cmd_send_fixture)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

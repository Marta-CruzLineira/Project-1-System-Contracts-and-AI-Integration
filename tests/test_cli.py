"""CLI: user-facing errors and logs (Day 4)."""

import json

from garment_hs import cli


def test_unreadable_items_file_gives_clear_error(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("EVIDENCE_DIR", str(tmp_path / "ev"))
    bad = tmp_path / "items.json"
    bad.write_text("{not json")
    assert cli.main(["validate", str(bad)]) == 1
    err = capsys.readouterr().err
    assert "Error:" in err and "INVALID_TYPE" in err and "Traceback" not in err


def test_send_fixture_without_api_key(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("EVIDENCE_DIR", str(tmp_path / "ev"))
    monkeypatch.setenv("CUSTOMS_API_KEY", "")
    fx = tmp_path / "fx.json"
    fx.write_text("{}")
    assert cli.main(["send-fixture", str(fx), str(fx)]) == 2
    assert "CUSTOMS_API_KEY is not set" in capsys.readouterr().err


def test_validate_prints_summary_and_hints(src, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("EVIDENCE_DIR", str(tmp_path / "ev"))
    items = src.write(
        [{"item_id": "A", "image_paths": [src.img("a.jpg")]}, {"image_paths": ["x.jpg"]}]
    )
    assert cli.main(["validate", str(items)]) == 0
    out = capsys.readouterr()
    summary = json.loads(out.out)
    assert summary["outcomes"] == {"valid": 1, "rejected": 1}
    assert "MISSING_FIELD x1: A required field is missing" in out.err


def test_run_without_llm_key_gives_clear_error(src, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("EVIDENCE_DIR", str(tmp_path / "ev"))
    monkeypatch.setenv("CUSTOMS_API_KEY", "x")
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("LLM_API_KEY", "")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    items = src.write([{"item_id": "A", "image_paths": [src.img("a.jpg")]}])
    assert cli.main(["run", str(items)]) == 1
    err = capsys.readouterr().err
    assert "LLM_API_KEY" in err and "Traceback" not in err

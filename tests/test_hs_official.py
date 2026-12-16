"""hs_lookup.csv must keep matching the official WCO HS 2022 text (docs/sources/)."""

import importlib.util

from tests.conftest import ROOT


def test_table_matches_wco_hs2022(capsys):
    spec = importlib.util.spec_from_file_location("verify", ROOT / "scripts" / "verify_hs_table.py")
    verify = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verify)
    src = ROOT / "docs" / "sources"
    assert verify.main([str(src / "wco_hs2022_ch61.txt"), str(src / "wco_hs2022_ch62.txt")]) == 0
    assert "0 problems" in capsys.readouterr().out

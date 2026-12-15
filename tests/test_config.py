from garment_hs.config import load_settings


def test_env_file_does_not_override_real_env(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("# comment\nCUSTOMS_URL=http://from-file\nCUSTOMS_API_KEY='file-key'\n")
    monkeypatch.setenv("CUSTOMS_URL", "http://from-env")
    monkeypatch.delenv("CUSTOMS_API_KEY", raising=False)
    s = load_settings(env)
    assert s.customs_url == "http://from-env"
    assert s.customs_api_key == "file-key"
    assert "file-key" not in repr(s)

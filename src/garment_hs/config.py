"""Settings from environment variables only. No secrets in code."""

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    customs_url: str
    customs_api_key: str
    llm_provider: str
    llm_model: str
    llm_api_key: str
    evidence_dir: Path
    lookup_path: Path

    def __repr__(self) -> str:  # never print the key
        return (
            f"Settings(customs_url={self.customs_url!r}, llm_provider={self.llm_provider!r}, "
            f"llm_model={self.llm_model!r})"
        )


def load_dotenv(path: Path) -> None:
    """Read KEY=VALUE lines from .env without overriding real environment variables."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def load_settings(env_file: Path | None = ROOT / ".env") -> Settings:
    if env_file is not None:
        load_dotenv(env_file)
    return Settings(
        customs_url=os.environ.get("CUSTOMS_URL", "http://127.0.0.1:8001"),
        customs_api_key=os.environ.get("CUSTOMS_API_KEY", ""),
        llm_provider=os.environ.get("LLM_PROVIDER", "openai"),
        llm_model=os.environ.get("LLM_MODEL", ""),  # empty -> provider default (llm.py)
        llm_api_key=os.environ.get("LLM_API_KEY", ""),
        evidence_dir=Path(os.environ.get("EVIDENCE_DIR", ROOT / "evidence")),
        lookup_path=Path(os.environ.get("HS_LOOKUP_PATH", ROOT / "data" / "hs_lookup.csv")),
    )

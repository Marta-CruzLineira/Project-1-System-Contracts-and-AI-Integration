import io
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from garment_hs.destination import CustomsClient
from garment_hs.evidence import EvidenceWriter, Ledger
from garment_hs.lookup import load_table
from mock_customs.main import create_app

ROOT = Path(__file__).resolve().parents[1]
API_KEY = "test-key"


def make_image(path: Path, fmt: str = "JPEG", size=(128, 160), color=(20, 40, 120)) -> Path:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format=fmt)
    path.write_bytes(buf.getvalue())
    return path


@pytest.fixture
def src(tmp_path: Path):
    """A fake source-system folder. src.write(records) writes items.json."""

    class Src:
        dir = tmp_path
        images = tmp_path / "images"

        def img(self, name: str, fmt: str = "JPEG", **kw) -> str:
            self.images.mkdir(exist_ok=True)
            make_image(self.images / name, fmt, **kw)
            return f"images/{name}"

        def write(self, records) -> Path:
            p = tmp_path / "items.json"
            p.write_text(json.dumps(records))
            return p

    return Src()


@pytest.fixture(scope="session")
def table():
    return load_table(ROOT / "data" / "hs_lookup.csv")


@pytest.fixture
def api():
    app = create_app(api_key=API_KEY, faults_enabled=True)
    return TestClient(app)


@pytest.fixture
def sleeps():
    return []


@pytest.fixture
def client(api, sleeps):
    return CustomsClient("http://testserver", API_KEY, http_client=api, sleep=sleeps.append)


@pytest.fixture
def evidence(tmp_path):
    def make(run_id="run-1"):
        return EvidenceWriter(
            tmp_path / "evidence",
            run_id,
            table_version="x",
            prompt_version="fixture",
            model="fixture",
        )

    return make


@pytest.fixture
def ledger(tmp_path):
    led = Ledger(tmp_path / "evidence" / "ledger.sqlite")
    yield led
    led.close()

"""Source system: load the Hugging Face export and validate it against C1."""

import hashlib
import io
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image
from pydantic import ValidationError

from .errors import ErrorCode, PipelineError
from .models import InputRecord
from .validation import input_error

MAX_BYTES = 5 * 1024 * 1024
MIN_SHORT_SIDE = 64
EXTENSIONS = {".jpg": "jpeg", ".jpeg": "jpeg", ".png": "png", ".webp": "webp"}


@dataclass
class ValidItem:
    record: InputRecord
    images: list[bytes]
    input_sha256: str


@dataclass
class Rejected:
    item_id: str | None
    code: ErrorCode
    detail: str
    stage: str = "input"


@dataclass
class LoadResult:
    valid: list[ValidItem] = field(default_factory=list)
    rejected: list[Rejected] = field(default_factory=list)


def sniff(data: bytes) -> str | None:
    """Image type from magic bytes, never from the file name."""
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def _normalise(raw: dict[str, Any]) -> dict[str, Any]:
    out = dict(raw)
    mat = out.get("declared_material")
    if isinstance(mat, str):
        mat = mat.strip().lower()
        out["declared_material"] = None if mat in {"", "unknown"} else mat
    return out


def _check_images(paths: list[str], base_dir: Path) -> list[bytes]:
    if len(set(paths)) != len(paths):
        raise PipelineError(ErrorCode.INVALID_IMAGE_COUNT, "image_paths has repeats", "input")
    base = base_dir.resolve()
    images: list[bytes] = []
    for p in paths:
        ext = Path(p).suffix.lower()
        if ext not in EXTENSIONS:
            raise PipelineError(ErrorCode.INVALID_FILE_TYPE, f"{p}: extension {ext!r}", "input")
        full = (base / p).resolve()
        if not full.is_relative_to(base):
            raise PipelineError(
                ErrorCode.INVALID_VALUE, f"{p}: path outside source folder", "input"
            )
        if not full.is_file():
            raise PipelineError(ErrorCode.IMAGE_NOT_FOUND, f"{p}: not found", "input")
        if full.stat().st_size > MAX_BYTES:
            raise PipelineError(ErrorCode.INVALID_IMAGE, f"{p}: larger than 5 MB", "input")
        data = full.read_bytes()
        kind = sniff(data)
        if kind is None or kind != EXTENSIONS[ext]:
            raise PipelineError(
                ErrorCode.INVALID_FILE_TYPE,
                f"{p}: content is {kind or 'not an image'}, extension says {EXTENSIONS[ext]}",
                "input",
            )
        try:
            with Image.open(io.BytesIO(data)) as img:
                img.load()
                short = min(img.size)
        except Exception as exc:  # corrupt or truncated file
            raise PipelineError(
                ErrorCode.INVALID_IMAGE, f"{p}: cannot decode ({exc})", "input"
            ) from None
        if short < MIN_SHORT_SIDE:
            raise PipelineError(ErrorCode.INVALID_IMAGE, f"{p}: short side {short}px < 64", "input")
        images.append(data)
    return images


def input_hash(record: InputRecord, images: list[bytes]) -> str:
    h = hashlib.sha256(record.model_dump_json().encode())
    for data in images:
        h.update(hashlib.sha256(data).digest())
    return h.hexdigest()


def validate_record(
    raw: Any, base_dir: Path, seen: set[str], already_sent: set[str] | None = None
) -> ValidItem:
    """Apply C1 rules 1.1-1.10 in order. Raises PipelineError on the first failure."""
    if not isinstance(raw, dict):
        raise PipelineError(ErrorCode.INVALID_TYPE, "record is not a JSON object", "input")
    try:
        record = InputRecord.model_validate(_normalise(raw))
    except ValidationError as exc:
        code, detail = input_error(exc)
        raise PipelineError(code, detail, "input") from None
    images = _check_images(record.image_paths, base_dir)
    if record.item_id in seen:
        raise PipelineError(ErrorCode.DUPLICATE_ITEM, f"{record.item_id} repeated in file", "input")
    if already_sent and record.item_id in already_sent:
        raise PipelineError(
            ErrorCode.DUPLICATE_ITEM, f"{record.item_id} sent in an earlier run", "input"
        )
    seen.add(record.item_id)
    return ValidItem(record=record, images=images, input_sha256=input_hash(record, images))


def load_items(path: Path, already_sent: set[str] | None = None) -> LoadResult:
    """Read items.json (a JSON array of C1 records). A broken file rejects nothing silently."""
    result = LoadResult()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PipelineError(
            ErrorCode.INVALID_TYPE, f"cannot read {path.name}: {exc}", "input"
        ) from None
    if not isinstance(data, list):
        raise PipelineError(ErrorCode.INVALID_TYPE, "items file must be a JSON array", "input")
    seen: set[str] = set()
    for raw in data:
        item_id = raw.get("item_id") if isinstance(raw, dict) else None
        item_id = item_id if isinstance(item_id, str) else None
        try:
            result.valid.append(validate_record(raw, path.parent, seen, already_sent))
        except PipelineError as err:
            result.rejected.append(Rejected(item_id, err.code, err.detail, err.stage))
    return result

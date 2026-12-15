"""Map Pydantic validation errors to contract error codes (C1 and C2)."""

from pydantic import ValidationError

from .errors import ErrorCode

_TYPE_ERRORS = {
    "string_type",
    "list_type",
    "model_type",
    "dict_type",
    "bool_type",
    "int_type",
    "float_type",
    "none_required",
    "model_attributes_type",
}


def input_error(exc: ValidationError) -> tuple[ErrorCode, str]:
    """Return the highest-priority C1 error code (order of docs/contracts.md rules 1.1-1.6)."""
    found: list[tuple[int, ErrorCode, str]] = []
    for err in exc.errors():
        loc = ".".join(str(p) for p in err["loc"]) or "record"
        etype = err["type"]
        if etype == "missing":
            found.append((2, ErrorCode.MISSING_FIELD, f"{loc} is required"))
        elif etype == "extra_forbidden":
            found.append((3, ErrorCode.UNKNOWN_FIELD, f"unknown field {loc}"))
        elif etype in _TYPE_ERRORS:
            found.append((4, ErrorCode.INVALID_TYPE, f"{loc}: {err['msg']}"))
        elif loc == "image_paths" and etype in {"too_short", "too_long"}:
            found.append((6, ErrorCode.INVALID_IMAGE_COUNT, f"image_paths: {err['msg']}"))
        else:
            found.append((5, ErrorCode.INVALID_VALUE, f"{loc}: {err['msg']}"))
    _, code, detail = min(found, key=lambda f: f[0])
    return code, detail


def llm_error(exc: ValidationError) -> tuple[ErrorCode, str]:
    """C2: missing fields win over every other problem."""
    errs = exc.errors()
    missing = [".".join(map(str, e["loc"])) for e in errs if e["type"] == "missing"]
    if missing:
        return ErrorCode.LLM_MISSING_FIELD, f"missing: {', '.join(missing)}"
    first = errs[0]
    loc = ".".join(map(str, first["loc"])) or "response"
    if first["type"] == "extra_forbidden":
        return ErrorCode.LLM_INVALID_VALUE, f"field not allowed in LLM output: {loc}"
    return ErrorCode.LLM_INVALID_VALUE, f"{loc}: {first['msg']}"

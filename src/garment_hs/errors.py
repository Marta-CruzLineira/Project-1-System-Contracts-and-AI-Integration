"""Error codes. The complete list lives in docs/contracts.md; keep both in sync."""

from enum import StrEnum


class ErrorCode(StrEnum):
    # input (C1)
    MISSING_FIELD = "MISSING_FIELD"
    UNKNOWN_FIELD = "UNKNOWN_FIELD"
    INVALID_TYPE = "INVALID_TYPE"
    INVALID_VALUE = "INVALID_VALUE"
    INVALID_IMAGE_COUNT = "INVALID_IMAGE_COUNT"
    INVALID_FILE_TYPE = "INVALID_FILE_TYPE"
    IMAGE_NOT_FOUND = "IMAGE_NOT_FOUND"
    INVALID_IMAGE = "INVALID_IMAGE"
    DUPLICATE_ITEM = "DUPLICATE_ITEM"
    # llm (C2)
    LLM_INVALID_JSON = "LLM_INVALID_JSON"
    LLM_MISSING_FIELD = "LLM_MISSING_FIELD"
    LLM_INVALID_VALUE = "LLM_INVALID_VALUE"
    LLM_UNAVAILABLE = "LLM_UNAVAILABLE"
    NOT_A_GARMENT = "NOT_A_GARMENT"
    # lookup
    HS_CODE_INVALID = "HS_CODE_INVALID"
    # destination (C3)
    DESTINATION_REJECTED = "DESTINATION_REJECTED"
    DESTINATION_AUTH = "DESTINATION_AUTH"
    DESTINATION_UNAVAILABLE = "DESTINATION_UNAVAILABLE"


class PipelineError(Exception):
    def __init__(self, code: ErrorCode, detail: str, stage: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail
        self.stage = stage

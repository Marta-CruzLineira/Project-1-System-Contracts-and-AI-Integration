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


# Short user-facing explanation for each code: what went wrong and what to do.
HINTS: dict[ErrorCode, str] = {
    ErrorCode.MISSING_FIELD: "A required field is missing in the source record. Fix the export.",
    ErrorCode.UNKNOWN_FIELD: "The source record has a field the contract does not allow.",
    ErrorCode.INVALID_TYPE: "A field has the wrong type (e.g. a number instead of text).",
    ErrorCode.INVALID_VALUE: "A field value is not allowed (bad item_id, material or path).",
    ErrorCode.INVALID_IMAGE_COUNT: "Each item needs 1 to 3 different photos.",
    ErrorCode.INVALID_FILE_TYPE: "A file is not a real JPEG/PNG/WebP, or its content does not "
    "match its extension.",
    ErrorCode.IMAGE_NOT_FOUND: "A photo listed in the record does not exist.",
    ErrorCode.INVALID_IMAGE: "A photo is corrupt, larger than 5 MB or smaller than 64 px.",
    ErrorCode.DUPLICATE_ITEM: "This item_id was already processed. No second record was made.",
    ErrorCode.LLM_INVALID_JSON: "The model did not answer with JSON, even after one repair.",
    ErrorCode.LLM_MISSING_FIELD: "The model left out a required field, even after one repair.",
    ErrorCode.LLM_INVALID_VALUE: "The model used a value or field that is not allowed "
    "(e.g. it tried to give an HS code or a material).",
    ErrorCode.LLM_UNAVAILABLE: "The model could not be reached or declined. Run the item again "
    "later.",
    ErrorCode.NOT_A_GARMENT: "The photos do not show a garment in scope (shoes, bags...).",
    ErrorCode.HS_CODE_INVALID: "The lookup table produced an invalid code. Fix the table.",
    ErrorCode.DESTINATION_REJECTED: "The customs API rejected the request body.",
    ErrorCode.DESTINATION_AUTH: "The customs API refused the API key. Check CUSTOMS_API_KEY.",
    ErrorCode.DESTINATION_UNAVAILABLE: "The customs API was down after 3 retries. The item was "
    "not sent and can be run again.",
}

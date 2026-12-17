"""Mock customs/ERP destination system.

It is a separate system: it does not import the integration code. It validates bodies
against contracts/classification.schema.json, the shared contract.

POST /classifications -> 201 Created | 409 Duplicate item_id | 422 | 401
    Duplicate key: item_id (optional Idempotency-Key header must equal it)
GET  /classifications/{item_id}
Fault injection (tests and demos only, enabled with MOCK_FAULTS=1):
POST /_faults {"fail_next": 2, "status": 503}
"""

import json
import os
import secrets
import threading
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from jsonschema import Draft202012Validator

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "contracts" / "classification.schema.json"


def create_app(api_key: str | None = None, faults_enabled: bool | None = None) -> FastAPI:
    key = api_key if api_key is not None else os.environ.get("CUSTOMS_API_KEY", "")
    if not key:
        raise RuntimeError("CUSTOMS_API_KEY must be set for the mock API")
    faults_on = (
        faults_enabled if faults_enabled is not None else os.environ.get("MOCK_FAULTS") == "1"
    )
    validator = Draft202012Validator(json.loads(SCHEMA_PATH.read_text()))

    app = FastAPI(title="Mock customs/ERP API", version="2.0")
    store: dict[str, dict] = {}
    faults = {"fail_next": 0, "status": 503}
    lock = threading.Lock()
    app.state.store = store

    def check_auth(authorization: str | None) -> None:
        expected = f"Bearer {key}"
        if not authorization or not secrets.compare_digest(authorization, expected):
            raise HTTPException(status_code=401, detail="invalid credentials")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "classifications": len(store)}

    @app.post("/classifications")
    async def create(
        request: Request,
        authorization: str | None = Header(default=None),
        idempotency_key: str | None = Header(default=None),
    ):
        check_auth(authorization)
        with lock:
            if faults["fail_next"] > 0:
                faults["fail_next"] -= 1
                return JSONResponse({"detail": "injected fault"}, status_code=faults["status"])
        try:
            body = json.loads(await request.body())
        except json.JSONDecodeError:
            return JSONResponse({"detail": "body is not JSON"}, status_code=422)
        errors = [
            f"{'/'.join(map(str, e.path)) or '$'}: {e.message}" for e in validator.iter_errors(body)
        ]
        if errors:
            return JSONResponse({"detail": errors[:10]}, status_code=422)
        if idempotency_key is not None and idempotency_key != body["item_id"]:
            return JSONResponse({"detail": "Idempotency-Key must equal item_id"}, status_code=422)
        with lock:
            existing = store.get(body["item_id"])
            if existing:
                return JSONResponse(
                    {
                        "detail": "duplicate item_id",
                        "classification_id": existing["classification_id"],
                    },
                    status_code=409,
                )
            record = {
                "classification_id": f"cls_{len(store) + 1:06d}",
                "created_at": datetime.now(UTC).isoformat(),
                **body,
            }
            store[body["item_id"]] = record
        return JSONResponse(
            {"classification_id": record["classification_id"], "item_id": body["item_id"]},
            status_code=201,
        )

    @app.get("/classifications/{item_id}")
    def get_one(item_id: str, authorization: str | None = Header(default=None)):
        check_auth(authorization)
        if item_id not in store:
            raise HTTPException(status_code=404, detail="not found")
        return store[item_id]

    if faults_on:

        @app.post("/_faults")
        async def set_faults(request: Request):
            cfg = await request.json()
            with lock:
                faults["fail_next"] = int(cfg.get("fail_next", 0))
                faults["status"] = int(cfg.get("status", 503))
            return faults

    return app


def __getattr__(name: str):  # lets `uvicorn mock_customs.main:app` build the app lazily
    if name == "app":
        return create_app()
    raise AttributeError(name)

"""Aigen measurement service — FastAPI app served at http://aigen/measure."""
from __future__ import annotations

import logging

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from measure import extract_measurements

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("aigen")

app = FastAPI(title="Aigen Measurement Service", version="1.0.0")


@app.post("/measure")
async def measure(file: UploadFile = File(...)) -> JSONResponse:
    """
    POST an image (multipart/form-data, field name 'file') and receive
    extracted body and facial measurements as JSON.

    curl example:
        curl -s -X POST http://aigen/measure -F "file=@photo.jpg" | python3 -m json.tool
    """
    if not (file.content_type or "").startswith("image/"):
        raise HTTPException(status_code=400, detail="Upload must be an image (image/*).")

    raw = await file.read()
    if len(raw) == 0:
        raise HTTPException(status_code=400, detail="Empty file.")

    try:
        result = extract_measurements(raw)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        log.exception("Unexpected error during measurement extraction")
        raise HTTPException(status_code=500, detail="Internal processing error.") from exc

    return JSONResponse(content=result)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=80, log_level="info")

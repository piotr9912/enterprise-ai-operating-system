from typing import Literal

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .bridge import Input, library, prepare
from .core import documents, finance, graph, knowledge, review, store

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.middleware("http")
async def local(request: Request, next_call):
    if request.method == "POST":
        if request.headers.get("x-meridian") != "1":
            return JSONResponse({"detail": "Meridian only"}, 403)
        if int(request.headers.get("content-length", "0")) > 10_000_000:
            return JSONResponse({"detail": "Za duża paczka."}, 413)
    res = await next_call(request)
    res.headers["Cache-Control"] = "no-store"
    res.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
    )
    return res


@app.exception_handler(store.Conflict)
async def conflict(request, exc):
    return JSONResponse({"detail": str(exc)}, 409)


@app.exception_handler(ValueError)
async def invalid(request, exc):
    return JSONResponse({"detail": str(exc)}, 422)


@app.exception_handler(KeyError)
async def missing(request, exc):
    return JSONResponse({"detail": "Brak sprawy."}, 404)


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@app.get("/samples/{kind}")
def sample(kind: str):
    if kind == "network":
        return Response(
            (graph.ROOT / "data/case.json").read_bytes(), media_type="application/json"
        )
    if kind == "workbook":
        return Response(finance.demo(), media_type=XLSX)
    return Response(
        documents.demo(kind),
        media_type="image/png" if kind == "scan" else "application/pdf",
    )


@app.get("/runs")
def runs():
    return [
        {
            "id": r["run"],
            "invoice": r["state"]["case"]["invoice"],
            "phase": r["state"]["phase"],
            "created": r["created"],
        }
        for r in store.recent()
    ]


@app.post("/preview")
def preview(inp: Input):
    case, evidence = prepare(inp)
    return {"case": case.model_dump(), "evidence": evidence, "phase": "preview"}


@app.post("/runs")
def create(inp: Input):
    case, evidence = prepare(inp)
    row = store.create(case, evidence)
    return {"run": row["run"]}


@app.get("/runs/{key}")
def history(key: str):
    return store.history(key)


@app.get("/runs/{key}/xlsx")
def export(key: str):
    rows = store.history(key)
    if rows[-1]["state"]["phase"] != "approved":
        raise store.Conflict("Eksport wymaga zatwierdzenia notatki.")
    item = review.Fields(**rows[0]["state"]["evidence"]["fields"])
    return Response(review.excel([item]), media_type=XLSX)


class Command(BaseModel):
    version: int = Field(gt=0)
    action: Literal["run", "step", "rules", "approved", "rejected"]
    comment: str = Field(default="", max_length=350)


@app.post("/runs/{key}")
def action(key: str, cmd: Command):
    if cmd.action == "rules":
        return store.rules(key, cmd.version)
    if cmd.action in ("step", "run"):
        return store.advance(key, cmd.version, cmd.action == "run")
    return store.decide(key, cmd.version, cmd.action, cmd.comment)


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=350)
    ai: bool = False


@app.post("/ask")
def ask(q: Question):
    library()
    try:
        return knowledge.ask(q.question, q.ai)
    except (httpx.HTTPError, TypeError, AttributeError, KeyError) as err:
        raise ValueError(
            "Sprawdź Ollamę, Qwen i EmbeddingGemma lub wyłącz AI."
        ) from err


app.mount("/", StaticFiles(directory=graph.ROOT / "meridian/web", html=True))

"""Reconcile five domain modules against the same case before starting a run."""

import base64
import hashlib
import json
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from .core import documents, finance, graph, knowledge, review
from .core.agents import Case

POLICIES = {
    "shared": (
        "AP-01 · Rachunki",
        "Wspólny rachunek wymaga porównania danych odbiorcy z kartoteką obu dostawców. Przekaż sprawę do kontroli dostawców.",
    ),
    "short": (
        "AP-02 · Niedopłaty",
        "Niedopłata wymaga porównania wpłat z fakturą. Sprawdź identyfikatory transakcji i potwierdź brakującą kwotę z zespołem rozliczeń.",
    ),
    "over": (
        "AP-03 · Nadpłaty",
        "Nadpłata wymaga sprawdzenia, czy płatność nie została ujęta dwukrotnie. Zapisz identyfikatory obu wpisów.",
    ),
    "clear": (
        "AP-04 · Kontrola",
        "Zgodne kwoty wymagają jeszcze potwierdzenia numeru faktury, sprzedawcy i waluty przed zamknięciem sprawy.",
    ),
}


class Input(BaseModel):
    demo: Literal["orion", "invoice", "delta", "error", "scan"] = "orion"
    document: str | None = Field(default=None, max_length=6700000)
    network: str | None = Field(default=None, max_length=210000)
    workbook: str | None = Field(default=None, max_length=2700000)
    department: str = Field(default="Operacje", min_length=1, max_length=40)
    ai: bool = False
    failure: bool = False


def library():
    keys = {}
    for key, (title, text) in POLICIES.items():
        raw = text.encode()
        knowledge.add(title + ".md", raw)
        keys[key] = hashlib.sha256(raw).hexdigest()
    return keys


def decode(s):
    try:
        return base64.b64decode(s, validate=True)
    except ValueError as exc:
        raise ValueError("Niepoprawne kodowanie pliku.") from exc


def prepare(inp):
    raw = decode(inp.document) if inp.document is not None else documents.demo(inp.demo)
    lines, method, img = documents.extract(raw)
    fields, refs, _ = review.proposals(lines, False)
    values, errors = review.check(review.Fields(**fields))
    if errors:
        raise ValueError("Prism · " + " ".join(errors.values()))
    if values["currency"] != "PLN":
        raise ValueError("Scenariusz finansowy wymaga faktury w PLN.")
    source = (
        decode(inp.network)
        if inp.network is not None
        else (graph.ROOT / "data/case.json").read_bytes()
    )
    try:
        g = graph.build(json.loads(source))
    except (ValueError, RecursionError) as exc:
        raise ValueError("Nexus · sprawdź format i relacje JSON.") from exc
    n = values["number"]
    if n not in g or g.nodes[n]["type"] != "invoice":
        raise ValueError("Nexus · brak numeru faktury w grafie.")
    seller = next(g.predecessors(n))
    if g.nodes[seller]["name"].casefold() != values["seller"].casefold():
        raise ValueError("Nexus · inny wystawca faktury.")
    gross = int(Decimal(values["gross"]) * 100)
    if gross != g.nodes[n]["cents"] or g.nodes[n]["currency"] != "PLN":
        raise ValueError("Nexus · kwota lub waluta faktury różni się od grafu.")
    payments = list(g.successors(n))
    received = sum(g.nodes[t]["cents"] for t in payments)
    accounts = {a for p in payments for a in g.successors(p)}
    shared = [h for h in graph.findings(g)[0] if h["id"] in accounts]
    links = graph.investigate(g, "trace", n)["evidence"]
    for e in graph.investigate(g, "shared", n)["evidence"]:
        if e not in links:
            links.append(e)
    book = decode(inp.workbook) if inp.workbook is not None else finance.demo()
    try:
        report = finance.analyze(finance.read(book), dept=inp.department)
    except Exception as exc:
        raise ValueError("Margin · sprawdź arkusz Dane i nazwę działu.") from exc
    month = values["issued"][:7]
    summary = next((m for m in report["by_month"] if m["name"] == month), None)
    if summary is None:
        raise ValueError("Margin · brak miesiąca wystawienia w budżecie.")
    budget = f"{inp.department} · {month} · odchylenie kosztów od planu: {finance.money(summary['cost_gap'])}."
    keys = library()
    topics = (["shared"] if shared else []) + (
        ["short"] if gross > received else ["over"] if gross < received else []
    )
    procedures = []
    for topic in topics or ["clear"]:
        answer = knowledge.ask(POLICIES[topic][1], doc=keys[topic])
        procedures.append(answer["sources"][0])
    case = Case(
        invoice=n,
        expected=gross,
        received=received,
        currency="PLN",
        shared=bool(shared),
        ai=inp.ai,
        fail_once=inp.failure,
        procedure=" ".join(p["body"] for p in procedures),
        budget=budget,
    )
    evidence = {
        "fields": values,
        "lines": lines,
        "refs": refs,
        "method": method,
        "preview": img,
        "links": links,
        "accounts": sorted(accounts),
        "paths": [
            {
                "payment": t,
                "amount": g.nodes[t]["cents"],
                "account": next(g.successors(t)),
            }
            for t in payments
        ],
        "shared": shared,
        "procedures": procedures,
        "department": inp.department,
        "month": month,
        "summary": summary,
        "report": report,
        "custom": [
            k
            for k in ("document", "network", "workbook")
            if getattr(inp, k) is not None
        ],
        "digests": {
            k: hashlib.sha256(v).hexdigest()
            for k, v in [("document", raw), ("network", source), ("workbook", book)]
        },
    }
    return case, evidence

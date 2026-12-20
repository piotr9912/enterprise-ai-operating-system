"""Directed source facts, deterministic calculations and evidence retrieval."""

import itertools
import json
import re
from pathlib import Path
from typing import Literal

import networkx as nx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

ROOT = Path(__file__).resolve().parents[2]
TYPES = ["person", "company", "invoice", "payment", "account"]
KINDS = {
    "represents": "reprezentuje",
    "issued": "wystawia",
    "paid_by": "ma przypisaną płatność",
    "credited": "wpływa na",
}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Entity(Strict):
    id: str = Field(pattern=r"^[A-Z0-9-]{1,24}$")
    type: Literal["person", "company", "invoice", "payment", "account"]
    name: str = Field(min_length=1, max_length=64)
    currency: Literal["PLN", "EUR", "GBP", "USD"] | None = None
    cents: int | None = Field(default=None, ge=1, le=10**12)


class Link(Strict):
    src: str
    dst: str
    kind: Literal["represents", "issued", "paid_by", "credited"]
    source: str = Field(min_length=1, max_length=100)


class Case(Strict):
    nodes: list[Entity] = Field(min_length=1, max_length=60)
    edges: list[Link] = Field(min_length=1, max_length=100)


def build(raw):
    try:
        case = Case.model_validate(raw)
    except ValidationError as exc:
        err = exc.errors()[0]
        raise ValueError(
            "Sprawdź pole " + ".".join(map(str, err["loc"])) + " w JSON."
        ) from exc
    g = nx.DiGraph()
    for obj in case.nodes:
        if obj.id in g:
            raise ValueError("Powtórzony identyfikator " + obj.id)
        money = obj.type in ("invoice", "payment")
        if money != (obj.cents is not None) or money != (obj.currency is not None):
            raise ValueError(
                "Kwota i waluta wymagane wyłącznie dla faktur i płatności."
            )
        g.add_node(obj.id, **obj.model_dump(exclude_none=True))
    for i, edge in enumerate(case.edges, 1):
        a, b = edge.src, edge.dst
        if a not in g or b not in g or g.has_edge(a, b):
            raise ValueError("Brak węzła lub powtórzona relacja.")
        pos = list(KINDS).index(edge.kind)
        if (g.nodes[a]["type"], g.nodes[b]["type"]) != tuple(TYPES[pos : pos + 2]):
            raise ValueError("Niezgodne typy relacji " + edge.kind)
        if edge.kind == "paid_by" and g.nodes[a]["currency"] != g.nodes[b]["currency"]:
            raise ValueError("Różne waluty faktury i płatności.")
        g.add_edge(a, b, **edge.model_dump(), ref=f"E{i:02}")
    for n, d in g.nodes(data=True):
        if g.degree(n) == 0:
            raise ValueError("Brak powiązań dla " + n)
        if d["type"] in ("invoice", "payment") and g.in_degree(n) != 1:
            raise ValueError("Wymagane jedno źródło dla " + n)
        if d["type"] == "payment" and g.out_degree(n) != 1:
            raise ValueError("Wymagany jeden rachunek dla " + n)
    return g


def demo():
    return build(json.loads((ROOT / "data/case.json").read_text(encoding="utf-8")))


def amount(value, ccy):
    whole = f"{abs(value) // 100:,}".replace(",", " ")
    return ("−" if value < 0 else "") + f"{whole},{abs(value) % 100:02d} {ccy}"


def label(d):
    return d["name"] + (
        " · " + amount(d["cents"], d["currency"]) if "cents" in d else ""
    )


def edges(g):
    return sorted(g.edges.values(), key=lambda e: e["ref"])


def findings(g):
    shared = []
    balances = []
    for n, d in g.nodes(data=True):
        if d["type"] == "account":
            companies = sorted(
                i for i in nx.ancestors(g, n) if g.nodes[i]["type"] == "company"
            )
            if len(companies) > 1:
                totals = {}
                for p in g.predecessors(n):
                    tx = g.nodes[p]
                    c = tx["currency"]
                    totals[c] = totals.get(c, 0) + tx["cents"]
                shared.append({"id": n, "companies": companies, "totals": totals})
        if d["type"] == "invoice":
            diff = d["cents"] - sum(g.nodes[p]["cents"] for p in g.successors(n))
            if diff:
                balances.append({"id": n, "diff": diff, "currency": d["currency"]})
    return shared, balances


def snapshot(g):
    shared, balances = findings(g)
    return {
        "nodes": list(g.nodes.values()),
        "edges": edges(g),
        "shared": shared,
        "balances": balances,
        "kinds": KINDS,
    }


def investigate(g, mode, start="", end="", question=""):
    shared, balances = findings(g)
    if mode == "question":
        q = question.casefold().strip()
        match = [
            n
            for n, d in g.nodes(data=True)
            if any(
                re.search(r"(?<!\w)" + re.escape(x.casefold()) + r"(?!\w)", q)
                for x in (n, d["name"])
            )
        ]
        if len(match) > 2:
            raise ValueError("Wskaż maksymalnie dwa węzły.")
        if len(match) == 2:
            mode = "path"
            start, end = match
        elif re.search("niedop|nierozlicz|nadpłat|brakuje|saldo|różnic|niepełn", q):
            mode = "balances"
            start = match[0] if match else ""
        elif re.search("wspóln|wspoln|ten sam|dzielą|shared", q):
            mode = "shared"
            start = match[0] if match else ""
        elif match:
            mode = "trace"
            start = match[0]
        else:
            raise ValueError(
                "Zapytaj o wspólny rachunek, saldo lub wpisz nazwy dwóch węzłów."
            )
    chosen = set()
    notes = []

    def include(a, b):
        chosen.add((a, b) if g.has_edge(a, b) else (b, a))

    def trace(n):
        for node in nx.ancestors(g, n) | {n}:
            chosen.update(g.in_edges(node))
        for node in nx.descendants(g, n) | {n}:
            chosen.update(g.out_edges(node))

    if mode in ("trace", "path") and start not in g:
        raise ValueError("Wybierz węzeł.")
    if mode == "path":
        if end not in g or start == end:
            raise ValueError("Wybierz dwa różne węzły.")
        try:
            path = nx.shortest_path(g.to_undirected(), start, end)
        except nx.NetworkXNoPath:
            path = []
        for a, b in itertools.pairwise(path):
            include(a, b)
        notes.append(
            f"Najkrótsza ścieżka ma {len(path) - 1} relacji. Kierunek każdej relacji pokazują strzałki."
            if path
            else "Brak ścieżki w tym zbiorze."
        )
    elif mode == "trace":
        trace(start)
        notes.append("Powiązania wstecz i w przód dla " + label(g.nodes[start]) + ".")
    elif mode == "shared":
        for hit in shared:
            n = hit["id"]
            if start and start not in nx.ancestors(g, n) | {n}:
                continue
            for node in nx.ancestors(g, n) | {n}:
                if g.nodes[node]["type"] != "company":
                    chosen.update(g.in_edges(node))
            names = ", ".join(g.nodes[c]["name"] for c in hit["companies"])
            totals = " / ".join(amount(v, c) for c, v in hit["totals"].items())
            notes.append(
                f"{g.nodes[n]['name']} · {names}. Łączne wpłaty na rachunek {totals}. Zweryfikuj dane odbiorcy. Wspólny rachunek sam w sobie nie dowodzi nadużycia."
            )
    elif mode == "balances":
        for hit in balances:
            n = hit["id"]
            if start and start not in nx.ancestors(g, n) | nx.descendants(g, n) | {n}:
                continue
            trace(n)
            diff = hit["diff"]
            notes.append(
                g.nodes[n]["name"]
                + (" · niedopłata " if diff > 0 else " · nadpłata ")
                + amount(abs(diff), hit["currency"])
                + "."
            )
    else:
        raise ValueError("Nieznany tryb.")
    evidence = []
    for e in edges(g):
        a, b = e["src"], e["dst"]
        if (a, b) in chosen:
            evidence.append(
                {
                    "ref": e["ref"],
                    "source": e["source"],
                    "fact": f"{label(g.nodes[a])} {KINDS[e['kind']]} {label(g.nodes[b])}",
                }
            )
    return {
        "mode": mode,
        "notes": notes or ["Brak pasujących wyjątków w tym zbiorze."],
        "evidence": evidence,
    }

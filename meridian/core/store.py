"""Append-only snapshots. A stale browser cannot commit an old decision."""

import json
import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx

from .agents import FLOW, Case


class Conflict(Exception):
    pass


@contextmanager
def db():
    path = Path(
        os.environ.get("MERIDIAN_DB", str(Path.home() / ".meridian25" / "runs.sqlite"))
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as conn, conn:
        conn.row_factory = sqlite3.Row
        conn.execute("""CREATE TABLE IF NOT EXISTS events (
          run TEXT NOT NULL, version INTEGER NOT NULL, created TEXT NOT NULL,
          event TEXT NOT NULL, state TEXT NOT NULL, PRIMARY KEY(run,version))""")
        yield conn


def save(key, version, event, state):
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        current = (
            c.execute("SELECT MAX(version) FROM events WHERE run=?", (key,)).fetchone()[
                0
            ]
            or 0
        )
        if current != version:
            raise Conflict("Wersja zmieniona. Odśwież sprawę i sprawdź aktualny wynik.")
        c.execute(
            "INSERT INTO events VALUES(?,?,?,?,?)",
            (
                key,
                version + 1,
                datetime.now(UTC).isoformat(),
                event,
                json.dumps(state, ensure_ascii=False),
            ),
        )
    return {"run": key, "version": version + 1, "event": event, "state": state}


def create(case: Case, evidence):
    return save(
        uuid4().hex,
        0,
        "Utworzono sprawę",
        {"case": case.model_dump(), "phase": "analysis", "evidence": evidence},
    )


def unpack(row):
    return {**dict(row), "state": json.loads(row["state"])}


def get(key, version=None):
    with db() as c:
        row = c.execute(
            "SELECT * FROM events WHERE run=? ORDER BY version DESC LIMIT 1", (key,)
        ).fetchone()
        if row is None:
            raise KeyError(key)
        if version is not None and row["version"] != version:
            raise Conflict("Nieaktualna wersja. Odśwież sprawę.")
        return unpack(row)


def history(key):
    with db() as c:
        rows = [
            unpack(r)
            for r in c.execute(
                "SELECT * FROM events WHERE run=? ORDER BY version", (key,)
            )
        ]
    if not rows:
        raise KeyError(key)
    return rows


def recent():
    with db() as c:
        return [
            unpack(r)
            for r in c.execute("""SELECT e.* FROM events e JOIN
        (SELECT run,MAX(version) version FROM events GROUP BY run) AS latest USING(run,version)
        ORDER BY e.created DESC""")
        ]


def step(key, version):
    s = get(key, version)["state"]
    phase = s["phase"]
    if phase not in {"analysis", "retry", "draft", "critique"}:
        raise Conflict("Ten etap wymaga decyzji lub sprawa jest zamknięta.")
    s.pop("error", None)
    s.pop("evidence", None)
    try:
        out = FLOW.invoke(s)
    except (httpx.HTTPError, ValueError, TypeError, KeyError, AttributeError) as err:
        if not s["case"]["ai"] or phase not in ("draft", "critique"):
            raise
        s["error"] = (
            "Sprawdź Ollamę i model qwen2.5:3b. Ponów etap lub zmień tryb na reguły."
        )
        return save(key, version, "Błąd modelu · " + type(err).__name__, s)
    event = {
        "analysis": "Równoległa kontrola kwot i rachunku",
        "retry": "Ponowiono kontrolę rachunku",
        "draft": "Przygotowano notatkę",
        "critique": "Zakończono recenzję",
    }[phase]
    if out["phase"] == "retry":
        event += " · błąd rejestru"
    return save(key, version, event, out)


def advance(key, version, auto):
    for _ in range(4):
        result = step(key, version)
        s = result["state"]
        if not auto or s["phase"] in ("review", "retry") or s.get("error"):
            return result
        version = result["version"]
    raise Conflict("Osiągnięto limit kroków.")


def rules(key, version):
    s = get(key, version)["state"]
    if not s["case"]["ai"] or s["phase"] in ("approved", "rejected"):
        raise Conflict("Nie można zmienić trybu.")
    new_case = dict(s["case"], ai=False, fail_once=False)
    return save(
        key,
        version,
        "Wybrano reguły · ponowna analiza",
        {"case": new_case, "phase": "analysis"},
    )


def decide(key, version, action, comment):
    s = get(key, version)["state"]
    if s["phase"] != "review" or action not in ("approved", "rejected"):
        raise Conflict("Decyzja niedostępna na tym etapie.")
    if action == "approved" and s["critique"]["verdict"] != "OK":
        raise Conflict("Recenzent zgłosił zastrzeżenia. Odrzuć lub popraw dane.")
    if not comment.strip():
        raise ValueError("Dodaj uzasadnienie.")
    s["decision"] = {
        "action": action,
        "comment": comment.strip(),
        "reviewed_version": version,
    }
    s["phase"] = action
    return save(
        key,
        version,
        "Zatwierdzono notatkę" if action == "approved" else "Odrzucono notatkę",
        s,
    )

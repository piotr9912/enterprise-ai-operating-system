import base64
import json
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from unittest import IsolatedAsyncioTestCase, skipUnless
from unittest.mock import patch

import httpx
from openpyxl import load_workbook

from meridian.api import app
from meridian.bridge import Input, prepare
from meridian.core import agents, documents, finance, graph, knowledge, store


def encode(raw):
    return base64.b64encode(raw).decode()


class Tests(IsolatedAsyncioTestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        env = patch.dict(
            os.environ,
            MERIDIAN_DB=str(Path(d.name) / "runs.db"),
            MERIDIAN_LIBRARY=str(Path(d.name) / "library.db"),
        )
        env.start()
        self.addCleanup(env.stop)
        self.network = json.loads(
            (graph.ROOT / "data/case.json").read_text(encoding="utf-8")
        )

    def custom(self):
        return Input(network=encode(json.dumps(self.network).encode()))

    def run_case(self, **kwargs):
        case, e = prepare(Input(**kwargs))
        return store.create(case, e)["run"]

    def test_pipeline(self):
        key = self.run_case()
        r = store.advance(key, 1, True)
        s = r["state"]
        self.assertEqual(s["phase"], "review")
        self.assertEqual(s["routing"]["priority"], "P2")
        self.assertEqual(s["reconciliation"]["diff"], 184000)
        e = store.history(key)[0]["state"]["evidence"]
        self.assertEqual(e["summary"]["cost_gap"], 1000000)
        self.assertEqual(e["paths"][0]["payment"], "TX-103")
        self.assertIn("AP-02", e["procedures"][0]["name"])
        self.assertIn(e["procedures"][0]["body"], s["draft"]["text"])
        self.assertIn("10 000,00", s["draft"]["text"])

    def test_shared(self):
        key = self.run_case(demo="invoice")
        s = store.advance(key, 1, True)["state"]
        self.assertEqual(s["routing"]["priority"], "P1")
        self.assertEqual(s["reconciliation"]["diff"], 0)
        self.assertTrue(s["risk"]["shared"])
        self.assertIn("Wspólny", s["case"]["procedure"])

    def test_bad_invoice(self):
        with self.assertRaisesRegex(ValueError, "100.00"):
            self.run_case(demo="error")
        self.assertEqual(store.recent(), [])

    @skipUnless(documents.executable(), "Requires Tesseract")
    def test_scan(self):
        c, e = prepare(Input(demo="scan"))
        self.assertEqual(c.expected, 615000)
        self.assertTrue(e["method"].startswith("OCR"))

    def test_import(self):
        self.network["nodes"][11]["cents"] = 984000
        inp = self.custom()
        inp.document = encode(documents.demo("orion"))
        inp.workbook = encode(finance.demo())
        case, e = prepare(inp)
        key = store.create(case, e)["run"]
        self.assertEqual(
            store.advance(key, 1, True)["state"]["routing"]["priority"], "P3"
        )
        self.assertEqual(len(e["custom"]), 3)

    def test_overpaid(self):
        self.network["nodes"][11]["cents"] = 984001
        c, e = prepare(self.custom())
        self.assertIn("AP-03", e["procedures"][0]["name"])
        self.assertEqual(c.received - c.expected, 1)

    def test_wrong_issuer(self):
        self.network["nodes"][5]["name"] = "Another vendor"
        with self.assertRaisesRegex(ValueError, "wystawca"):
            prepare(self.custom())

    def test_mismatch(self):
        self.network["nodes"][8]["cents"] += 1
        with self.assertRaisesRegex(ValueError, "kwota"):
            prepare(self.custom())

    def test_budget(self):
        with self.assertRaisesRegex(ValueError, "Margin"):
            prepare(Input(department="Missing"))

    def test_retry(self):
        key = self.run_case(failure=True)
        a = store.advance(key, 1, True)
        self.assertEqual(a["state"]["phase"], "retry")
        b = store.advance(key, a["version"], True)
        self.assertEqual(b["state"]["risk"]["attempt"], 2)
        self.assertEqual(a["state"]["reconciliation"], b["state"]["reconciliation"])

    def test_race(self):
        key = self.run_case()
        v = store.advance(key, 1, True)["version"]

        def commit(action):
            try:
                store.decide(key, v, action, "Verified")
            except store.Conflict:
                return False
            return True

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(commit, ["approved", "rejected"])), 1)

    def test_ai_review(self):
        key = self.run_case(ai=True)
        with patch(
            "meridian.core.agents.llm",
            side_effect=[
                agents.Draft(text="Review required", refs=["R1", "R2"]),
                agents.Critique(verdict="CHECK", comment="Check the amount"),
            ],
        ):
            r = store.advance(key, 1, True)
        with self.assertRaises(store.Conflict):
            store.decide(key, r["version"], "approved", "ok")

    def test_fallback(self):
        key = self.run_case(ai=True)
        with patch(
            "meridian.core.agents.llm", side_effect=httpx.ConnectError("offline")
        ):
            r = store.advance(key, 1, True)
        self.assertIn("error", r["state"])
        v = store.rules(key, r["version"])["version"]
        self.assertEqual(store.advance(key, v, True)["state"]["phase"], "review")

    def test_rag(self):
        self.run_case()

        def fake(endpoint, **data):
            if endpoint == "tags":
                return {
                    "models": [
                        {"name": n, "digest": "v1"}
                        for n in (knowledge.CHAT, knowledge.EMBED)
                    ]
                }
            if endpoint == "embed":
                return {"embeddings": [[1, 0] for _ in data["input"]]}
            return {"message": {"content": "Test [9]"}}

        with patch.object(knowledge, "call", side_effect=fake):
            r = knowledge.ask("Niedopłata", True)
            self.assertIsNone(r["answer"])
            self.assertIn("AP-02", r["sources"][0]["name"])

    async def test_export(self):
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://localhost"
        ) as client:
            self.assertEqual((await client.post("/runs", json={})).status_code, 403)
            client.headers["x-meridian"] = "1"
            key = (await client.post("/runs", json={})).json()["run"]
            url = "/runs/" + key
            self.assertEqual((await client.get(url + "/xlsx")).status_code, 409)
            v = (await client.post(url, json={"action": "run", "version": 1})).json()[
                "version"
            ]
            self.assertEqual(
                (
                    await client.post(
                        url, json={"action": "approved", "version": v, "comment": "OK"}
                    )
                ).status_code,
                200,
            )
            book = load_workbook(BytesIO((await client.get(url + "/xlsx")).content))
            self.assertEqual(book.active["H2"].value, 9840)

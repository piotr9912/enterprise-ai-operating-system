"""Run a real local Qwen and EmbeddingGemma smoke test with disposable databases."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

from meridian.bridge import Input, prepare
from meridian.core import knowledge, store

if __name__ == "__main__":
    with TemporaryDirectory() as d:
        os.environ["MERIDIAN_DB"] = str(Path(d) / "test.db")
        os.environ["MERIDIAN_LIBRARY"] = str(Path(d) / "docs.db")
        key = store.create(*prepare(Input(ai=True)))["run"]
        result = store.advance(key, 1, True)["state"]
        print(result)
        if result["phase"] != "review":
            raise SystemExit("Check Qwen and model output")
        answer = knowledge.ask("Co zrobić, gdy wystąpi niedopłata?", True)
        print(answer)
        if not answer["answer"]:
            raise SystemExit("Check retrieval and citations")

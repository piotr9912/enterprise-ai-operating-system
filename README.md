# Meridian | Enterprise AI Operating System

A local financial operations workbench for investigating invoice discrepancies. A reviewer can trace an amount from a PDF to payment records, inspect the departmental budget, find the relevant procedure and approve or reject a handover note.

**Portfolio project 25** · [Windows guide in Polish](START_PL.md) · [Two-minute demo](DEMO.md) · [Integration tests](tests/test_meridian.py)

## Run locally

On Windows with the Python launcher, extract the archive and double-click **start_windows.bat**. Alternatively use Python 3.12–3.14 and an active virtual environment in the project root.

```sh
python -m pip install -r requirements.txt
python -m meridian
```

Open the loopback address printed in the terminal if needed. Stop with Ctrl+C. The first dependency installation needs internet access. The default PDF walkthrough works without Docker, OCR, API keys or a language model.

## One case across five modules

The code adapts the core Python modules of five earlier projects into a single process. No additional repositories or servers are needed for the default walkthrough.

| Module | Responsibility in Meridian | Evidence passed on |
| --- | --- | --- |
| [Prism](https://github.com/piotr9912/ai-document-intelligence) | Render a one-page invoice and verify gross against net and VAT | Extracted fields, line numbers and preview |
| [Nexus](https://github.com/piotr9912/enterprise-ai-knowledge-graph) | Match invoice ID, supplier, currency and gross against a NetworkX graph | Payment paths, account flags and source records |
| [Margin](https://github.com/piotr9912/ai-financial-copilot) | Read the supplied XLSX for the selected department and invoice month | Planned and actual costs, variance and row numbers |
| [Folio](https://github.com/piotr9912/local-private-ai-assistant) | Select and retrieve exception procedures from a local collection | Quoted lines, with optional semantic Q&A |
| [Conductor](https://github.com/piotr9912/ai-agent-orchestration-platform) | Coordinate parallel checks, routing, writing, review and human decisions | Versioned SQLite snapshots and a decision rationale |

[The bridge](meridian/bridge.py) derives the case from source inputs. The client cannot set a priority, computed difference or reviewer verdict through the decision endpoint.

## Architecture

```mermaid
flowchart TD
    PDF[Invoice] --> Prism
    Prism --> Match{Source checks}
    Graph[Payment graph] --> Match
    Book[Budget workbook] --> Match
    Match -->|Invalid| Stop[Return discrepancy]
    Match -->|Valid| Procedure[Retrieve procedure]
    Procedure --> Amount[Reconcile amounts]
    Procedure --> Account[Check account flag]
    Amount --> Route
    Account --> Route
    Route --> Writer --> Critic --> Review[Human review]
    Review -->|Approved| Export[Invoice row in Excel]
    Review -->|Rejected| Close[Close note]
```

The account check can simulate a first-attempt outage. Retry preserves the reconciliation result. Each completed stage commits a new version. A competing update with an old version returns HTTP 409. A failed model call can be retried or explicitly replaced with a fresh rule-based analysis. A CHECK verdict prevents approval.

## Business controls

- Monetary arithmetic uses integer grosze after decimal validation. A positive invoice balance is a shortfall. No overdue claim is inferred from that difference.
- A shared receiving account takes P1 precedence, an amount mismatch routes to P2, and a matched invoice without the flag routes to P3. A shared account is a review signal only.
- Budget figures are a separate context at department and month level. The invoice is never automatically added to the workbook. No causal link to the variance is inferred.
- The example budget has PLN 81,000 planned and PLN 91,000 actual costs for Operacje in June 2026. Its PLN 10,000 gap is separate from the PLN 1,840 shortfall on FV-408.
- An approved note enables an XLSX invoice row export. The JSON history is available after a run starts and includes the initial evidence snapshot. Neither action authorizes a payment.

## Inputs and optional AI

Use **Nowa analiza** to select a fixture or replace individual sources. Omitted sources use their demo equivalents. Use the three downloadable templates in the dialog. Only trusted synthetic inputs are appropriate.

- Single-page text PDF, PNG or JPEG up to 5 MB. Use the exact labels and one value per line from the template. Raster inputs require [Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html) with English or Polish language data. Scanned PDFs with an existing text layer use that layer.
- [Graph JSON](data/case.json) up to 150 KB. Use unique uppercase IDs, at most 60 nodes and 100 edges. Invoice number must equal the graph invoice ID. Each payment needs one invoice and one account. Payment amounts are positive integer minor units.
- PLN-only Excel data up to 2 MB. Use sheet Dane and the template headers. Each department-month needs one Przychody and one Koszty row with numeric plan and actual values. Use YYYY-MM text for the month.
- Optional [Ollama](https://ollama.com/download/windows) runs at 127.0.0.1 port 11434. Install **qwen2.5:3b** for writing and critique. Add **embeddinggemma** for semantic procedure questions. The two toggles are independent. The former sends findings, team, procedure, budget summary and draft to the local model. The latter embeds procedure text and the question, then prompts Qwen with up to three excerpts. Numeric reference validation cannot guarantee factual accuracy. Check source evidence manually.

## Tests and scope

Run **python -m unittest -v**. Tests use synthetic inputs and mocked model calls. The OCR test skips when Tesseract is unavailable. GitHub Actions installs Tesseract on Ubuntu and also runs a Windows job. **python -m tests.live** requires the two local models.

Single-user educational prototype. No authentication, production controls, banking connections or immutable audit storage. Repeated submissions create independent simulations. The app binds to loopback. Local unencrypted databases under ~/.meridian25 hold the cases, extracted data, previews, procedure text and optional embeddings. Override storage with MERIDIAN_DB and MERIDIAN_LIBRARY. The export can contain all of the case's history. Use fictional data only.

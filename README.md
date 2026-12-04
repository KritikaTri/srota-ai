# SrotaAI — Real-Time Pharmacovigilance for India

**Existing hosted demo (Cloud Run; returning 503 at last check): https://srotaai-509750593944.asia-south1.run.app/**
**AI for Bharat 2026 · Theme 6 — Real-Time Social Listening for Patient Safety Signals.**

SrotaAI continuously ingests adverse-event signals from openFDA, Reddit, RSS feeds, and patient-review sites; runs PRR / χ² / IC disproportionality math with MHRA thresholds; and surfaces tier-coded signals through a FastAPI dashboard. Every action is recorded in a tamper-evident hash-chained audit log.

[![CI](https://github.com/KritikaTri/srota-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/KritikaTri/srota-ai/actions/workflows/ci.yml)

## Architecture

```mermaid
flowchart LR
    subgraph Sources
        R[Reddit]
        F[openFDA / FAERS]
        RSS[RSS feeds]
        H[Any HTML page<br/>CSS selectors]
        W[WhatsApp / X<br/>fixture-driven]
    end
    Sources --> C[Connector registry<br/>+ fetch retry ladder]
    S[Scheduler<br/>real-time / daily / weekly] --> RUN
    C --> RUN[Runner<br/>watermark + dedupe]
    RUN --> PII[PII redaction<br/>phone, Aadhaar, PAN, ...]
    PII --> ENR[NER + sentiment<br/>India-locale drug synonyms]
    ENR --> DB[(SQLite store)]
    DB --> SIG[Signal job<br/>PRR / chi-square / IC]
    SIG --> DB
    DB --> UI[FastAPI dashboard<br/>signals, projects, compliance]
    RUN -.->|every action| AUD[(Hash-chained audit log)]
    SIG -.-> AUD
    UI -.-> AUD
```

### Retrieval-augmented Q&A (optional)

`srotaai/rag/` adds a LangChain (LCEL) RAG layer over the ingested reports: chunk → embed → **Chroma** vector store → retriever → grounded prompt → answer with `[record_id]` citations. It is optional and the core app never imports it.

```bash
pip install -r requirements-rag.txt
python -m srotaai.rag index --db srotaai_seed.db          # build the vector index
python -m srotaai.rag ask "Are there reports of rash with hydroxychloroquine?" --db srotaai_seed.db
python -m srotaai.rag eval --db srotaai_seed.db           # Hit@k / MRR vs random baseline
curl "localhost:8000/api/ask?q=headache+with+metformin"   # same thing over HTTP
```

- **Embeddings** (`SROTAAI_EMBEDDINGS`): `local` (default, sentence-transformers all-MiniLM-L6-v2, no API key), `openai`, or `hashing` (deterministic, dependency-free; used in tests/CI).
- **LLM**: none by default, so answers are *extractive* (closest reports, no generation). Set `SROTAAI_RAG_LLM=openai` + `OPENAI_API_KEY` for generated answers. The prompt restricts answers to retrieved reports, forces citations, and forbids causal claims and medical advice.
- **Evaluation caveat**: `eval` builds synthetic queries from NER drug/event co-occurrence, so it is a regression/comparison tool, not human-labelled ground truth.

A **project** (YAML or the onboarding UI) bundles keywords, sources and per-source latency. New sources need no code: add a block to the project, or point the `html_stealth` connector at any URL.

---

## Quick start

### Run locally

**Requirements:** Python 3.11 or newer, git.

> ⚠️ **Important — pick the right command for your OS.**
> `run.sh` is for Linux/macOS only. **Do not double-click it on Windows** — it will not work and may launch WSL.

#### Windows (PowerShell, cmd, or double-click)

```cmd
git clone https://github.com/KritikaTri/srota-ai.git
cd srota-ai
run.bat
```

Or just double-click `run.bat` in File Explorer. Then open **http://localhost:8001**.

#### macOS / Linux

```bash
git clone https://github.com/KritikaTri/srota-ai.git
cd srota-ai
chmod +x run.sh
./run.sh
```

Then open **http://localhost:8001**.

The script (whichever flavour) will:
1. Create a `.venv/` virtual environment
2. Install dependencies from `requirements.txt`
3. Initialise the SQLite database from the included seed snapshot
4. Start the server on port 8001

```bash
./run.sh stop      # or:  run.bat stop      stop the server
./run.sh restart   # or:  run.bat restart   restart with latest code
```

#### Docker (any OS — most reliable)

```bash
git clone https://github.com/KritikaTri/srota-ai.git
cd srota-ai
docker build -t srotaai .
docker run -p 8001:8000 srotaai
```

Then open **http://localhost:8001**.

#### Manual fallback (any OS, no scripts)

```bash
python -m venv .venv
# Linux/macOS:
source .venv/bin/activate
# Windows:
.venv\Scripts\activate

pip install -r requirements.txt
copy srotaai_seed.db srotaai.db   # Windows
cp srotaai_seed.db srotaai.db     # Linux/macOS
python -m uvicorn srotaai.web.app:app --host 0.0.0.0 --port 8001
```

### Public AWS EC2 demo

For a public read-only portfolio deployment, use the Terraform stack in
[`deploy/aws-ec2`](deploy/aws-ec2/README.md). It creates a public EC2 instance,
dedicated VPC, Systems Manager access, CloudWatch logs/alarms, builds the Docker
image, and serves the seeded dashboard. GitHub Actions validates Terraform on
infrastructure changes. **AWS resources are billable**; the guide includes
security boundaries, costs, troubleshooting, and `terraform destroy` cleanup
steps. No AWS resources are created until you run `terraform apply` in that
deployment directory.

### Troubleshooting

| Problem | Fix |
|---|---|
| Double-clicking `run.sh` on Windows opens WSL or fails | Use `run.bat` instead. `.sh` files are Linux/macOS only. |
| `python: command not found` (Windows) | Install Python 3.11+ from [python.org](https://python.org), **check "Add Python to PATH"** during install, restart your terminal. |
| `python3: command not found` (Linux/macOS) | Install Python 3.11+ from [python.org](https://python.org) or your package manager (`brew install python@3.11`, `apt install python3.11`). |
| `port 8001 already in use` | Stop the existing server (`./run.sh stop` / `run.bat stop`), or pick a new port: `PORT=9000 ./run.sh` (Linux/macOS) / `set PORT=9000 && run.bat` (Windows). |
| `pip install` fails on `lxml` / `cryptography` | Linux: `sudo apt install build-essential python3-dev`. macOS: `xcode-select --install`. Windows: install [Visual C++ Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/). |
| Hosted demo says “503 Server Error” | Cloud Run has no ready instance/revision. Run locally at `http://localhost:8001`; deployment logs and the active Google Cloud project are needed to restore the hosted URL. |
| Page is blank / CSS broken | Hard-refresh (Ctrl+Shift+R / Cmd+Shift+R). |
| Nothing works at all | Try the **Docker** path — it sidesteps every Python/PATH issue. |

**Health check:** `GET /_ping` returns a zero-CSS heartbeat page.

---

## What's where

| Path | Purpose |
|---|---|
| `srotaai/web/app.py`            | FastAPI app — Home, Projects, Signals, Compliance, Agentic Onboarding, Search, About |
| `srotaai/web/templates/`        | Jinja templates (Tailwind-styled) |
| `srotaai/runner.py`             | `python -m srotaai.runner projects/<f>.yaml` — fans a project to its connectors, advances watermark, deduplicates, writes through the store |
| `srotaai/store.py`              | SQLite store. Tables: `projects`, `sources`, `records`, `watermarks`, `signals`, `audit_log`. Uses `BEGIN IMMEDIATE` so concurrent audit appends stay chained |
| `srotaai/signals.py`            | `python -m srotaai.signals <project_id>` — PRR / χ² / IC with Haldane–Anscombe correction; writes into `signals` |
| `srotaai/audit.py`              | `python -m srotaai.audit <db>` — verifies the Merkle-chained audit log |
| `srotaai/connectors_extra.py`   | `html_stealth`, `openfda`, real Reddit, X-stub. Auto-registers into the connector REGISTRY |
| `srotaai/ner.py` / `pii.py`     | India-locale NER (Crocin → paracetamol …) and PII redaction (phone, Aadhaar, PAN, …) |
| `srotaai/ml/`                   | ADE classifier and CRF entity training/evaluation; licensed corpora and model artifacts stay out of Git |
| `tests/`                        | pytest suite: signal math, PII, audit chain, SSRF guard, route smoke tests (`pytest -q`) |
| `spikes/`                       | Round-1 spike scripts. `spike1_connectors.py` is **imported at runtime** as the connector registry — do not delete |
| `projects/pv-india-otc.yaml`    | Live demo project: openFDA, Reddit, FDA Recalls RSS, 1mg reviews |

---

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

RAG tests: `pip install -r requirements-rag.txt && pytest tests/test_rag.py` (skipped automatically when the extras are absent).

CI runs the suite on Python 3.11 and 3.12 and verifies the audit chain of the committed seed DB (`python -m srotaai.audit srotaai_seed.db`).

---

## Security notes

- **SSRF guard.** Sources take user-supplied URLs that the server fetches. `srotaai/fetch.py` rejects non-http(s) schemes and any host that resolves to a private, loopback, link-local or cloud-metadata address, and re-checks every redirect hop. Set `SROTAAI_ALLOW_PRIVATE_URLS=1` for local development against internal hosts.
- **The dashboard has no authentication.** Anyone who can reach it can create, run or delete projects. Treat the public demo as read-mostly and do not point it at real patient data.

---

## End-to-end demo (CLI)

```bash
# 1. Ingest into a fresh DB (idempotent — second run inserts 0)
python -m srotaai.runner projects/pv-india-otc.yaml --db srotaai_smoke.db
python -m srotaai.runner projects/pv-india-otc.yaml --db srotaai_smoke.db   # 0 new

# 2. Compute signals
python -m srotaai.signals pv-india-otc --db srotaai_smoke.db --min-n 2

# 3. Verify audit chain
python -m srotaai.audit srotaai_smoke.db --tail 10

# 4. PII validation set (Faker)
python -m srotaai.pii eval | python -c "import sys,json; print(json.loads(sys.stdin.read())['recall_by_type'])"
```

---

## Configuring a new data source (no code required)

SrotaAI ships with these connectors out of the box: `openfda`, `reddit`, `rss`, `html_stealth` (works with **any URL** via CSS selectors), and `whatsapp` (Meta Cloud webhook, fixture-driven).

To onboard a new source, add a block to your project YAML — no Python edits, no redeploy. For example, to start tracking 1mg paracetamol reviews:

```yaml
sources:
  - name: 1mg-paracetamol-reviews
    connector: html_stealth
    enabled: true
    params:
      url: https://www.1mg.com/drugs/paracetamol-501-reviews
      review_selector: ".ReviewItem__review"
    latency: daily
```

Restart the server and records flow through the same ingestion → NER → PRR → audit pipeline.

### Optional learned ADE models

The repository ships training code for a supervised ADE classifier and CRF
entity tagger. Relation assertion remains a rules-based fallback until
drug–event relations have human labels. Install the lightweight dependencies
with `pip install scikit-learn scikit-learn-crfsuite joblib`, follow
[`srotaai/ml/README.md`](srotaai/ml/README.md), and prepare licensed,
human-annotated data. Ingestion stores classifier
probability, label, and model version when a trained classifier artifact is
present; without one, the ML fields remain empty. The optional BioBERT trainer
requires the heavyweight PyTorch/Transformers stack described in
`requirements-ml.txt`.

The first local benchmark and its caveats are recorded in
[`srotaai/ml/experiment_2026-11-15.md`](srotaai/ml/experiment_2026-11-15.md).
For new independent gold data and drug–event relation annotations, follow
[`srotaai/ml/annotation/README.md`](srotaai/ml/annotation/README.md).

---

## Notes for judges

- The committed seed DB holds **real** records only (openFDA/FAERS + Reddit); the synthetic demo connector is not used in it.
- Audit chain serializes via `BEGIN IMMEDIATE` so concurrent writers can't fork the chain.
- HTML responses send `Cache-Control: no-store`; CSS is cache-busted with a build-id; use Chrome / Edge incognito for the cleanest demo (VS Code Simple Browser caches aggressively).

# Prerequisites

**TokenYield measures waste in an LLM pipeline.** In pre-alpha, the target pipeline lives in another repo — **Verbiage** (TrueAI). This page explains where to get Verbiage, why you need it, and how to wire the two repos together before your first measure run.

Companion docs once setup is done:

- **[measure-runbook.md](measure-runbook.md)** — baseline, trials, and driving `ether_tokens` toward zero
- **[experiment-log.md](experiment-log.md)** — blank worksheets for a campaign
- **[results.md](results.md)** — auto-appended after each measure run

---

## In one sentence

Clone **Verbiage**, start its **eval database**, install **TokenYield** into Verbiage’s Python environment, set **`VERBIAGE_ROOT`**, then run `python -m tokenyield.measure`.

---

## Why Verbiage?

TokenYield is a **thermometer**. Verbiage is the **system under test**.

| Piece | Repo | Role |
|-------|------|------|
| Retrieval, prompts, LLM calls | **Verbiage** | The RAG app you improve |
| Gold questions + synthetic reports | **Verbiage** (`tests/eval/`, `app/demo_corpus/`) | Repeatable questions and corpus |
| Faithfulness gate (NLI) | **Verbiage** (`tests/eval/judges.py`) | “Quality still held?” check |
| Ether math + ablation loop | **TokenYield** | “How many tokens were removable at that quality?” |
| Run artifacts + docs | **TokenYield** (`runs/`, `docs/results.md`) | Before/after numbers |

TokenYield does **not** ship its own test corpus or quality judge yet. It wraps Verbiage’s existing eval harness so you get a real **`ether_tokens`** number on a real pipeline — without merging the two repos.

**Coming Soon:** TokenYield will expose a project-agnostic API. **`VERBIAGE_ROOT`** is temporary lab wiring for dogfooding.

---

## What you need on your machine

| Requirement | Why |
|-------------|-----|
| **Git** | Clone both repos |
| **Python 3.10+** | Both projects |
| **Docker** (running) | Verbiage’s eval database (`make eval-up` → Postgres on port **5433**) |
| **LLM API key** | Measure runs use real LLM + embedding calls. Verbiage uses xAI's Grok (`XAI_API_KEY`) when set, otherwise OpenAI (`OPENAI_API_KEY`) |

Ollama works for Verbiage’s own `make eval`, but TokenYield can’t count tokens for a local model: the measure stops with exit code `2` if no remote LLM key is set.

---

## Setup (first time)

Pick two sibling folders — names are yours, paths must be consistent in the commands:

```
projects/
  verbiage/      ← system under test
  tokenyield/    ← measurement harness
```

### Step 1 — Clone Verbiage

```bash
cd ~/projects   # or wherever you keep code
git clone https://github.com/systems-engineering-projects/rag-document-analysis-backend.git verbiage
cd verbiage
```

[rag-document-analysis-backend](https://github.com/systems-engineering-projects/rag-document-analysis-backend) is the public version of Verbiage (TrueAI). Cloning it into a folder named `verbiage` keeps the paths on this page, and `VERBIAGE_ROOT`, the same.

**What you get:** a FastAPI RAG app plus a frozen **faithfulness eval suite** (gold questions, synthetic storm-report corpus, NLI judge).

**Verbiage’s own docs** (app setup, `make eval`, testing): see `setup.md` and `setup_and_testing.md` inside that repo. You only need the eval stack for TokenYield — not a full production deploy.

### Step 2 — Python virtualenv + dependencies

```bash
cd ~/projects/verbiage
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

If `pip install` fails with “externally managed environment”, you must use a venv (as above) — do not install into system Python.

### Step 3 — OpenAI API key

```bash
cp .env.example .env
```

Edit `.env` and set:

```bash
OPENAI_API_KEY=sk-...your-key...
```

TokenYield’s adapter loads this file when `VERBIAGE_ROOT` points here. You do **not** need a production `DATABASE_URL` for measure runs — the eval DB (next step) is separate.

### Step 4 — Clone TokenYield (if you don’t have it yet)

```bash
cd ~/projects
git clone https://github.com/systems-engineering-projects/tokenyield.git
```

### Step 5 — Install TokenYield into Verbiage’s venv

Use **Verbiage’s** venv so shared deps (`sentence-transformers`, `psycopg2`, etc.) resolve:

```bash
~/projects/verbiage/.venv/bin/pip install -e ~/projects/tokenyield
```

**Success check:**

```bash
~/projects/verbiage/.venv/bin/python -c "import tokenyield; print(tokenyield.__version__)"
```

You should see a version string (e.g. `0.0.2`).

### Step 6 — Start the eval database (Docker)

```bash
cd ~/projects/verbiage
make eval-up
```

**What this does:** starts a **throwaway** Postgres + pgvector container on **localhost:5433** (`verbiage_eval`). Data is ephemeral — safe for experiments.

**Success check:**

```bash
docker ps --filter name=verbiage_eval_db
```

You should see `verbiage_eval_db` running.

When you are done for the day:

```bash
cd ~/projects/verbiage && make eval-down
```

### Step 7 — Set `VERBIAGE_ROOT`

Every measure run needs the absolute path to your Verbiage checkout:

```bash
export VERBIAGE_ROOT=~/projects/verbiage
```

Or pass `--verbiage-root` on the CLI. TokenYield uses this to:

1. Put Verbiage on `sys.path` and import `app.*`
2. Load Verbiage’s `.env` (including `OPENAI_API_KEY`)
3. Run the gold set from `tests/eval/gold_questions.yaml`
4. Seed/query the eval DB on `:5433`

### Step 8 — Smoke measure (one question)

```bash
export VERBIAGE_ROOT=~/projects/verbiage
"$VERBIAGE_ROOT/.venv/bin/python" -m tokenyield.measure --limit 1
```

**What to expect:**

- Exit code **`0`** — gate passed for that question
- Exit code **`1`** — quality gate failed or a question errored (inspect `gate failures` and `errors` in stdout; error messages are in the JSON report)
- Exit code **`2`** — `VERBIAGE_ROOT` missing or invalid
- A JSON report under `tokenyield/runs/`
- A new row in `tokenyield/docs/results.md` (unless you pass `--no-docs`)

Stdout ends with a summary block including `ether_tokens`, costs, and `report:` path.

---

## Quick reference (every session)

```bash
# 1. Eval DB up (Verbiage repo)
cd "$VERBIAGE_ROOT" && make eval-up

# 2. Measure (TokenYield — use Verbiage's Python)
export VERBIAGE_ROOT=/path/to/verbiage
"$VERBIAGE_ROOT/.venv/bin/python" -m tokenyield.measure --limit 1   # smoke
"$VERBIAGE_ROOT/.venv/bin/python" -m tokenyield.measure --change "baseline"  # full suite

# 3. Tear down when finished
cd "$VERBIAGE_ROOT" && make eval-down
```

Full baseline + improvement loop → **[measure-runbook.md](measure-runbook.md)**.

---

## Troubleshooting

| Problem | Likely fix |
|---------|------------|
| `error: set VERBIAGE_ROOT or pass --verbiage-root` | `export VERBIAGE_ROOT=/full/path/to/verbiage` |
| `verbiage root not found` | Path wrong or repo not cloned |
| Docker / `make eval-up` fails | Start Docker Desktop; check nothing else uses port 5433 |
| `connection refused` on 5433 | Run `make eval-up` in Verbiage before measuring |
| LLM auth errors | Check `XAI_API_KEY` or `OPENAI_API_KEY` in Verbiage `.env` |
| Exit code `2` with `No price for model` | Add the model to the price table in `tokenyield/usage.py` |
| Exit code `2` with `Verbiage no longer has …` | Verbiage changed; the adapter in `tokenyield/adapters/verbiage.py` needs updating |
| Results look like an old version of the code | Check which tokenyield Verbiage’s Python imports: `"$VERBIAGE_ROOT"/.venv/bin/python -c "import tokenyield; print(tokenyield.__file__)"` |
| `ModuleNotFoundError` for eval deps | Install TokenYield with **Verbiage’s** `.venv/bin/pip`, not system pip |
| Measure is slow / costly | Use `--limit 1` or `--question-id <id>` while debugging |

---

## Synthetic data only

The eval corpus uses **fake** addresses (e.g. “100 Harbor Example Road, Sampletown”) — not real client reports. TokenYield measure runs only touch that frozen synthetic set in the eval database.

---

## Feedback

Pre-alpha — these steps mirror my local dogfood setup; I haven’t recently run a full fresh-machine walkthrough, so gaps are possible.

If something doesn’t match your environment (Docker, Python, paths), please [open an issue](https://github.com/systems-engineering-projects/tokenyield/issues) or send feedback. That’s especially helpful on a clean clone.

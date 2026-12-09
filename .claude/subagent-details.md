# Subagent details: tokenyield

Project facts for the `test-writer` and `code-reviewer` subagents. `CLAUDE.md` has the full project guide; if the two disagree, follow `CLAUDE.md` and report the difference.

## Testing

- Framework: pytest. Tests are in `tests/`, named `test_<area>.py`.
- Run everything: `.venv/bin/python -m pytest -q`. If `.venv` is missing, use `python3 -m pytest -q`. Don't install anything.
- Run one file: `.venv/bin/python -m pytest tests/test_ether.py -q`. Run one test: add `-k <name>`.
- Tests must run without Verbiage, OpenAI, Docker or a network.
- Use plain test functions with `-> None` and type hints, `from __future__ import annotations`, and a one-line module docstring. Use `pytest.mark.parametrize` for the same check on several inputs.
- For the ablation loop, reuse the in-memory fakes in `tests/test_harness.py` (`FakePipeline`, `FakeGate`). For anything that writes files, use `tmp_path`, so tests never write to `runs/` or `docs/results.md`.
- To test the CLI, call `measure.main([...])` with the adapter's `setup_verbiage` and `run_suite` monkeypatched.

## Review

- Check every rule in the "Conventions" and "Code Review Rules" sections of `CLAUDE.md`.
- Metric integrity: flag any change to `ether.py`, the quality gate or the price table that would make new numbers not comparable with the committed `runs/*.json` and `docs/results.md`.
- Edge cases that matter here: empty chunk lists, zero tokens, missing usage fields, and skipped or errored questions.
- Report every public signature change, even an intended one, and list the callers it affects.

## Never run

These spend OpenAI money or need live services:

- `python -m tokenyield`, `python -m tokenyield.measure` or `tokenyield-measure`, with any flags
- `bash reference/check_step1.sh --live`
- `make eval-up` or `make eval-down` in the Verbiage checkout

Never open Verbiage's `.env`.

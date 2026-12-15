# How this repo uses Claude Code

This folder holds the Claude Code setup that tokenyield is built with. The idea is to put guardrails in code wherever a rule matters, and keep the always-loaded instructions short.

## The workflow

```
plan (plan mode) ──► approve ──► test-writer subagent ──► failing tests committed
                                                                   │
   PR ◄── fix agreed findings ◄── code-reviewer subagent ◄── implement until green
```

1. **Plan.** Every feature starts as a plan file that lists the files it will change under `## Files`. `check-scope.py --from-plan` records that list for the branch.
2. **Tests first.** The `test-writer` subagent sees only the plan, so its tests describe what the code *should* do, not what it happens to do. The tests are committed while they still fail, with the trailer `Approved-Tests: yes`.
3. **Implement** until the tests pass, without editing them.
4. **Review.** The read-only `code-reviewer` subagent checks the diff against the plan and the project rules, and fills in the plan's Tests table.
5. **PR.** CI runs pytest and checks that the approved tests haven't changed. A Claude review action comments on the PR. A person merges.

Every pause for approval opens with a five-line "approval card" (see `CLAUDE.md`), so the reviewer reads details only where something is flagged.

## What's here

| Path | What it is | Advisory or enforced |
|---|---|---|
| `../CLAUDE.md` | Project facts loaded into every turn: commands, layout, conventions, workflow. Kept under 200 lines. | Advisory |
| `subagent-details.md` | Test conventions, review rules and the "never run" list. Only the subagents read it, so it costs nothing on ordinary turns. | Advisory |
| `agents/test-writer.md` | Writes failing tests from an approved plan. Its file edits are limited by `hooks/tests_only.py`, but it keeps Bash to run tests. | Partly enforced (see Known limits) |
| `agents/code-reviewer.md` | Reviews the diff and reports findings. Its tools have no Edit or Write. | Tool list enforced |
| `settings.json` | Deny rules for secret files, a narrow allow rule for pytest, and hook registration. | Enforced |
| `hooks/guard_bash.py` | `PreToolUse` on Bash: blocks commands that touch secret files, recursive deletes, `git clean -f`, force-pushes, and commands that mention both `gh` and the `tests-change-approved` label. | Enforced, best effort (see Known limits) |
| `hooks/check-scope.py` | Fills the approval card's `Files:` line. As a `PreToolUse` hook, it blocks `gh pr create` when the branch touches files the plan didn't list. | Enforced |
| `hooks/require_tests.py` | `Stop` hook: Claude can't finish while Python source changed and no test did. The only way out is a visible `No test needed: <reason>`. | Enforced |
| `hooks/tests_only.py` | Runs only inside the test-writer (registered in its frontmatter): blocks Edit, Write, MultiEdit and NotebookEdit outside the project's test files and the plan. Paths are judged relative to the project folder, and `..` escapes are blocked. | Enforced |
| `../.github/workflows/approved-tests.yml` | A CI check, not a hook: fails a PR when a file from an `Approved-Tests: yes` commit has changed since. A person can allow it with the `tests-change-approved` label. It runs the base branch's copy of `../.github/scripts/check_approved_tests.py`. | Enforced once `main` requires the check |
| `expected-files/` | Per-branch file lists from plans. Gitignored. | — |

Every hook has unit tests in `../tests/` (`test_guard_bash.py`, `test_check_scope.py`, `test_require_tests_hook.py`, `test_tests_only_hook.py`), and those tests run in CI.

## Design choices

- **Hooks for rules, prose for guidance.** A sentence in `CLAUDE.md` is a request. A hook that exits 2 is a rule, and a hook's deny holds in every permission mode. So each rule that matters has a hook behind it.
- **A hook can't start a subagent.** So the test-first workflow uses three layers: the instruction in `CLAUDE.md` (advisory), the approval card stops (where a person checks), and the `require_tests` Stop hook (the enforced backstop).
- **Hooks fail open on bad input.** Malformed JSON, no git repo, or no main branch lets the action through, so a broken hook never stops normal work. Each one blocks only on the condition it was written for.
- **Known limits.** `tests_only.py` checks the file-edit tools, not files written through Bash. `require_tests.py` checks that *a* test changed, not that it's a good test. The test-writer's plan table and the code-reviewer cover that. The `approved-tests` check only warns when the trailer is missing, can't see a test commit that was amended before its first push, and doesn't cover files outside the marked commit, such as `conftest.py`. Its label stays on after later pushes, so remove it if more work follows. `guard_bash.py` matches the text of a command, so a script or disguised text can get past it, and a harmless command that only mentions a blocked one is stopped.
- **Rebase, don't merge `main`.** If `main` changes a file that the PR's marked commit also covers, merging `main` into the PR branch makes `approved-tests` fail, because the file no longer matches the approved version. Rebase the branch instead, or review the change and add the label.
- **Project agents override personal ones.** Because these agents are committed, anyone who clones the repo gets the same workflow, and these copies win over same-named agents in `~/.claude/agents/`.
- **Live runs cost money.** The "never run" list in `subagent-details.md` keeps the subagents away from `tokenyield.measure`, which calls a paid LLM API. CI never runs it either.

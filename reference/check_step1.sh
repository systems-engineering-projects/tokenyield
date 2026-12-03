#!/usr/bin/env bash
# tokenyield step-1 checks. Save as scripts/check_step1.sh in the tokenyield repo.
# Usage:
#   scripts/check_step1.sh            # fast checks (no Verbiage needed)
#   scripts/check_step1.sh --live     # also run a real Verbiage measure (needs VERBIAGE_ROOT + make eval-up)
set -uo pipefail
cd "$(dirname "$0")/.."

pass=0; fail=0
ok()  { echo "PASS  $1"; pass=$((pass+1)); }
bad() { echo "FAIL  $1"; fail=$((fail+1)); }

echo "== 1. Unit tests =="
if python -m pytest -q; then ok "pytest"; else bad "pytest"; fi

echo "== 2. Harness is Verbiage-free =="
if python -c "import tokenyield.harness, tokenyield.types" 2>/dev/null; then
  ok "harness + types import without Verbiage"
else
  bad "harness/types import failed"
fi
if rg -n "app\.|sys\.path|VERBIAGE" tokenyield/harness.py tokenyield/types.py; then
  bad "Verbiage references found in harness/types (listed above)"
else
  ok "no app./sys.path/VERBIAGE in harness/types"
fi
if git diff --quiet main -- tokenyield/ether.py 2>/dev/null; then
  ok "ether.py unchanged vs main"
else
  bad "ether.py differs from main (review: git diff main -- tokenyield/ether.py)"
fi
if rg -n "MYDEBUG" tokenyield/; then bad "MYDEBUG prints still present"; else ok "no MYDEBUG prints"; fi

if [[ "${1:-}" == "--live" ]]; then
  echo "== 3. Live Verbiage run =="
  : "${VERBIAGE_ROOT:?set VERBIAGE_ROOT first (and run make eval-up in Verbiage)}"
  prev=$(ls -t runs/*.json 2>/dev/null | head -1)
  if python -m tokenyield.measure; then ok "measure ran"; else bad "measure exited non-zero"; fi
  new=$(ls -t runs/*.json 2>/dev/null | head -1)
  if [[ -n "$prev" && -n "$new" && "$prev" != "$new" ]]; then
    python - "$prev" "$new" <<'PY'
import json, sys
def load(p):
    d = json.load(open(p))
    s = d.get("summary", d)
    return d, s
(pd, ps), (nd, ns) = load(sys.argv[1]), load(sys.argv[2])
def g(s, k): return s.get(k)
print(f"previous: {sys.argv[1]}  ether_tokens={g(ps,'ether_tokens')}")
print(f"new:      {sys.argv[2]}  ether_tokens={g(ns,'ether_tokens')}")
print(f"gate_name in new report: {nd.get('gate_name') or ns.get('gate_name') or 'MISSING'}")
print("Expect ether in the earlier ~19.8k-22.5k range; small run-to-run drift is normal.")
PY
  else
    echo "NOTE  couldn't find a new runs/*.json to compare; check where measure wrote its output"
  fi
fi

echo
echo "Result: $pass passed, $fail failed"
[[ $fail -eq 0 ]]

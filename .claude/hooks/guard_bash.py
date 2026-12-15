#!/usr/bin/env python3
import json, re, sys

data = json.load(sys.stdin)
cmd = data.get("tool_input", {}).get("command", "")

BLOCK = [
    r"\.env\b", r"\.pem\b",                 # secrets
    r"\brm\s+-[a-zA-Z]*[rR]",               # rm -r, -rf, -fr
    r"git\s+clean\s+-[a-zA-Z]*f",
    r"git\s+push\b.*--force",
    r"\bgh\b.*tests-change-approved",       # only a person may approve test changes
]
for pat in BLOCK:
    if re.search(pat, cmd):
        print(f"Blocked by project policy (matched {pat}). Ask the user.", file=sys.stderr)
        sys.exit(2)
sys.exit(0)
#!/usr/bin/env python3
import json, re, sys

data = json.load(sys.stdin)
cmd = data.get("tool_input", {}).get("command", "")

# "git push" and its arguments, up to the next command. A backslash-newline
# continues the same command.
PUSH_ARGS = r"git\s+push\b(?:\\\n|[^;&|\n])*"

BLOCK = [
    r"\.env\b", r"\.pem\b",                 # secrets
    r"\brm\s+-[a-zA-Z]*[rR]",               # rm -r, -rf, -fr
    r"git\s+clean\s+-[a-zA-Z]*f",
    r"git\s+push\b.*--force",
    PUSH_ARGS + r"\s['\"]?-[a-zA-Z]*f",     # git push -f, -uf
    PUSH_ARGS + r"\s['\"]?\+",              # git push origin +branch
    # Only a person may approve test changes. (?s) lets .* cross lines.
    r"(?s)\bgh\b.*tests-change-approved|tests-change-approved.*\bgh\b",
]
for pat in BLOCK:
    if re.search(pat, cmd):
        print(f"Blocked by project policy (matched {pat}). Ask the user.", file=sys.stderr)
        sys.exit(2)
sys.exit(0)
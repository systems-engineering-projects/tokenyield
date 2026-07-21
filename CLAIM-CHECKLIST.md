# Claiming the tokenyield name — do this today

## 0. Confirm both are actually free (2 min)
- [ ] Open `https://pypi.org/project/tokenyield/` — you want a **404** (not taken).
- [ ] Open `https://github.com/tokenyield` — on GitHub's "create organization" page, check the name `tokenyield` is available. (Or accept `github.com/rclarke009/tokenyield` under your user.)
- [ ] Optional: check the domain (tokenyield.com / .dev) if you want it.

## 1. GitHub (5 min)
Two options:
- **Simple:** create a repo `tokenyield` under your username → `github.com/rclarke009/tokenyield`. The repo name only needs to be unique to *you*, so this is always available.
- **Product-branded (recommended):** create a free **Organization** named `tokenyield`, then a repo inside it → `github.com/tokenyield/tokenyield`. Org names are globally unique and first-come, so grab it now if you want it.
- [ ] Push this starter scaffold (README, pyproject.toml, tokenyield/__init__.py) as the first commit.

## 2. PyPI (10 min) — reserve by publishing the stub
There's no "reserve without uploading" — you claim the name by publishing v0.0.1.
- [ ] Create an account at `pypi.org`, enable 2FA.
- [ ] From the repo folder:
  ```bash
  pip install build twine
  python -m build
  python -m twine upload dist/*
  ```
  (twine will prompt for an API token — create one in PyPI account settings.)
- [ ] Confirm `https://pypi.org/project/tokenyield/` now shows your stub. Name locked.

## 3. Optional but smart
- [ ] Grab the same handle on X and the domain if free, so your build-in-public posts and future site line up.
- [ ] Do NOT nest this inside the Verbiage/TrueAI repo — it's its own repo. TrueAI is only the *test subject* you point it at later.

## Notes
- Publishing a 0.0.1 stub is normal and accepted for name-holding; just mark it `Development Status :: 2 - Pre-Alpha` (already set in pyproject.toml).
- Import name and package name are both `tokenyield` here, which keeps things simple.

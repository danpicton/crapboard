# Repository Guidelines

## Project Structure & Module Organization

This repository currently contains no application source, tests, assets, or project manifest. The `.git`, `.agents`, `.codex`, and `.aws` directories are empty placeholders; they do not define a project layout. When adding the first application, document its entry point and keep source, tests, and assets in clearly named directories. Put tests beside the code they cover or in a dedicated `tests/` directory, and use that choice consistently.

## Build, Test, and Development Commands

The entry point is `taskboards/web.py`; application operations live in `taskboards/service.py`, and tests live in `tests/`. Run these commands from the repository root:

- `python3 -m taskboards.web --data-dir /path/to/data` starts the local browser service at `http://127.0.0.1:8000`. Set `TASKBOARDS_DATA_DIR` instead of passing the flag if preferred. The data directory should be outside the source checkout.
- `python3 -m unittest discover -s tests -v` runs the integration and HTTP adapter checks.
- `python3 tools/style.py format` formats Python whitespace and final newlines.
- `python3 tools/style.py lint` checks formatting, Python syntax, and 110-character lines.

## Coding Style & Naming Conventions

Use Python 3.11 or later and four-space indentation. The dependency-free formatter and linter are configured in `pyproject.toml`; use descriptive names that match the surrounding code.

## Testing Guidelines

There is no test framework or coverage threshold yet. Add focused tests for new behavior and bug fixes as the project takes shape. Name tests after the behavior they verify, and document the test command and any coverage requirement when the tooling is introduced.

## Commit & Pull Request Guidelines

There is no accessible Git history from which to infer a commit convention. Until one is established, use short, imperative commit subjects such as `Add project scaffold`. Pull requests should explain the change, how it was verified, and any relevant issue. Include screenshots for visible interface changes.

## Agent skills

### Issue tracker

Issues and specs live under `.scratch/<feature>/`. See `docs/agents/issue-tracker.md`.

### Triage labels

Use the five default triage roles. See `docs/agents/triage-labels.md`.

### Domain docs

Use a single root glossary and root ADR directory. See `docs/agents/domain.md`.

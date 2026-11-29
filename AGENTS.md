# Repository Guidelines

## Project Structure & Module Organization

The local Python service lives in `crapboard/`. `crapboard/web.py` is the browser entry point, `crapboard/mcp.py` is the MCP entry point, and `crapboard/service.py` owns board and task operations. Tests live in `tests/`; formatting tools live in `tools/`. Keep personal Markdown data in a separate directory outside the checkout.

## Public repository and images

Keep personal board data, machine-specific configuration, and credentials out of Git and container build contexts. Use synthetic data in tests and examples.

## Build, Test, and Development Commands

The entry point is `crapboard/web.py`; application operations live in `crapboard/service.py`, and tests live in `tests/`. Run these commands from the repository root:

- `uv sync` creates the project environment from `uv.lock`.
- `uv run python -m crapboard.web --data-dir /path/to/data` starts the local browser service at `http://127.0.0.1:8000`. Set `CRAPBOARD_DATA_DIR` instead of passing the flag if preferred. The data directory should be outside the source checkout.
- `uv run python -m crapboard.mcp --data-dir /path/to/data` starts the stdio MCP server. See `README.md` for Codex configuration.
- `uv run python -m unittest discover -s tests -v` runs the service integration, browser, and MCP adapter checks.
- `uv run python tools/style.py format` formats Python whitespace and final newlines.
- `uv run python tools/style.py lint` checks formatting, Python syntax, and 110-character lines.

## Coding Style & Naming Conventions

Use Python 3.11 or later and four-space indentation. The dependency-free formatter and linter are configured in `pyproject.toml`; use descriptive names that match the surrounding code.

## Testing Guidelines

Tests use Python's `unittest`; there is no coverage threshold. Add focused tests for new behavior and bug fixes at the public service, browser, or MCP boundary. Name tests after the behavior they verify.

## Commit & Pull Request Guidelines

Use short, imperative commit subjects such as `Add project scaffold`. Pull requests should explain the change, how it was verified, and any relevant issue. Include screenshots for visible interface changes.

## Agent skills

### Issue tracker

Issues and specs live under `.scratch/<feature>/`. See `docs/agents/issue-tracker.md`.

### Triage labels

Use the five default triage roles. See `docs/agents/triage-labels.md`.

### Domain docs

Use a single root glossary and root ADR directory. See `docs/agents/domain.md`.

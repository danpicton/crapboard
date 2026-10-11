# Repository Guidelines

## Project Structure & Module Organization

This repository currently contains no application source, tests, assets, or project manifest. The `.git`, `.agents`, `.codex`, and `.aws` directories are empty placeholders; they do not define a project layout. When adding the first application, document its entry point and keep source, tests, and assets in clearly named directories. Put tests beside the code they cover or in a dedicated `tests/` directory, and use that choice consistently.

## Build, Test, and Development Commands

No build, test, lint, or local run commands are configured yet. Add a project manifest or build file with the first implementation, then list the exact commands here. Prefer commands that work from the repository root, and describe what each does. For example, a future `npm test` entry should specify the test suite it runs; do not assume that command works until a `package.json` defines it.

## Coding Style & Naming Conventions

No language or formatter is established. Follow the conventions of the language and framework selected for the first implementation. Add formatter and linter configuration to the repository, run both before submitting changes, and record their commands above. Use descriptive names that match the surrounding code; keep filenames and test names consistent within each module.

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

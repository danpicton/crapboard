# Issue tracker: Local Markdown

Issues and specs for this repo live as Markdown files in `.scratch/`.

## Conventions

- Use one directory per feature: `.scratch/<feature-slug>/`.
- Put the spec at `.scratch/<feature-slug>/spec.md`.
- Put each implementation issue in `.scratch/<feature-slug>/issues/<NN>-<slug>.md`, numbered from `01`.
- Record triage state in a `Status:` line near the top, using `triage-labels.md`.
- Append discussion under a `## Comments` heading.

## Skill operations

To publish an issue or spec, create its file under the feature directory. To fetch a ticket, read the referenced file.

For `/wayfinder`, use `.scratch/<effort>/map.md` as the map and one numbered file per child ticket in `issues/`. Each child has a `Type:` (`research`, `prototype`, `grilling`, or `task`) and a `Status:` (`open`, `claimed`, or `resolved`). Record dependencies as `Blocked by: NN, NN`. Claim the first open, unblocked, unclaimed ticket by number by setting `Status: claimed` before work. On resolution, add an `## Answer`, set `Status: resolved`, and add a short decision pointer to the map.

# Home server readiness

Status: needs-triage

## Problem Statement

crapboard is meant to run on the owner's home server as a long-lived organiser shared by the owner (browser), self-hosted personal assistant agents, and coding agents. An audit found gaps that will bite under that use: reads slow sharply as records accumulate, one bad Markdown file stops every reader, long browser notes cannot be saved, agents on other hosts cannot reach the MCP server, there is no record of which writer made a change, and there are a few hardening and operability gaps.

## Solution

Fix the issues in `issues/`, each independently. Issues marked `needs-triage` involve a design decision for the owner before an agent can pick them up.

## Audit findings

Measured on synthetic data (five boards, tasks spread evenly):

| Tasks | `what_next` | Task detail page |
| --- | --- | --- |
| 100 | 0.15s | – |
| 300 | 1.2s | – |
| 600 | 4.7s | 5.6s |

Archived records are never removed, so record counts only grow.

## Acceptance Criteria

- Every issue in `issues/` is resolved or marked `wontfix`.
- Existing tests, lint, and the container smoke test continue to pass.

## Out of Scope

- Public internet exposure and separate user accounts.
- Multi-architecture container images, unless the home server needs one.

## Relation to earlier specs

Extends `.scratch/crapboard/spec.md` and `.scratch/network-access/spec.md`. Issue 08 revisits the network-access exclusion of a remotely accessible MCP server.

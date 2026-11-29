# 03: Coordinate concurrent writers

**What to build:** Make stale-version checks and record writes atomic across the web and local MCP processes while preserving Markdown authority and the rebuildable index.

**Blocked by:** None.

**Status:** ready-for-agent

- [x] Competing browser and MCP writes cannot both pass a stale-version check against the same record.
- [x] Direct Markdown edits remain visible and stale writes are rejected.
- [x] The service's bulk preview and commit behavior remains atomic and rejects stale previews.
- [x] A focused multi-process test verifies the conflict outcome and preserved Markdown.

## Comments

- Added cross-process service coordination and a two-process stale-save test. Existing direct-edit and bulk-preview tests still pass.

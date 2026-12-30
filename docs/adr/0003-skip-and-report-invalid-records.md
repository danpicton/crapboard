# Skip and report invalid records

Because the owner and sync tools can edit Markdown records directly, an invalid board or task file is an expected state rather than a fatal error. crapboard leaves out the invalid record and any task whose board, parent, or dependency relies on it, keeps everything else usable, and reports each file with a reason in the browser and through MCP. It never repairs, overwrites, or deletes an invalid file; the owner repairs it, and it returns on the next request.

Failing every read was rejected because one half-written file would stop the browser and every agent. Showing partly valid records was rejected because callers could then act on, or save over, data that cannot be trusted.

The cost is that results can be incomplete, so new views and tools must not present them as complete without a route to the list of invalid records. Changes that depend on a whole task tree, such as marking a parent Done or moving it, are refused while a known subtask is invalid. A file too damaged to show its parent cannot be checked this way.

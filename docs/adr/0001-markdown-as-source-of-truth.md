# Markdown as the source of truth

Board and task Markdown files in a configurable data directory are the authoritative records, including their metadata; SQLite is a rebuildable index. This lets the owner edit and keep the data independently of the web app, at the cost of file validation, reindexing, and conflict detection when edits also happen through the app.

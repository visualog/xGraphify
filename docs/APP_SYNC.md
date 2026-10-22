# Supported app metadata polling

This connector uses a Codex **thread heartbeat** to call the supported
`list_projects`, `list_threads(limit=50)` and `collaboration.list_agents` tools.
The Python intake cannot invoke those app tools itself. It has no credentials,
private database reader, process tap or app execution endpoint. There is no
additional CLI model session, source hook or global configuration change.

The heartbeat runs every five minutes while the app scheduler is available.
It sends only thread identity, source kind, host, project binding, title and
reported status, plus actual agent identities/statuses returned by `list_agents`
for the current chat tree. It discards summaries, messages, tool outputs,
credentials and environment values before writing. Project paths are used only
to match an existing registered root; they are not retained in the snapshot.
Missing semantic roles stay null. A PID or an MCP producer is never an agent.
The heartbeat wakes its own chat. That observer chat and its root agent are
marked as collector self-observations, excluded from user-work progress counts,
and displayed as unknown for user work. Their reported runtime status remains
available as metadata; a monitor waking itself is not evidence of user progress.

`integration/sync_app_metadata.py` reads this bounded metadata from stdin and
atomically replaces a dedicated snapshot:

```sh
.venv/bin/python -I -B integration/sync_app_metadata.py \
  --source-root /path/to/hub --output /path/to/separate-runtime/app-snapshot.json
```

Pass that output using the dashboard's existing `--app-snapshot` flag. The UI
reads it every 1.5 seconds without reloading the page. It shows state differences
between actual observations, with both observation times. These are not exact
event transition timestamps. Repeated polls do not duplicate a difference;
out-of-order polls are refused. A missing row is outside this response and is
never silently marked completed. The last 500 differences are retained locally.

Observations expire after 420 seconds; delayed or failed collection makes both
chat and agent statuses unknown. The dashboard's own server timestamp does not
extend that lifetime. A failed heartbeat must not replace the snapshot with an
empty or freshly stamped success. No continuous collector runs when the app
cannot schedule the heartbeat. Each heartbeat uses the account's normal model
and tool usage.

## Explicit coverage limits

- `list_threads` currently returns all pinned chats and at most 50 recent
  unpinned chats. It has no pagination parameter. This is **not all app chats**.
- `list_agents` returns the current chat's live agent tree. It is **not an
  inventory of agents in other chats**. Do not start agents merely to populate
  the display.
- Archived chats, task turns, command/file/test events and semantic roles are
  not automatically collected by this route.
- Input metadata is reported by the supported tool caller. The intake validates
  its shape and scope, not a cryptographic proof of its origin or completeness.
- App-server is a separate public protocol. A separately started server cannot
  report another Desktop process's live state. An existing stdio-only Desktop
  process is not an attachable shared listener. Do not change its settings,
  restart it, read its private database or take over its pipes to fill that gap.

Create or update the heartbeat with the app's automation tool. Keep unchanged
and successful runs quiet; report a repeated failure that requires user action.
Do not emit a new chat or send prompts to unrelated chats. Validate actual
scheduled execution separately from synthetic intake tests and manual seed
snapshots. Disabling the heartbeat stops collection; stale state becomes unknown.

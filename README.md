# roblox-studio-adapter

A Python layer over the [Roblox Studio MCP server](https://create.roblox.com/docs/studio/mcp), the one that ships inside Studio. It lets an external agent plan, edit, playtest, and iterate against the Studio window that is already open, with fewer raw MCP calls and with handling for the ways that server actually fails.

You can use it two ways:

- **As a library.** `RobloxStudio.connect()` from Python.
- **As an MCP server.** `python -m roblox_studio_adapter mcp` gives any MCP host (Claude Code, Cursor, another agent) higher-level tools than Studio's raw ones: playtests that return evidence, chunked instance creation, script writes that stop play first, screenshots as images, and Rojo sync.

It launches Studio's own `mcp.bat` over stdio. Other MCP clients can stay connected at the same time. It is not an autonomous agent, not [Roblox's assistant plugin](https://github.com/Roblox/roblox-studio-agent-plugin), and not a third-party Studio plugin. It is not affiliated with Roblox Corporation.

```python
from roblox_studio_adapter import RobloxStudio

with RobloxStudio.connect() as agent:
    page = agent.datamodel.tree("Workspace", max_depth=2)
    print(page.note, len(page.nodes))
```

## Requirements

- Windows. The launcher is `%LOCALAPPDATA%\Roblox\mcp.bat`.
- Python 3.11 or newer. Standard library only.
- Roblox Studio open on the place you mean to work in.
- In Studio: Assistant → **…** → **Manage MCP Servers** → **Enable Studio as MCP server**.
- Optional: [Rojo](https://rojo.space) on `PATH`, for `rojo_sync`.

## Setup

```powershell
git clone https://github.com/digitizables/roblox-studio-adapter.git
cd roblox-studio-adapter
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
roblox-studio-adapter doctor
```

Without installing, from the repository root:

```powershell
$env:PYTHONPATH = "src"
python -m roblox_studio_adapter doctor
```

Commands:

| Command | What it does |
| --- | --- |
| `doctor` | Connects and prints the protocol, the tool count, catalog tools this Studio lacks, and advertised tools with no overlay yet. Read-only. |
| `tree --path Workspace --depth 2` | Prints one shallow page of the tree. Read-only. |
| `catalog` | Prints the static tool catalog. Does not connect. |
| `steps` | Prints the recommended agent loop. Does not connect. |
| `mcp` | Serves the adapter's tools as an MCP server on stdio. |

## Use it as an MCP server

Register the command with your MCP host. For Claude Code:

```powershell
claude mcp add roblox-studio -- python -m roblox_studio_adapter mcp
```

Any host that takes a JSON config:

```json
{
  "mcpServers": {
    "roblox-studio": {
      "command": "python",
      "args": ["-m", "roblox_studio_adapter", "mcp"]
    }
  }
}
```

The Studio connection opens on the first tool call and reopens after a dropped pipe. Call `studio_status` first. If no Studio is offering MCP, it says how to enable it.

| Tool | Purpose |
| --- | --- |
| `studio_status` | Connected window, play mode, tool coverage |
| `tree`, `inspect` | Read the instance tree and one instance |
| `script_read`, `script_write`, `script_replace` | Read and edit scripts. Writes stop a playtest first. |
| `apply_instances`, `destroy` | Create, update, or remove instances |
| `luau` | Run Luau. Code that looks like it would stall Studio is refused unless `allow_unyielding` is true. |
| `playtest` | Play for N seconds, run probes, screenshot, stop. Returns an evidence record and the image. |
| `play`, `console`, `screenshot` | Manual play control, Output since the last call, viewport capture |
| `rojo_sync` | Write a Rojo project's changed scripts into the open place |
| `studio_call` | Call any raw Studio MCP tool by name |
| `context_brief` | The adapter's compact memory of this session |

Screenshots from the server are saved under `%LOCALAPPDATA%\roblox-studio-adapter\artifacts`, or `ROBLOX_STUDIO_ARTIFACTS` when set. `rojo_sync` uses `project_dir`, then `ROJO_PROJECT_DIR`, then the server's working directory.

## Use it as a library

List windows, then explore. Both are read-only.

```python
from roblox_studio_adapter import RobloxStudio

with RobloxStudio.connect() as agent:
    for studio in agent.studios():
        print(studio.name, studio.id, studio.mode)
    report = agent.loop.explore()
    print(report["mode"], report["services"].keys())
```

With more than one Studio window open, `connect()` raises `AmbiguousStudioError`. Pass `name_contains="Place1"` or `studio_id=...`.

Write a script, then play long enough to see Output. This **does** change the open place. It does not save or publish.

```python
with RobloxStudio.connect(name_contains="Place1") as agent:
    agent.scripts.write(
        "game.ServerScriptService.HelloAgent",
        "print('hello from the agent')\n",
        class_name="auto",
    )
    report = agent.playtest.run(seconds=3, expect_contains=["hello from the agent"])
    print(report.passed, report.console.text)
    print(agent.context.brief())
```

The same sequence as one call:

```python
result = agent.loop.change_and_verify(
    scripts=[{
        "path": "game.ServerScriptService.HelloAgent",
        "source": "print('hello from the agent')\n",
        "class_name": "auto",
    }],
    instances=[{
        "parent": "Workspace",
        "name": "AgentMarker",
        "class_name": "Part",
        "properties": {"Anchored": True, "Size": {"x": 4, "y": 1, "z": 4}},
    }],
    seconds=3,
    expect_contains=["hello from the agent"],
)
print(result["evidence"]["schema"], result["evidence"]["passed"])
```

`result["evidence"]` is plain JSON (`roblox-studio-adapter.evidence/1`, fields in `docs/evidence.schema.json`). `result["playtest"]` stays a `PlaytestReport`.

Runnable copies are in `examples/`. Examples `03`, `04`, and `05` refuse to run until `ROBLOX_STUDIO_CONFIRM=1` is set, because they edit the place or start a playtest.

Save only when a person asked:

```python
status = agent.save()  # Saved, NotNeeded, or an exception
```

Tools this package has never wrapped stay callable:

```python
text = agent.call("list_plugin_actions").text
```

### What to call

| Question | Call |
| --- | --- |
| Which Studio, and is it playing? | `agent.studios()`, `agent.playtest.state()` |
| What is in the place? | `agent.datamodel.overview()` or `tree(path, max_depth=2)` |
| One instance's properties | `agent.datamodel.inspect(path)`, then `read_properties` if the list is empty |
| Find or read a script | `agent.scripts.find`, `grep`, `read` |
| Create or replace a script | `agent.scripts.write` (stops play first) |
| Patch a snippet | `agent.scripts.replace` |
| Create parts | `agent.datamodel.apply(specs)` in chunks of 50 |
| Run a probe | `agent.luau.query(expression)` |
| Large terrain write | `agent.terrain.execute(code, readback=...)` |
| Did the change work? | `agent.playtest.run(seconds=..., expect_contains=[...], expect_absent=[...])` |
| Keep a record of that playtest | `evidence_record(report)` or `change_and_verify(...)["evidence"]` |
| Still picture | `agent.capture.screenshot()` |
| Motion, timing, stutter | `agent.playtest.record(perform)` |
| Creator docs | `agent.docs.search`, then `agent.docs.read` |
| Studio skill for this task | `agent.skills.ensure([...])` |
| Open Cloud | `agent.cloud.invoke("GET", "/cloud/v2/...")` |
| Remember what happened | `agent.context.brief()` |

`agent.loop.explore` and `agent.loop.change_and_verify` are plan/build/test shortcuts. The agent still decides what to build.

For anything not covered here, use `agent.docs.search` and `agent.docs.read` rather than guessing a Creator Hub URL.

## Errors and retries

Reads (`script_read`, tree search, console, docs) retry on a dropped connection, a timeout, or a 503/429-style result: 0.4s, 1.0s, 2.5s, then a reconnect.

Writes are not retried. If the connection drops after a write, you get `AmbiguousOutcome`: the edit may already be in the place, so read it back before sending it again. If a write times out, you get `TimeoutError` and the call may still be running in Studio.

Other errors worth catching:

- `NoStudioError`, `AmbiguousStudioError`: zero windows, or more than one and no selector.
- `ModeError`: the tool's datamodel does not match play state. Script edits need Edit. Keyboard, mouse, character navigation, and video need Client. During play, pass `datamodel="Client"` or `"Server"` yourself.
- `ToolUnavailable`: documented by Roblox but not advertised by this Studio.
- `UnyieldingLuau`: the snippet looks like it will stall Studio's main thread. Chunk it with `task.wait()`, or pass `allow_unyielding=True` once you have read the code.
- `TerrainWriteUnconfirmed`: a terrain write timed out. `readback` holds what the region looks like now. Check it before writing again.
- `HighRiskRefused`: Open Cloud publish, bans, secrets, data-store writes. Pass `allow_high_risk=True` only after a person confirms.
- `NeedsUserAction`: `save_place` needs the user, often for the first save of a new place.
- `PermissionDenied`: Open Cloud returned 403. Ask the user to enable the scope.

Library screenshots go under `.studio-adapter/artifacts`. Script source is cached up to about 80,000 characters. `context.brief()` is the string to give back to the model, not the raw tool log.

## Rojo sync

`rojo_sync` (MCP tool, or `roblox_studio_adapter.rojo_sync.sync(agent, project_dir)`) runs `rojo sourcemap` and writes every script whose source differs from Studio. `dry_run` only compares. `prune` deletes Studio scripts under managed folders that the project no longer has. It refuses to write while `rojo serve` is serving the same project, unless `force` is set. Pick one writer.

## Plugins

`plugins/host` is a small installer and CLI (`roblox-plugins`). A plugin depends on the adapter; the adapter never imports plugins. Terrain generation lives in its own plugin, [digitizables/roblox-terrain](https://github.com/digitizables/roblox-terrain). See `docs/plugins.md` and `plugins/host/README.md`.

## Extending

When Roblox ships a new tool, `doctor` lists it under "advertised tools with no overlay". You can call it right away:

```python
agent.call("some_new_tool", {"flag": True})
```

To tell the session how to retry it and which datamodel it needs:

```python
from roblox_studio_adapter.catalog import ToolSpec

agent.session.registry.add_overlay(ToolSpec(
    name="some_new_tool",
    group="session",
    summary="What the new tool does.",
    datamodels=("Edit",),
    retry="mutation",
    mutates=True,
    timeout=120,
))
```

`retry` is `"read"`, `"mutation"`, or `"job"`. A tool marked `documented_only=True` raises `ToolUnavailable` until `tools/list` advertises it.

## Limits worth knowing

More in `docs/limitations.md` and `docs/agent-playbook.md`.

- Two path styles. Script tools want `game.ServerScriptService.Hello`. Tree and inspect want `Workspace.Baseplate`, with no `game.` prefix. An instance whose name contains `.` cannot be addressed by path.
- `multi_edit` runs in Edit only. Play-mode copies disappear on stop. Edit, play, stop, then edit again.
- `start_stop_play` is a solo playtest. It does not start Test Here, Team Test, or a multi-client session.
- `search_game_tree` truncates (head 200, depth 10). Use `overview()` or `walk()` instead of dumping the whole game.
- `inspect_instance` sometimes returns no properties for a service. Use `read_properties`.
- `generate_material` returns a base material and a variant. You still set `Material` and `MaterialVariant` on the part. `auto_setup_avatar` takes minutes; use `agent.call(..., timeout=420)`.
- There is no terrain tool in Studio's catalog. Terrain goes through `execute_luau`, one region of at most 4,194,304 voxels per call.
- `save_place` never publishes. `submit_feedback` is only called through `agent.feedback`.
- Script Sync, Rojo, and this package can all write the same script. Pick one writer.
- DataStore and MemoryStore calls made through `execute_luau` hit the live game when those scopes are on.
- One `RobloxStudio` serializes its calls. Do not share it across threads.

## Tests

From the repository root:

```powershell
$env:PYTHONPATH = "src;plugins/host/src"
python -m unittest discover -s tests -v
```

## Layout

```
src/roblox_studio_adapter/   client, session, services, MCP server, Rojo sync
plugins/host/                plugin discovery, config, and the roblox-plugins CLI
examples/                    read-only and opt-in mutating samples
docs/                        architecture, playbook, tool catalog, limits, evidence, sources
tests/                       framing, parsers, session, MCP server, terrain, plugin host
```

## License

[MIT](LICENSE). Not affiliated with, endorsed by, or sponsored by Roblox Corporation. Roblox, Roblox Studio, and Luau are trademarks of their owners.

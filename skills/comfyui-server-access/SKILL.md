---
name: comfyui-server-access
description: "Talk to any ComfyUI server over its HTTP and WebSocket API: check health, submit an API-format workflow graph exactly as given, follow progress, inspect history, upload or download media, query nodes and models, manage the queue, and send raw requests. Use for raw server access with no opinion about workflow content, presets or model choices."
---

# ComfyUI server access

Outcome: any ComfyUI server configured on this host answers HTTP and WebSocket
calls through one small CLI, and a workflow graph is sent exactly as supplied.

## When to use

- A server must be checked, a graph queued, progress or outputs collected, or
  nodes, models and embeddings listed.
- Media must be uploaded for an input node, the queue managed, or an endpoint
  called that has no dedicated command yet.
- Not for choosing what to generate: this skill has no presets, no prompt
  building, no character or identity files, and no opinion about graph content
  or which models exist. It sends the request and reports the server's answer.

## Setup

Run once per host, from the folder that holds `scripts/`:

```bash
python3 scripts/setup.py
```

Setup probes first: a local server at `http://127.0.0.1:8188` that answers
`/system_stats` is saved as target `local`. When nothing answers, setup prints
`ASK:` and exits `2`; answer with the base URL:

```bash
python3 scripts/setup.py --url <base-url> [--name <target>] [--note <text>] [--default]
python3 scripts/setup.py --url <base-url> --name gpu --header CF-Access-Client-Id=MY_CLIENT_ID
python3 scripts/setup.py --shared-root <Shared path>
```

Exit codes: `0` configured, `2` one answer or a missing secret needed (run setup
or provide the named environment variable), `1` error or bad usage. The config
is written to `<Shared>/openbot-config/skills/comfyui-server-access/config.json`, never
inside this folder. The root resolves from `OPENBOT_SKILLS_HOME`,
`OPENBOT_SHARED_DIR`, `OPENBOT_HOME`, walking up to an OpenBot root with `Agents`
and `Shared`, then `~/OpenBot/Shared/openbot-config` when it exists; an ambiguous
or missing root prints `ASK:` and needs `--shared-root`. `OPENBOT_SKILLS_CONFIG`
overrides the config path and `OPENBOT_SKILLS_STATE` the state folder for tests
and maintenance. State, scratch work and the ownership manifest stay beside
the config in `skills/comfyui-server-access/` (`state/`, `temp/`,
`manifest.json`).

`headers_from_keys` in each target maps a header name to the name of an
environment variable. The value itself is never stored in the config or chat:
resolve the secret through the host's secret flow and pass it only in the
environment of the single command that needs it. A missing variable stops the
command with exit `2` and names the variable.

Runtime overrides: `COMFYUI_TARGET` selects a target when `--target` is absent,
`COMFYUI_URL` replaces the selected target URL for one call, and
`COMFYUI_HTTP_TIMEOUT`, `COMFYUI_RUN_TIMEOUT`, `COMFYUI_OUT_DIR` override the
matching config values.

## Commands

Run `python3 scripts/comfyui.py <command> [args...]`. Every command accepts
`--target NAME`, `--timeout SECONDS` and `--json`. `--json` prints one machine
readable object and exits non-zero on failure.

| Command | What it does |
|---|---|
| `health [--all]` | Probe `/system_stats` and `/prompt`; report version, latency, queue depth, RAM and VRAM. `--all` checks every configured target. |
| `run <graph.json\|-> [--no-wait] [--out-dir DIR] [--quiet]` | POST the graph as `prompt`; wait via `/ws` with `/history` fallback; download outputs when `--out-dir` is given. |
| `queue [--interrupt] [--cancel PROMPT_ID]... [--clear] [--free]` | Show running and pending items, or apply queue and memory actions. |
| `fetch --prompt-id ID [--list-only] [--out-dir DIR]` | Read `/history/{id}` and list or download its outputs through `/view`. |
| `fetch --file SPEC [--out-dir DIR]` | Download one file by name or path such as `output/sub/file.png` or `temp/file.png`. |
| `upload PATH [--type input\|temp\|output] [--name NAME] [--subfolder SUB] [--overwrite]` | Upload through `/upload/image`; print the stored reference for an input node. |
| `discover [--folder FOLDER] [--embeddings] [--nodes] [--schema NODE_CLASS] [--filter TEXT]` | List model folders, model files, embeddings or registered nodes; show one node class schema. |
| `request METHOD PATH [--body TEXT\|--body-file PATH] [--content-type TYPE]` | Raw call to any endpoint; prints status and body, exits `1` when the HTTP status is 400 or higher. |

## Pass-through rules

- `run` expects the ComfyUI API format: a JSON object mapping node ids to node
  objects with `class_type` and `inputs`. It does not convert UI exports, patch
  inputs, add defaults or check that a checkpoint or custom node exists.
- The graph is placed verbatim under `prompt` in the `POST /prompt` body. A
  server rejection is reported with its HTTP status and server message; node
  errors are listed one per node, and `--json` keeps the raw payload under
  `server_error`.
- Outputs are fetched only when `--out-dir` is passed to `run` or `fetch`;
  otherwise the response lists the server-side file names. Downloaded paths are
  kept inside the chosen folder and a server path that tries to escape it is
  refused.
- For long jobs use a larger `--timeout`, or queue with `--no-wait` and collect
  later with `fetch --prompt-id`.
- `request` is the escape hatch for endpoints without a wrapper. Pass JSON with
  `--body` or `--body-file`; the content type becomes `application/json` when the
  body parses as JSON unless `--content-type` overrides it.

## Failure paths

- No config, no targets, ambiguous Shared folder or missing header variable:
  print the setup command and exit `2`; never guess a URL or secret.
- Unreachable server, HTTP error, non-JSON response or timeout: exit `1` with
  the status, method and path; `--json` includes `status_code` and
  `server_error` when the server sent a payload.
- `fetch --prompt-id` not found: exit `1`; the prompt may still be pending or
  the id may be wrong. Check `queue`.
- Workflow execution error or interruption: `run` exits `1`, prints the failing
  node and message, and the JSON result keeps `status`, `error` and
  `error_detail`.

## Done means

- `health` exits `0` and names the target, ComfyUI version and queue depth; a
  failing server produces the real error instead of a guess.
- `run` returns a `prompt_id`; a completed job reports `"status": "success"` and
  its output list, and downloaded files exist at the printed paths.
- A rejected graph returns the server's own error text, untouched by this skill.
- No secret appears in config, output or chat.

Endpoint reference: `references/api-endpoints.md`.

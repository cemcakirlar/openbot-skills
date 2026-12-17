# Hindsight host onboarding checklist

Use this sheet for one OpenBot host at a time. Replace every placeholder with a
value from that host or the owner. Do not write a secret into this sheet.

## 1. Scope and approval

- [ ] Target host:
- [ ] Selected agents:
- [ ] Bank ids (`<agent>@<host>`):
- [ ] Owner approved these agents and this scope:
- [ ] Shared server change needed? If yes, owner approved the restart window:
- [ ] Auth mode: internal trusted Docker network without token, or HTTPS with
      Bearer token. Never an unauthenticated public endpoint.

## 2. Hindsight server baseline

| Item | Required setting | How to prove it |
| --- | --- | --- |
| Health | API and database report healthy | `GET <base>/health` returns a healthy status with the database connected |
| Data persistence | A named volume holds the database files across restarts | Volume is listed on the service and survives a server recreate |
| LLM settings | Provider, model and API key set in server environment only | The configured model is present and the key is not stored in the repository or chat |
| LLM output language | `HINDSIGHT_API_LLM_OUTPUT_LANGUAGE=English` set on the server environment | A dry-run extraction of a short Turkish text returns English fact text, and the setting is present on the running service |
| UI access | UI port protected by the owner's access key | UI asks for the key before showing banks |
| API and MCP auth | Internal trusted Docker network may omit a token; any endpoint reachable outside that network requires HTTPS and API auth | An unauthenticated request from outside is refused; an authorized request succeeds |
| Port exposure | API/MCP and UI stay off the public internet unless the owner explicitly approved an authenticated HTTPS path | Public scan or request cannot reach an unauthenticated port |

API and MCP use port `8888`; the management UI uses port `9999`. Keep the base
URL as `<base>`, for example `http://<hindsight-service>:8888` inside a trusted
Docker network or `https://<hindsight-domain>` outside it.

## 3. Network reachability

| Target host location | Path to use | Required change | Proof from the target host |
| --- | --- | --- | --- |
| Same Docker machine | Internal service address, for example `http://<hindsight-service>:8888` | Hindsight joins the target host's Docker network as an external network | `GET <base>/health` succeeds inside the target host container |
| Different Docker machine | HTTPS endpoint with Bearer auth | DNS and TLS on the Hindsight endpoint; API auth enabled; no local network attach | `GET <base>/health` succeeds with the token; without it, the API refuses |

For a Compose-managed setup:

1. Read the target OpenBot host's Compose project name and its network name from
   the host configuration on the panel. Do not copy another host's network name.
2. Add that network as an external network to the Hindsight service and to the
   top-level `networks` list, then recreate the Hindsight service so it joins.
3. Re-check every other host already attached to Hindsight after the recreate.
4. If the target host stack is deleted and recreated with a new network name,
   repeat this step.

A local Docker network only works on one machine. For a remote machine, use the
authenticated HTTPS path instead of exposing the internal port.

## 4. Host MCP record

| Field | Value |
| --- | --- |
| Server name | `hindsight` |
| Transport | HTTP |
| URL | `<base>/mcp/` for the multi-bank endpoint, or `<base>/mcp/<bank-id>/` for a single-bank convenience |
| Auth header | `Authorization: Bearer <token>` only when the endpoint requires it; token comes from the Vault |
| Expected tools | `recall`, `reflect`, `retain`, `sync_retain`, `list_memories`, `update_memory`, `invalidate_memory` |

- [ ] Saving the server and testing the connection succeed.
- [ ] The returned tool list contains the expected Hindsight tools.
- [ ] If the host supports per-agent app selection, the selected agents can see
      the server; do not widen access for agents outside the scope.
- [ ] Note that MCP registration is host-level. A single-bank URL does not stop
      another agent on the same host from using it, so the bank assignment rule
      in each selected agent's `AGENTS.md` is what keeps usage in one bank.

## 5. Bank creation

Run these against `<base>` from a place that can reach it:

```text
GET  /v1/default/banks
PUT  /v1/default/banks/<bank-id>
     Content-Type: application/json
     {"name": "<Agent name> @ <host>"}
```

For each newly created bank, apply `references/openbot-teammate-template.json`
before enrolling the agent:

```text
POST /v1/default/banks/<bank-id>/import?dry_run=true
POST /v1/default/banks/<bank-id>/import
     Content-Type: application/json
     (request body: the template manifest)
```

The dry run must report the expected config, three mental models and two
directives, with no existing bank changed. The import creates them on the new
bank; it does not write or remove memories, and the mental model content is
generated asynchronously afterward. The template also directs the bank to write
all extracted facts, observations and summaries in English even when source
text is in another language, keeping literal UI titles, paths and code
identifiers unchanged.

- [ ] List banks first.
- [ ] Create only missing banks and import the template only into those new
      banks. Leave existing banks untouched unless the owner asks to apply the
      template to one.
- [ ] Do not clear, reset, delete or rename an existing bank as part of setup.
- [ ] The shared bank is `fleet`. Create it only when the owner asks and it is missing. Never import the teammate template into it. Leave an existing `fleet` untouched.

## 6. Per-agent enrollment

For each selected agent only:

- [ ] Read the agent's setup first.
- [ ] Install the current `hindsight-memory` local skill for that agent.
- [ ] Confirm the skill is enabled and installed from the expected revision.
- [ ] Confirm its `AGENTS.md` contains this section exactly once under its role
      heading:

```markdown
## Hindsight memory

- **Your bank:** `<bank-id>`. The shared bank is `fleet`. Follow the `hindsight-memory` skill for recall, retain and correction, pass the bank on every call, and never read or write another agent's bank.
```

- [ ] Do not edit shared directives, host-management configuration or installed
      skill copies.
- [ ] Do not install the skill for unselected agents.

## 7. Verification table

Fill this in before reporting done:

| Check | Evidence | Pass? |
| --- | --- | --- |
| Hindsight health | Status and database state from `<base>/health` | |
| Network reachability | Request to `<base>/health` from inside the target host | |
| MCP connection | Successful connection test and expected tool names | |
| Bank list | Each selected bank exists; existing banks unchanged | |
| Agent skill state | Every selected agent shows the memory skill installed and enabled | |
| Agent bank line | Every selected agent's `AGENTS.md` names its own bank once | |
| Unselected agents | Still lack the skill and bank line | |
| Live round trip | A harmless `sync_retain` test fact is returned by `recall` on one selected bank, then invalidated | |
| Secrets | No key, token or password appears in the report, files or chat | |

## 8. Unenroll and rollback

- To stop using Hindsight for one agent, disable or remove only that agent's
  memory skill and remove only its `AGENTS.md` bank line after owner approval.
  Keep its bank data unless the owner explicitly asks to delete it.
- To undo a network change, remove only the target host's network from the
  Hindsight service after confirming no other service uses it, then recreate the
  service during an approved window.
- Never delete a bank, volume or server as a rollback step without a separate
  owner approval.

---
name: hindsight-setup
description: "Onboard an OpenBot host and selected agents to Hindsight: verify the server and Docker network, register the host MCP server, create each agent's bank, install the memory skill, add the AGENTS.md bank line, and prove recall works."
---

# Hindsight setup

Outcome: the selected agents on one OpenBot host can use Hindsight through the
host MCP server, each with its own `<agent>@<host>` bank, the agent-side memory
skill enabled and a bank line in its `AGENTS.md`; every step is verified against
the live host and service.

## When to use

- A host already runs OpenBot and named agents should start using Hindsight.
- An agent is missing the Hindsight tools or its assigned bank.
- Not for daily recall and retain behavior: that stays in the agent-side memory
  skill assigned to each enrolled agent.
- Not for changing existing memories, clearing a bank or deleting a server.

## Boundary

- This is operator setup. Run it only when the owner asks to enroll a host or
  named agents. Never enroll every agent on a host by default.
- Only the selected agents and their own files change. Leave shared directives,
  host-maintenance config and unselected agents untouched.
- Secrets never enter the repository, chat, logs or `AGENTS.md`. Resolve a key
  through the OpenBot Vault: call `openbot.list_api_keys` first, pass a Vault
  file path only in the environment of the single command that needs it, and
  call `openbot.request_api_key` when no saved key exists. Never ask for a key in
  plain chat.
- Changing the existing Hindsight server touches every host already connected to
  it. Get explicit owner approval before changing shared server settings or
  restarting it when other hosts depend on it.

## Inputs

Record these before changing anything:

- **Host and agent names:** the target OpenBot host name and only the agents to
  enroll.
- **Bank ids:** one per selected agent, `<agent>@<host>` in lowercase ASCII, with
  `@` allowed and `/` forbidden. Check the full list with the owner when names
  repeat across hosts.
- **Hindsight base URL:** the address that works from inside the target host,
  for example an internal service address ending in `:8888`, or an HTTPS URL.
- **Placement:** whether the target OpenBot host and Hindsight share one Docker
  machine. Different machines cannot use an internal service name.
- **Auth:** whether the MCP endpoint requires a Bearer token. An internal Docker
  network may run without one; anything reachable outside that trusted network
  needs HTTPS and API auth. A bank id separates data by convention, not by a
  hard security boundary.

Use `references/host-checklist.md` as the working checklist and evidence sheet.

## Procedure

1. **Verify the Hindsight server first.** Check the health endpoint at `<base>/health`
   and confirm the API answers at `<base>/v1/default/banks`. The service keeps
   its data in a persistent volume, sets its LLM provider, model and key plus
   the UI access key in server-side environment settings, and does not expose
   its unauthenticated admin or MCP ports publicly. Set
   `HINDSIGHT_API_LLM_OUTPUT_LANGUAGE=English` in the server environment so
   retained facts, consolidated observations and reflected summaries are always
   English regardless of the source language; on current Hindsight releases
   this server setting overrides the built-in preserve-source-language rule,
   while a bank mission alone does not. When the server is missing, deploy it
   with persistent storage and those settings before continuing; stop here if
   the service is unhealthy.
2. **Make the network path work from the target host.** For a host on the same
   Docker machine, attach the Hindsight container to that OpenBot host's Docker
   network and recreate the server so the change takes effect. For a host on a
   different machine, use an HTTPS endpoint with API auth instead of attaching a
   local Docker network. Prove reachability from inside the target host by
   requesting `<base>/health` there. If the target host stack is ever recreated
   with a new network name, re-check this attachment.
3. **Register the host-level MCP server.** On the target OpenBot host add or
   update one HTTP MCP server named `hindsight` with URL `<base>/mcp/`. That
   multi-bank endpoint asks each call for `bank_id`; a single-bank URL
   `<base>/mcp/<bank-id>/` is only a convenience and is still available to the
   whole host, so it is not a security boundary. When the endpoint uses auth,
   add an `Authorization: Bearer <token>` header through the Vault-backed server
   setting, never in a file or message. Run the connection test and confirm the
   tool list includes `recall`, `reflect`, `retain`, `sync_retain`,
   `list_memories`, `update_memory` and `invalidate_memory`.
4. **Create only the missing banks and apply the teammate template to each new
   bank.** List existing banks with `GET <base>/v1/default/banks`. For each
   selected agent whose bank is absent, call `PUT <base>/v1/default/banks/<bank-id>`
   with a JSON body such as `{"name": "<Agent name> @ <host>"}`, then import
   `references/openbot-teammate-template.json` into that new bank. Preview first
   with `POST <base>/v1/default/banks/<bank-id>/import?dry_run=true` and the
   manifest as the JSON body, then repeat the request without `dry_run` to apply
   it. The import sets bank config, mental models and directives only; it does
   not delete or rewrite memories, and mental model content is generated
   asynchronously. Reuse an existing bank untouched; never clear, reset or
   overwrite one, and import the template into an existing bank only when the
   owner asks. The shared bank id is `fleet`. Enrollment does not create it
   and does not import the teammate template into it. Create `fleet` only when
   the owner asks and that id is missing. Leave an existing `fleet` untouched.
5. **Install the memory skill on selected agents only.** For each selected agent,
   read its setup first, then install the current `hindsight-memory` local skill
   revision and make sure it is enabled. If it is already installed and enabled,
   confirm the revision; if its files were modified locally, stop and resolve
   that instead of overwriting them. Do not change unselected agents.
6. **Assign the bank in each selected agent's `AGENTS.md`.** Add one
   `## Hindsight memory` section under that agent's role heading:

   ```markdown
   ## Hindsight memory

   - **Your bank:** `<bank-id>`. The shared bank is `fleet`. Follow the `hindsight-memory` skill for recall, retain and correction, pass the bank on every call, and never read or write another agent's bank.
   ```

   Make sure the line appears exactly once and names the same bank id created in
   step 4. Do not edit shared directives or host-management configuration.
7. **Verify from end to end.** Complete every row in the verification table of
   `references/host-checklist.md`: server health, network reachability, MCP
   connection and tool list, bank list, each agent's installed skill and
   `AGENTS.md` line, and that unselected agents stayed unchanged. Run one live
   `sync_retain` plus `recall` round trip on one selected bank with a harmless
   test fact, then invalidate that test memory with a clear reason. Report the
   evidence without any secret or token.

## Failure paths

- **Health check fails:** stop before touching the host MCP record, banks or
  agents. Report the exact status or error and fix the server first.
- **Target host cannot reach `<base>`:** fix the Docker network attachment or
  use an authenticated HTTPS endpoint. Never expose an unauthenticated port to
  the public network to make the check pass.
- **MCP test returns no tools or auth error:** check transport, URL and header
  source. Do not claim Hindsight is connected while the tool list is missing.
- **Skill install is blocked by modified files:** do not edit an installed copy;
  restore or update it through the normal skill publisher, then retry.
- **Existing bank conflicts or has data:** leave its records intact. Report the
  conflict and stop for that agent instead of deleting or reassigning the bank.
- **Shared server or another host would be interrupted:** stop and ask the owner
  before that change. Complete the independent agents first when they do not
  need it.

## Done means

A short report with a table per selected agent showing its bank id, skill state
and `AGENTS.md` result, plus the server health, network and MCP connection
checks, and the result of the live retain and recall test. State which agents
were deliberately not changed. No secret appears in the report.

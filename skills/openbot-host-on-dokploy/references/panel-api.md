# Panel API reference

Everything here was exercised on a Dokploy panel on 2026-12-14, except where a
line says otherwise.

## Call shape

- Base address: `<panel>/api`, key header `x-api-key`. The panel address comes
  from the config key `panel_url` (or `DOKPLOY_PANEL` in the environment).
- Methods are written `entity.action` and are called as
  `GET /api/<entity>.<action>` with query parameters, or `POST /api/<entity>.<action>`
  with a JSON body.
- The panel may sit behind Cloudflare, which answers 403 (error 1010) to
  Python's default user agent, so the client names itself
  (`openbot-hostctl/1.0`).
- A wrong action name comes back 404, a wrong or expired key 401. Both stop the
  run: a retry cannot fix either.

## Endpoints in use

| Call | Kind | Why |
| --- | --- | --- |
| `project.all` | GET | find the project and its environments |
| `github.githubProviders` | GET | pick the git provider |
| `compose.create` | POST | create the app |
| `compose.update` | POST | write the git fields again; create drops them |
| `compose.one` | GET | read `composeStatus`, `appName` |
| `compose.deploy` | POST | build and start |
| `compose.delete` | POST | remove the app; `deleteVolumes` also drops its compose volumes |
| `docker.getContainersByAppNameMatch` | GET | container id and state by stored compose `appName` with `appType=docker-compose` |
| `docker.writeContainerFile` | POST | put a file in (docker cp, works stopped) |
| `docker.readContainerFile` | GET | read a file back (docker exec, needs running) |
| `docker.deleteContainerFile` | POST | delete a file (docker exec, needs running) |
| `schedule.create` | POST | a compose schedule that runs one command |
| `schedule.runManually` | POST | start it now |
| `schedule.delete` | POST | remove the row afterwards |

Not available, and why the schedule is used at all:

- The `docker` router has no exec: `restart`, `start`, `stop`, `kill`, `remove`,
  file endpoints only.
- The panel terminal is a websocket at `/docker-container-terminal` guarded by the
  browser session cookie, not by the API key.

## Schedule call

The schedule runs a copied helper script inside the host container. `<work_dir>`
is the config key `container_work_dir`, the one container folder declared in
`references/host-paths.md`. Helper files are removed after each call, and the
claim reaches the container as a file rather than in this command:

```json
{
  "name": "hostctl-<epoch>",
  "cronExpression": "0 0 1 1 *",
  "scheduleType": "compose",
  "composeId": "<composeId>",
  "serviceName": "openbot",
  "shellType": "bash",
  "command": "bash <run_script> '<arg>' <claim_file> > <output_file> 2>&1; echo '== done ==' >> <output_file>",
  "enabled": false
}
```

The container is found by `com.docker.compose.project=<appName>` and
`com.docker.compose.service=<serviceName>`, running only. `serviceName` must
match the compose file (`openbot` by default, config key `service_name`); a
mismatch comes back as "Container not found".

`enabled: false` plus `runManually` keeps the row out of the cron loop. The row
keeps its command in the panel database in plain text, which is why a claim is
read from a file instead of appearing in the command.

## Removing an app

`compose.delete` takes `{"composeId": "<id>", "deleteVolumes": true}` or
`false`. With `deleteVolumes: true` the panel runs compose down with `--volumes`,
so containers and the compose volume are removed; with `false` the volume stays.
The panel returns the deleted record and swallows cleanup errors, so the client
reads `compose.one` back until it answers 404 and checks that the stored
`appName` lookup returns no container before reporting success.

Signing out first uses the same schedule mechanism to run `openbot logout`
inside the running container. `openbot status` must report `Account: signed out`
afterwards; an already signed-out host is left untouched. Logout only closes the
host's session: it does not remove the account's server record. The owner
removes that record in the app with **Remove server** under Server settings.

## Failure paths

| Symptom | Cause | Fix |
| --- | --- | --- |
| deploy status `error` | build or start failed | read the deploy log, fix the template, redeploy; do not register |
| `Container not found` from the schedule | `serviceName` mismatch, or container still starting | read `compose.one` and the containers call again |
| command output never appears | stale root-owned output file, or the command wrote elsewhere | delete the output file over the API and run again |
| `login exit=1` with `invalid_name` | a manually passed name or slug is outside the 6 to 32 character hostname rule | `create` pads short display names and refuses names over 32 characters; recheck any manual `--slug` or `--name` value and rerun |
| `login exit=1` with `signed_in` | host already signed in | use `rename`, do not register |
| `openbot name` returns `invalid_name` | the text is out of the 6 to 32 range | shorten or pad it |

## What is proven, what is not

Proven on 2026-12-14: `compose.create`, `compose.update`, `compose.one`,
`compose.deploy`, `docker.getContainersByAppNameMatch`, `docker.writeContainerFile`,
`docker.readContainerFile`, `docker.deleteContainerFile`, `schedule.create`,
`schedule.runManually`, `schedule.delete`, `compose.delete` with
`deleteVolumes: true`, and the display-name change through `openbot name` with a
spaced, Turkish-lettered name. Removing five unregistered hosts through
`compose.delete` left `compose.one` answering 404 and no containers behind, and
`openbot logout` inside each container was followed by `openbot status` reporting
`Account: signed out`.

Proven end to end on a fresh host: `create` and deploy, one-time claim minted
and spent with `openbot login --claim` (`login exit=0`), `openbot status`
showing the account and the server online, then `rename` to the display name.

The first fresh-claim run exposed a check bug, fixed in revision 2: `register`
looked for `signed out` in the whole script output, matched the `== before ==`
block and reported failure after a successful login. It now judges only the
`== after ==` block and also requires `login exit=0`.

On 2026-12-17 a fresh host built from a per-host `hosts/<name>/docker/` folder
showed why the lookup needs `appType=docker-compose`: without it the panel
greps the container name, so Dokploy's generated `appName` returned no rows
when the rendered template set `container_name: openbot-<host>`. The panel's
`settings.getOpenApiDocument` schema lists `appType` as `stack` or
`docker-compose`; with `appType=docker-compose` the call filters by the compose
project label instead. `find_container` and `list_containers` make one call
with the stored `appName` and `appType=docker-compose`; a running container
wins, otherwise the first row. No fallback container-name query is made.

# Panel API reference

Everything here was exercised on the owner's panel on 2026-12-14, except where a
line says otherwise.

## Call shape

- Base address: `<panel>/api`, key header `x-api-key`.
- Methods are written `entity.action` and are called as
  `GET /api/<entity>.<action>` with query parameters, or `POST /api/<entity>.<action>`
  with a JSON body.
- The panel sits behind Cloudflare, which answers 403 (error 1010) to Python's
  default user agent, so the client names itself (`openbot-hostctl/1.0`).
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
| `docker.getContainersByAppNameMatch` | GET | container id and state |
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

```json
{
  "name": "hostctl-<epoch>",
  "cronExpression": "0 0 1 1 *",
  "scheduleType": "compose",
  "composeId": "<composeId>",
  "serviceName": "openbot",
  "shellType": "bash",
  "command": "bash /tmp/hostctl-run.sh '<arg>' > /data/hostctl-out.txt 2>&1; echo '== done ==' >> /data/hostctl-out.txt",
  "enabled": false
}
```

The container is found by `com.docker.compose.project=<appName>` and
`com.docker.compose.service=<serviceName>`, running only. `serviceName` must match
the compose file (`openbot`); a mismatch comes back as "Container not found".

`enabled: false` plus `runManually` keeps the row out of the cron loop. The row
keeps its command in the panel database in plain text, which is why a claim is
read from a file instead of appearing in the command.

## Failure paths

| Symptom | Cause | Fix |
| --- | --- | --- |
| deploy status `error` | build or start failed | read the deploy log, fix the template, redeploy; do not register |
| `Container not found` from the schedule | `serviceName` mismatch, or container still starting | read `compose.one` and the containers call again |
| command output never appears | stale root-owned output file, or the command wrote elsewhere | delete the output file over the API and run again |
| `login exit=1` with `invalid_name` | name shorter than 6 or longer than 32 characters | rename the login name, not the display name |
| `login exit=1` with `signed_in` | host already signed in | use `rename`, do not register |
| `openbot name` returns `invalid_name` | the text is out of the 6 to 32 range | shorten or pad it |

## What is proven, what is not

Proven on 2026-12-14: `compose.create`, `compose.update`, `compose.one`,
`compose.deploy`, `docker.getContainersByAppNameMatch`, `docker.writeContainerFile`,
`docker.readContainerFile`, `docker.deleteContainerFile`, `schedule.create`,
`schedule.runManually`, `schedule.delete`, and the display-name change through
`openbot name` with a spaced, Turkish-lettered name.

Proven end to end on a fresh host (`vera-deneme`): `create` and deploy, one-time
claim minted and spent with `openbot login --claim` (`login exit=0`),
`openbot status` showing the account and the server online, then `rename` to the
display name.

The first fresh-claim run exposed a check bug, fixed in revision 2: `register`
looked for `signed out` in the whole script output, matched the `== before ==`
block and reported failure after a successful login. It now judges only the
`== after ==` block and also requires `login exit=0`.

# Closing owner-lane items

A lane says who closes the line, not who is allowed to try:

- `host`: `hm apply` closes it automatically.
- `owner`: `hm apply` leaves it alone, because it needs an install, a choice or
  a decision. The running agent still tries every fix that needs no `sudo`, no
  stored secret and no owner decision, then runs `hm verify` again. Send only a
  genuine blocker to the owner, with the exact command that failed and its
  error.

Do not report a missing tool as blocked before checking the user-level install
path and the real error. Do not run `sudo` just to see whether it exists.

## `tool.gh`

`gh` is a static binary and needs no system package.

1. Check whether it is really missing: `command -v gh`, `gh --version` and
   `ls ~/.local/bin`. `~/.local/bin` is on PATH for OpenBot shells on these
   hosts.
2. On Linux, download the official GitHub CLI archive for the host CPU from
   `https://github.com/cli/cli/releases`, unpack it in a scratch folder under
   `temp/host-manager/<run>/`, and copy the `gh` binary to `~/.local/bin/gh`.
   The binary in the archive is already executable; no `sudo` and no package
   manager is needed. Remove the scratch folder after copying.
3. Check authentication before trying to log in: `gh auth status`. When OpenBot
   already provides its GitHub session (its provider state or `GH_CONFIG_DIR`),
   `gh` is signed in and `gh auth login` is unnecessary and would wait for a
   browser. If it is not signed in, use the vault or secret flow, or ask the
   owner; never paste a token into a command.
4. Run `hm verify` again. If `tool.gh` is still missing, report the output of
   `command -v gh` and `gh --version`, not a guess.

## `tool.pnpm`

The host image already bakes Node and pnpm. If a bare machine is missing pnpm,
install it with npm into a user prefix; Node 26 no longer ships corepack, so
`corepack enable` is not a valid fix.

## `directives.workspaces`

No agent invents the owner's rules. When the directives file is absent or is an
empty scaffold:

1. Ask the owner once whether to start with an empty scaffold or copy a sample
   from `samples/directives/` in this skill. `python3 scripts/setup.py
   --list-samples` prints the available sample names.
2. Run `python3 scripts/setup.py --directives empty` or
   `python3 scripts/setup.py --directives sample:<name>`. If the owner supplies
   their own text or file, write that to `directives_path` instead.
3. Run `bin/hm apply` and `bin/hm verify --json`.

When the shape is `split` or `broken`, two workspaces disagree or a workspace
lost its role boundary. That is an owner decision: report the exact detail from
`hm verify`, do not rewrite `AGENTS.md` by hand.

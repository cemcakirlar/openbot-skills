# Shared OpenBot config layout

Every skill that stores machine-local data writes it under one shared tree on
that host:

```text
<Shared>/openbot-config/
├── host/                         # data belonging to the host as a whole
│   ├── directives.md             # owner's standing rules
│   ├── state/                    # host-wide state (optional)
│   └── temp/                     # host-wide scratch, e.g. doctor/
└── skills/
    └── <slug>/                   # data belonging to one skill
        ├── manifest.json         # ownership record written by setup
        ├── config.json           # live config (not config.example.json)
        ├── state/                # history, gate fingerprints, caches
        └── temp/                 # per-run scratch, removed by the script
```

`host/` belongs to the host, never to one skill: no manifest may claim it and
no uninstall removes it. Each host has its own tree; files shared across
machines belong in a repository, not here.

## Root resolution

The root resolves in this order:

1. `OPENBOT_SKILLS_HOME`, naming the `openbot-config` root directly.
2. `OPENBOT_SHARED_DIR`, naming the host's `Shared` folder.
3. `OPENBOT_HOME`, naming the OpenBot root that holds `Shared/`.
4. Walking up from the working directory and the installed script path to a
   folder carrying both `Agents` and `Shared`.
5. `~/OpenBot/Shared/openbot-config` when that folder exists.

If the root is missing or ambiguous, setup prints one `ASK:` line and exits `2`
waiting for `--shared-root <Shared path>`. `OPENBOT_SKILLS_CONFIG` and
`OPENBOT_SKILLS_STATE` override the config file and state folder for tests and
maintenance only. There is no fallback to the retired flat layout
(`openbot-config/config/<slug>.json`, `state/<slug>/`, `temp/<slug>/`) or to
per-user folders.

## Manifest

Setup writes `skills/<slug>/manifest.json` after a successful config write and
updates it on later runs:

```json
{
  "schema_version": 1,
  "slug": "<slug>",
  "registered_at": "YYYY-MM-DDTHH:MM:SSZ",
  "owned": ["config.json", "state", "temp"],
  "shared_refs": ["host/directives.md"],
  "routine_patterns": ["<slug>"]
}
```

- `owned`: paths relative to `skills/<slug>/`; absolute paths and `..` are
  invalid.
- `shared_refs`: host paths the skill reads but uninstall must never delete.
- `routine_patterns`: names used to find workspace launchers and routines that
  reference the skill.

## Installing and uninstalling

- `scripts/setup.py` of each skill writes config and manifest.
- `skills/uninstall-managed-skill/scripts/uninstall.py list` compares
  `skills/*/` with the skills installed in the agents folders and labels each
  entry `registered`, `orphan`, `unregistered` or `invalid-manifest`.
- `inspect <slug>` and `uninstall <slug>` are read-only. `uninstall <slug> --yes`
  removes `skills/<slug>/` as a whole after validating the manifest and checking
  there are no symlinks. It never touches `host/` or OpenBot's own store.
- Routines referencing the skill are reported as workspace script candidates.
  The agent removes the routines themselves through OpenBot's routine tools.
- Removing the skill from OpenBot's library or an agent's Skills panel is a
  separate owner action.

## Migrating from the flat layout

The one-step migration from the old flat layout moved
`config/<slug>.json` to `skills/<slug>/config.json`, `state/<slug>/` and
`temp/<slug>/` to the matching skill folder, `directives.md` to
`host/directives.md`, `temp/doctor/` to `host/temp/doctor/`, and wrote a
manifest for every managed skill in one pass. Scripts that hard-coded the old
paths were updated in the same change.

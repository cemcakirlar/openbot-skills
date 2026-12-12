# Changelog

Notable changes to this repository. The format follows Keep a Changelog, and a
released version is a git tag `vMAJOR.MINOR.PATCH` on `main`.

Version meaning here:

- **major**: the install contract or folder layout changes, so an installed copy
  must be reinstalled.
- **minor**: a skill is added, or a rule in `AGENTS.md` gains a new check.
- **patch**: wording, a bug in a script, or a check that was wrong.

A skill's own revision number is separate: it lives in the skill name in
OpenBot's library and moves when that one skill is republished.

## [Unreleased]

### Changed

- `agent-chat-healthcheck`: routine setup is now deterministic. The skill calls
  `list_routines` first, updates the routine that already runs it whatever its
  name, and creates `transcript-healthcheck` only when none does. The instruction
  comes from `references/routine.md`, with no placeholder left in it, so a second
  host cannot end up with two routines reading the same chats.
- `.gitignore` now covers harness state that appears inside a checkout
  (`context-mode/`, `.codex/`, `.cursor/`, `.opencode/`), Python caches and
  virtualenvs, editor and OS clutter, and a scratch folder. No tracked file is
  matched by the new patterns.

## [0.5.0] - 2026-12-12

### Added

- `scripts/new_skill.py`: scaffolds `skills/<slug>/`, with or without a setup
  step, and inserts the catalog row in alphabetical order. Deterministic, never
  overwrites an existing folder.
- `.github/pull_request_template.md`: the review checklist, including a field
  for real run evidence.
- `CHANGELOG.md`, and this repository's first release tags.
- The gate now compiles every script, and fails on a syntax error.
- The gate checks the setup contract in code, not only in prose: an
  `OPENBOT_SKILLS_CONFIG` override, an `ASK:` line for a value that cannot be
  probed, and exit codes documented in the docstring.
- The gate runs `scripts/setup.py` with a temporary config and fails if the
  skill folder changed. This is what keeps an installed copy from being erased
  by the next update. `--fast` skips that run for a quick edit loop.

### Changed

- `agent-chat-healthcheck`: the setup docstring now states all three exit codes.

## [0.4.0] - 2026-12-11

### Added

- `portable-skill-repo-porting`: how this repository was built, with the trap
  that breaks each step.

## [0.3.0] - 2026-12-11

### Added

- `agent-designer`, with the rules block as schema in the repository and
  sentences on the host.

## [0.2.0] - 2026-12-11

### Added

- `local-skill-publishing`, `marketplace-skill-forking`.

## [0.1.0] - 2026-12-11

### Added

- Initial set: `agent-chat-healthcheck`, `publish-identity-gate`,
  `shared-branch-pr-flow`.
- `scripts/doctor.py` portability gate, run on every push and pull request.
- The setup contract: probe first, ask at most three questions, store the config
  outside the skill folder.

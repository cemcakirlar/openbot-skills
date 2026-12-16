## What changed

<!-- One skill or one contract change. Name the folder. -->

## Why it belongs here

<!-- The job it does, in one or two lines. Not the machine it came from. -->

## Run evidence

The command and the real output, on a host that is not the one the skill was
written on. "It should work" is not evidence.

```text
$ cd skills/<slug> && python3 scripts/setup.py
```

## Portability

- [ ] folder name equals `name` in the frontmatter, kebab-case
- [ ] no host path, host name, internal repository, agent id or chat id
- [ ] no credential, token, cookie or database export
- [ ] the lesson survives without the name of the project it came from
- [ ] catalog row in `README.md`, and its Setup column says whether a value is needed

## Setup contract (only when the skill stores a value)

- [ ] probes first, asks at most three questions
- [ ] writes `<Shared>/openbot-config/skills/<slug>/config.json` and `manifest.json`, never inside the skill folder
- [ ] resolves the shared root per the README contract and accepts `--shared-root`
- [ ] reads `OPENBOT_SKILLS_CONFIG` when the file location must change
- [ ] exit codes documented in the script docstring and in `SKILL.md`

## Notes

<!-- Anything a reviewer should know: what you could not test, what you left out. -->

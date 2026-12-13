# Proof runs

Evidence that the three commands behave as the front page says. Output is
trimmed to the lines that matter; nothing here is a summary of a run that did
not happen.

## 1. A bare folder, no config, isolated home

```text
$ HOME=<empty dir> bin/hm verify
host-manager verify: declared v2, this host accepted v0
DECLARED
  tool.python3      3.12.3
  ...
DRIFT
  path.agents_root  <empty dir>/OpenBot/Agents    -> host
                    fix: hm apply creates the folder, or set it in the config
  path.shared_root  <empty dir>/OpenBot/Shared    -> host
                    fix: hm apply creates the folder, or set it in the config
  config            no config at <empty dir>/.config/openbot-skills/...  -> host
UNEXPECTED
  none
exit 1
```

Files written into the isolated home: 0. Directories: 0. The prop is then
checked again after the run, so a probe that writes state (a CLI printing its
version, for instance) would fail it.

## 2. `apply` on a fixture, then `apply` again

```text
$ bin/hm apply
host-manager apply
  created <home>/OpenBot/Agents
  created <home>/OpenBot/Shared
  cloned <origin>/demo.git into <home>/OpenBot/Shared/demo
...
exit 0

$ bin/hm apply
host-manager apply
  nothing to change
...
no change
exit 0
```

`state_version` in the config went from 0 to 2 after the first run, which is the
declared version this host now carries.

## 3. A declared item disappears

```text
$ rm -rf <home>/OpenBot/Agents
$ bin/hm verify
DRIFT
  path.agents_root  <home>/OpenBot/Agents  -> host
                    fix: hm apply creates the folder, or set it in the config
exit 1

$ bin/hm apply
  created <home>/OpenBot/Agents
```

## 4. `update` on four clone states

```text
clone with no local commit   repo.demo  fetched, no local commit yet, upstream is origin/main
clone up to date             repo.demo  fetched, 0 behind and 0 ahead of origin/main
clone one commit behind      repo.demo  fetched, 1 behind and 0 ahead of origin/main
broken origin                repo.demo  fetch failed: fatal: '<path>' does not appear to be a git repository
config says another remote   repo.demo  config says <a> but the clone uses <b>
```

The last two exit 1 and name the clone, because a network or intent fault must
not read as "the host is up to date".

## 5. This machine, the one the skill was written on

```text
$ bin/hm verify
DECLARED
  tool.python3      3.12.3
  tool.node         26.15.0
  tool.git          2.43.0
  tool.pnpm         present
  tool.gh           present
  path.agents_root  <agents root>
  path.shared_root  <shared root>
  disk.shared_root  123.7 GB free
  info.agents       6 agent workspaces
  info.skills       214 installed skill copies
DRIFT
  none
UNEXPECTED
  folder openbot-workflow-builder under the agents root is not an agent workspace
exit 0
```

`rsync` and `sqlite3` were dropped from the declared state after the first run:
the machine never needed either, and a required line nobody acts on would wake
the weekly routine with the same two sentences for as long as it stayed. What
remains is one folder nobody declared. It is reported, it does not change the
exit code, and `hm apply` does not touch it, because the declared state cannot
prove an undeclared folder wrong; that call belongs to the owner.

## 6. The two gates

```text
$ python3 scripts/gate.py
SHAPE OK

$ python3 scripts/doctor.py
clean: 12 skill(s), 74 fixture case(s)
```

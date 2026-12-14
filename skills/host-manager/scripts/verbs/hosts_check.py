"""Hosts check: validate every tracked host file before a machine reads one.

Commit-time gate for the hosts repo. It reads nothing from the machine it runs
on, so it can run in CI or in a pre-commit hook, and it names the file and the
field that is wrong.
"""

import json
import pathlib

import config


def _repo_dir(opts):
    given = opts.get("repo") or "."
    return pathlib.Path(config.expand(given))


def run(opts):
    repo_dir = _repo_dir(opts)
    hosts_dir = repo_dir / "hosts"
    if not hosts_dir.is_dir():
        print(f"hosts-check: {repo_dir} holds no hosts/ folder")
        return 1

    folders = sorted(child for child in hosts_dir.iterdir()
                     if child.is_dir() and not child.name.startswith("_"))
    if not folders:
        print(f"hosts-check: no host declared yet in {hosts_dir}, nothing to validate")
        return 0

    failed = []
    for folder in folders:
        path = folder / "host.json"
        if not path.is_file():
            print(f"  {folder.name}  no host.json")
            failed.append(folder.name)
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            print(f"  {folder.name}  not valid JSON: {exc}")
            failed.append(folder.name)
            continue
        try:
            config.validate_host(data, path)
        except config.ConfigMissing as exc:
            print(f"  {folder.name}  {exc}")
            failed.append(folder.name)
            continue
        print(f"  {folder.name}  ok")

    print(f"hosts-check: {len(folders) - len(failed)} of {len(folders)} host file(s) valid")
    return 1 if failed else 0

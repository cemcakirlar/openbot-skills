"""One collected view of this host, shared by verify and apply.

Nothing here writes. `collect()` reads the declared state, the config if there is
one, the machine itself, and the things that are on the host but declared
nowhere.
"""

import pathlib

import config
import probe
import report
import state


class Context:
    def __init__(self, declared, data, config_error, paths, lines, unexpected, exit_code):
        self.declared = declared
        self.data = data
        self.config_error = config_error
        self.paths = paths
        self.lines = lines
        self.unexpected = unexpected
        self.exit_code = exit_code

    @property
    def drift(self):
        return [item for item in self.lines if item.status in report.BAD]

    @property
    def declared_version(self):
        return self.declared["version"]

    @property
    def accepted_version(self):
        return self.data.get("state_version", 0)


def collect():
    declared = state.load()
    error = ""
    try:
        tracked = config.pointer() is not None
    except config.ConfigMissing:
        tracked = True
    try:
        data = config.load()
    except config.ConfigMissing as exc:
        error = str(exc)
        data = {"paths": dict(config.DEFAULTS["paths"]), "repos": [], "accounts": [],
                "checks_disabled": [], "state_version": 0}
    paths = config.resolve_paths(data)
    lines = probe.run(declared, data, paths)
    if error:
        detail = error if tracked else f"no config at {config.config_path()}"
        fix = ("fix the tracked host file, then run hm provision" if tracked
               else "hm apply writes one from the probe")
        lines.append(report.line("config", "missing", detail, "host", fix))
    unexpected = list(probe.stray_folders(paths, declared))
    for key in config.unknown_keys(data):
        unexpected.append(f"config key {key} is not known to this skill and was ignored")
    for park in state.dead_parks(declared, data):
        unexpected.append(f"parked check {park} names nothing in the declared state")
    if len(pathlib.Path(paths["agents_root"]).parts) < 2:
        unexpected.append(f"agents root {paths['agents_root']} looks too shallow to hold one folder per agent")
    exit_code = 1 if [item for item in lines if item.status in report.BAD] else 0
    return Context(declared, data, error, paths, lines, unexpected, exit_code)

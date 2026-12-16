#!/usr/bin/env python3
"""Configure this skill on this host.

Setup probes first. A local ComfyUI at http://127.0.0.1:8188 is saved as the
target `local` when it answers /system_stats. Otherwise setup asks once for the
server base URL; store it with --url. Existing config is kept, and more servers
join as named targets. Secrets are never written here: --header maps a header
to the name of an environment variable that holds its value at call time.

    python3 scripts/setup.py
    python3 scripts/setup.py --url https://comfy.example.com --name gpu
    python3 scripts/setup.py --url https://comfy.example.com --header CF-Access-Client-Id=MY_CLIENT_ID
    python3 scripts/setup.py --shared-root PATH
    python3 scripts/setup.py --json

The config is written to
<Shared>/openbot-config/skills/comfyui-server-access/config.json and the
ownership manifest beside it. Exit 0 configured, 2 one answer needed, 1 error
or bad usage.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import config  # noqa: E402

LOCAL_URL = "http://127.0.0.1:8188"
TARGET_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class Parser(argparse.ArgumentParser):
    """Bad usage is a general error (exit 1); exit 2 means an answer is needed."""

    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def emit(args, result, line):
    print(json.dumps(result) if args.json else line)


def probe_local(url=LOCAL_URL, timeout=1.5):
    """Return True when the local server answers /system_stats with a JSON object."""
    try:
        req = urllib.request.Request(
            f"{url}/system_stats",
            headers={"Accept": "application/json", "User-Agent": "comfyui-server-access/0.1"},
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read(65536).decode("utf-8", errors="replace"))
        return resp.status == 200 and isinstance(data, dict)
    except Exception:
        return False


def parse_headers(items):
    headers = {}
    for item in items or []:
        header, sep, env_name = item.partition("=")
        header = header.strip()
        env_name = env_name.strip()
        if not sep or not header or not ENV_NAME.match(env_name):
            raise ValueError(
                f"--header expects HEADER=ENV_VAR_NAME, got {item!r}"
            )
        if "\r" in header or "\n" in header:
            raise ValueError(f"invalid header name: {header!r}")
        headers[header] = env_name
    return headers


def store_target(values, name, url, note, headers, make_default):
    if not TARGET_NAME.match(name):
        raise ValueError(f"target name must use letters, digits, dot, dash or underscore: {name!r}")
    existing = values["targets"].get(name)
    entry = dict(existing) if isinstance(existing, dict) else {}
    entry["url"] = url
    if note is not None:
        entry["note"] = note
    elif "note" not in entry:
        entry["note"] = ""
    current_headers = entry.get("headers_from_keys")
    merged_headers = dict(current_headers) if isinstance(current_headers, dict) else {}
    merged_headers.update(headers)
    entry["headers_from_keys"] = merged_headers
    values["targets"][name] = entry
    if make_default or not values.get("default_target") or values["default_target"] not in values["targets"]:
        values["default_target"] = name
    return values


def main(argv):
    parser = Parser(description="Configure ComfyUI server targets for this host.")
    parser.add_argument("--shared-root",
                        help="the host's Shared folder, holding openbot-config")
    parser.add_argument("--url", help="ComfyUI server base URL, for example http://127.0.0.1:8188")
    parser.add_argument("--name", help="target name to write (default: local)")
    parser.add_argument("--note", help="short note stored beside the target URL")
    parser.add_argument("--header", action="append", default=[], metavar="HEADER=ENV_NAME",
                        help="send this HTTP header from the named environment variable (repeatable)")
    parser.add_argument("--default", action="store_true", help="make this target the default")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    if args.shared_root:
        shared = pathlib.Path(args.shared_root).expanduser()
        os.environ["OPENBOT_SKILLS_HOME"] = str(shared / "openbot-config")
    try:
        path = config.config_path()
    except config.ConfigMissing as exc:
        ask = (f"ASK: where is this host's Shared folder? ({exc}). "
               "Run `python3 scripts/setup.py --shared-root <Shared path>` with the answer.")
        emit(args, {"status": "shared_root_needed", "ask": ask[5:]}, ask)
        return 2

    try:
        values = config.merge(config.read_raw(path))
    except config.ConfigMissing as exc:
        print(f"config exists but is unusable: {exc}")
        return 1

    if not args.url and (args.header or args.note is not None or args.default):
        print("error: --header, --note and --default need --url for the target")
        return 1

    try:
        headers = parse_headers(args.header)
    except ValueError as exc:
        print(f"error: {exc}")
        return 1

    if args.url:
        url = config.normalise_url(args.url)
        if not url:
            print(f"not an http(s) base URL: {args.url}")
            return 1
        name = (args.name or "local").strip()
        try:
            store_target(values, name, url, args.note, headers, args.default)
        except ValueError as exc:
            print(f"error: {exc}")
            return 1
        written = config.save(values)
        config.write_manifest()
        result = {
            "status": "written",
            "target": name,
            "url": url,
            "default_target": values["default_target"],
            "config": str(written),
        }
        emit(args, result, f"written: {name} -> {url}  ({written})")
        return 0

    if values["targets"]:
        default = values.get("default_target") or next(iter(values["targets"]))
        entry = values["targets"].get(default) if isinstance(values["targets"].get(default), dict) else {}
        result = {
            "status": "configured",
            "default_target": default,
            "url": (entry or {}).get("url"),
            "targets": sorted(values["targets"]),
            "config": str(path),
            "source": str(path),
        }
        emit(args, result, f"configured: {default} -> {(entry or {}).get('url')}  ({path})")
        return 0

    name = (args.name or "local").strip()
    env_url = (os.environ.get("COMFYUI_URL") or "").strip()
    source = ""
    url = ""
    if env_url:
        url = config.normalise_url(env_url)
        if not url:
            print("COMFYUI_URL is not a valid http(s) base URL")
            return 1
        source = "COMFYUI_URL"
    elif probe_local():
        url = LOCAL_URL
        source = "probe"
    if not url:
        ask = ("ASK: the ComfyUI server base URL, for example http://127.0.0.1:8188. "
               "Run: python3 scripts/setup.py --url <base-url> [--name <target>]")
        emit(args, {"status": "url_needed", "ask": ask[5:]}, ask)
        return 2

    try:
        store_target(values, name, url, None, headers, True)
    except ValueError as exc:
        print(f"error: {exc}")
        return 1
    written = config.save(values)
    config.write_manifest()
    result = {
        "status": "written",
        "target": name,
        "url": url,
        "default_target": values["default_target"],
        "config": str(written),
        "source": source,
    }
    line = f"written: {name} -> {url}  ({source}; {written})"
    emit(args, result, line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

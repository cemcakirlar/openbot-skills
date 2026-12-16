#!/usr/bin/env python3
"""Self-test for uninstall.py in an isolated fake OpenBot tree.

    python3 scripts/selftest.py

Scratch work goes under the shared openbot-config host temp folder and is
removed in a finally step. Exit 0 passed, 1 failed, 2 no shared root found.
"""

import json
import os
import pathlib
import shutil
import subprocess
import sys
import uuid

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import uninstall  # noqa: E402


def run(base_shared, fake_shared, fake_agents, *args):
    env = dict(os.environ)
    env["OPENBOT_SKILLS_HOME"] = str(fake_shared)
    env["OPENBOT_AGENTS_ROOT"] = str(fake_agents)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, str(HERE / "uninstall.py"), *args],
        env=env, capture_output=True, text=True, timeout=20,
    )


def main():
    try:
        base = uninstall.config_home()
    except uninstall.RootMissing as exc:
        print(f"selftest needs a shared root: {exc}")
        return 2
    run_dir = base / "host" / "temp" / "uninstall-managed-skill" / f"selftest-{uuid.uuid4().hex[:8]}"
    fake_config = run_dir / "openbot-config"
    fake_shared = run_dir / "Shared"
    fake_agents = run_dir / "Agents"
    try:
        fake_shared.mkdir(parents=True)
        agent_skill = fake_agents / "agent-one" / ".agents" / "skills"
        for slug in ("demo-skill", "unregistered-skill"):
            folder = agent_skill / slug
            folder.mkdir(parents=True)
            (folder / "SKILL.md").write_text("---\nname: " + slug + "\n---\n", encoding="utf-8")
            (folder / "config.example.json").write_text("{}\n", encoding="utf-8")
        (fake_agents / "agent-one" / "scripts").mkdir(parents=True)
        (fake_agents / "agent-one" / "scripts" / "demo-skill-gate.sh").write_text(
            "#!/bin/sh\n# demo-skill\n", encoding="utf-8")

        (fake_config / "host").mkdir(parents=True)
        (fake_config / "host" / "directives.md").write_text("# Rules\n", encoding="utf-8")
        demo = fake_config / "skills" / "demo-skill"
        for rel, body in {
            "config.json": "{}\n",
            "state/keep.txt": "state\n",
            "temp/run/x.txt": "temp\n",
            "manifest.json": json.dumps({
                "schema_version": 1, "slug": "demo-skill",
                "registered_at": "2026-01-01T00:00:00Z",
                "owned": ["config.json", "state", "temp"],
                "shared_refs": ["host/directives.md"],
                "routine_patterns": ["demo-skill"],
            }),
        }.items():
            path = demo / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        orphan = fake_config / "skills" / "orphan-skill"
        orphan.mkdir(parents=True)
        (orphan / "config.json").write_text("{}\n", encoding="utf-8")
        unregistered = fake_config / "skills" / "unregistered-skill"
        unregistered.mkdir(parents=True)
        (unregistered / "config.json").write_text("{}\n", encoding="utf-8")
        bad = fake_config / "skills" / "bad-skill"
        bad.mkdir(parents=True)
        (bad / "manifest.json").write_text(json.dumps({
            "schema_version": 1, "slug": "bad-skill",
            "owned": ["../escape"], "shared_refs": [], "routine_patterns": ["bad-skill"],
        }), encoding="utf-8")

        result = run(fake_shared, fake_config, fake_agents, "--json", "list")
        assert result.returncode == 0, result.stderr
        listed = {item["slug"]: item for item in json.loads(result.stdout)["skills"]}
        assert listed["demo-skill"]["status"] == "registered", listed
        assert listed["orphan-skill"]["status"] == "orphan", listed
        assert listed["unregistered-skill"]["status"] == "unregistered", listed
        assert "demo-skill" in listed["demo-skill"]["routine_candidates"][0]

        result = run(fake_shared, fake_config, fake_agents, "uninstall", "demo-skill")
        assert result.returncode == 0, result.stderr
        assert "would remove" in result.stdout
        assert demo.is_dir(), "dry run must not delete"

        result = run(fake_shared, fake_config, fake_agents, "uninstall", "demo-skill", "--yes")
        assert result.returncode == 0, result.stderr
        assert not demo.exists()
        assert (fake_config / "host" / "directives.md").is_file()
        assert orphan.is_dir() and unregistered.is_dir()

        result = run(fake_shared, fake_config, fake_agents, "uninstall", "orphan-skill", "--yes")
        assert result.returncode == 0, result.stderr
        assert not orphan.exists()
        assert unregistered.is_dir()

        result = run(fake_shared, fake_config, fake_agents, "uninstall", "../host", "--yes")
        assert result.returncode == 1
        assert (fake_config / "host" / "directives.md").is_file()

        result = run(fake_shared, fake_config, fake_agents, "uninstall", "bad-skill", "--yes")
        assert result.returncode == 1
        assert bad.is_dir()

        print("selftest ok: list statuses, dry run, --yes removal, orphan removal, path and manifest guards")
        return 0
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)
        parent = run_dir.parent
        if parent.is_dir() and not any(parent.iterdir()):
            parent.rmdir()
        host_temp = parent.parent
        if host_temp.name == "temp" and host_temp.is_dir() and not any(host_temp.iterdir()):
            try:
                host_temp.rmdir()
            except OSError:
                pass


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.exit(main())

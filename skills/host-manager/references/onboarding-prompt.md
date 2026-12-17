# New-host values

`bin/hm onboard --host <name>` fills this template from the live config and
prints it. The ordered steps live in the repository README, section
"First clone on an OpenBot host". This file only carries the values a
configured host already knows. Paste the printed block to a new agent so it
does not have to ask for them. Rendering writes nothing on this host, and no
host name lives in this file: every value comes from the command line or the
config.

1. `hm onboard --host <name>` uses the host slug you name, or `host_name` from
   the config when it is set. A container id is refused.
2. `{{config_path}}` is this host's config path, so the new agent can see the
   layout. It writes its own config with setup, under its own shared root.
3. `{{shared_root}}`, `{{hosts_repo}}` and `{{hosts_remote}}` come from the
   config. The template never names a target host.

<!-- template:start -->
Follow "First clone on an OpenBot host" in the openbot-skills README. These values are already known on this host:

- host: {{host}}
- config path: {{config_path}}
- shared root: {{shared_root}}
- hosts remote: {{hosts_remote}} (repository {{hosts_repo}})
<!-- template:end -->

# Host paths

This skill runs against a remote OpenBot host container, not against folders on
the machine that runs it. The one path inside that container is the persistent
data volume, named once here and read from the config key `container_work_dir`.
Helper scripts, the one-time claim and command output are written there for the
length of one call and removed by the caller as soon as the call ends.

allow /data  key container_work_dir  why work folder inside the remote OpenBot host container

"""Verify flow: report this host against the declared state.

The host is never changed. The report itself is appended to a history file, so
a dashboard or a routine can read the last run without probing again.
"""

import sys

import check
import config
import journal
import report


def run(opts):
    try:
        context = check.collect()
    except config.ConfigMissing as exc:
        print(f"host-manager verify\n  no config on this machine: {exc}\n"
              "  run python3 scripts/setup.py once, then verify again\n\nexit 2")
        return 2
    payload = report.as_json(
        context.lines, context.unexpected, context.exit_code,
        context.declared_version, context.accepted_version,
    )
    written = None
    warning = ""
    if not opts.get("no_record") and not opts.get("dry_run"):
        try:
            _, written = journal.append(payload)
        except OSError as exc:
            warning = f"history not written: {exc}"
    if opts.get("json"):
        print(report.dump(payload))
        if warning:
            print(warning, file=sys.stderr)
        return context.exit_code
    header = f"host-manager verify: declared v{context.declared_version}, this host accepted v{context.accepted_version}"
    print(report.render(context.lines, context.unexpected, header))
    if written:
        print(f"\nrecorded {written}")
    if warning:
        print(warning)
    print(f"\nexit {context.exit_code}")
    return context.exit_code

"""Verify flow: report this host against the declared state. Writes nothing."""

import check
import report


def run(opts):
    context = check.collect()
    payload = report.as_json(
        context.lines, context.unexpected, context.exit_code,
        context.declared_version, context.accepted_version,
    )
    if opts.get("json"):
        print(report.dump(payload))
        return context.exit_code
    header = f"host-manager verify: declared v{context.declared_version}, this host accepted v{context.accepted_version}"
    print(report.render(context.lines, context.unexpected, header))
    if context.config_error:
        print(f"\nno config yet: {context.config_error}")
    print(f"\nexit {context.exit_code}")
    return context.exit_code

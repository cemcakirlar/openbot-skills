"""The one report shape: three sections, one lane per line.

DECLARED   what the declared state asks for and the machine has
DRIFT      what differs, with the lane that owns the fix
UNEXPECTED things on the host or in the config that nobody declared
"""

import json
from collections import namedtuple

Line = namedtuple("Line", "id status detail lane fix")

OK = ("ok", "info")
BAD = ("missing", "behind", "drift", "unverified")


def line(id, status, detail="", lane="host", fix=""):
    return Line(id=id, status=status, detail=detail, lane=lane, fix=fix)


def split(lines, unexpected):
    declared = [item for item in lines if item.status in OK]
    drift = [item for item in lines if item.status in BAD]
    return declared, drift, unexpected


def width(lines):
    return max((len(item.id) for item in lines), default=0)


def render(lines, unexpected, header=""):
    declared, drift, unexpected = split(lines, unexpected)
    pad = width(lines) + 2
    out = []
    if header:
        out.append(header)
    out.append("DECLARED")
    if not declared:
        out.append("  none")
    for item in declared:
        out.append(f"  {item.id:<{pad}}{item.detail}")
    out.append("DRIFT")
    if not drift:
        out.append("  none")
    for item in drift:
        tail = f"  -> {item.lane}"
        out.append(f"  {item.id:<{pad}}{item.detail}{tail}")
        if item.fix:
            out.append(f"  {'':<{pad}}fix: {item.fix}")
    out.append("UNEXPECTED")
    if not unexpected:
        out.append("  none")
    for item in unexpected:
        out.append(f"  {item}")
    return "\n".join(out)


def as_json(lines, unexpected, exit_code, declared_version, accepted_version):
    declared, drift, _ = split(lines, unexpected)
    return {
        "status": "ok" if exit_code == 0 else "drift",
        "exit": exit_code,
        "declared_version": declared_version,
        "accepted_version": accepted_version,
        "counts": {"ok": len(declared), "drift": len(drift), "unexpected": len(unexpected)},
        "declared": [item._asdict() for item in declared],
        "drift": [item._asdict() for item in drift],
        "unexpected": unexpected,
    }


def dump(payload):
    return json.dumps(payload, indent=2, sort_keys=False)

"""Check a host file against the schema the hosts repository carries.

The shape of a host file is one contract, so it stays in the repository and this
module reads it instead of holding a second copy that would drift. The subset is
small on purpose: type, const, enum, required, properties,
additionalProperties, items, pattern, minLength and minimum. Anything richer
would need a library this skill does not carry.

    schema.load(repo)          -> the contract, or SchemaMissing
    schema.problems(doc, spec) -> [] when the document matches
"""

import json
import pathlib
import re

TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "integer": int,
    "number": (int, float),
    "boolean": bool,
}


class SchemaMissing(Exception):
    pass


def load(repo):
    """The schema in a hosts repository clone. Never a fallback copy."""
    path = pathlib.Path(repo) / "schema" / "host.schema.json"
    if not path.is_file():
        raise SchemaMissing(f"no schema/host.schema.json in {repo}, so there is no shape to check against")
    try:
        spec = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise SchemaMissing(f"{path} is not valid JSON: {exc}")
    if not isinstance(spec, dict) or spec.get("type") != "object":
        raise SchemaMissing(f"{path} does not describe an object")
    return spec


def _fits(value, kind):
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == "boolean":
        return isinstance(value, bool)
    expected = TYPES.get(kind)
    if expected is None:
        return True
    if expected is bool:
        return isinstance(value, bool)
    return isinstance(value, expected)


def _label(where, name):
    return f"{where}.{name}" if where else name


def _say(where, text):
    return f"{where}: {text}" if where else text


def _check(value, spec, where, out):
    kind = spec.get("type")
    if kind and not _fits(value, kind):
        out.append(_say(where, f"is not {kind}"))
        return
    if "const" in spec and value != spec["const"]:
        out.append(_say(where, f"is {value!r}, must be {spec['const']!r}"))
    if "enum" in spec and value not in spec["enum"]:
        out.append(_say(where, f"is {value!r}, must be one of {spec['enum']}"))
    if isinstance(value, str):
        if "pattern" in spec and not re.search(spec["pattern"], value):
            out.append(_say(where, f"{value!r} does not match {spec['pattern']}"))
        if "minLength" in spec and len(value) < spec["minLength"]:
            out.append(_say(where, f"shorter than {spec['minLength']}"))
    if isinstance(value, int) and not isinstance(value, bool) and "minimum" in spec:
        if value < spec["minimum"]:
            out.append(_say(where, f"below {spec['minimum']}"))
    if isinstance(value, dict):
        for name in spec.get("required", []):
            if name not in value:
                out.append(_say(where, f"missing {name}"))
        props = spec.get("properties", {})
        for name in sorted(set(value) - set(props)):
            if spec.get("additionalProperties") is False:
                out.append(_say(where, f"unknown key {name}"))
        for name, child in props.items():
            if name in value and isinstance(child, dict):
                _check(value[name], child, _label(where, name), out)
    if isinstance(value, list):
        item = spec.get("items")
        if isinstance(item, dict):
            for index, entry in enumerate(value):
                _check(entry, item, f"{where}[{index}]", out)


def problems(document, spec):
    """Every place the document leaves the contract, in document order."""
    out = []
    _check(document, spec, "", out)
    return out

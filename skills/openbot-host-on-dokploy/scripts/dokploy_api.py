"""Thin client for the Dokploy panel API.

Only the calls this skill has actually used are in here. The panel address
comes from the config; the client names itself in the user agent because some
proxies refuse Python's default one.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "openbot-hostctl/1.0"


class ApiError(RuntimeError):
    def __init__(self, endpoint, status, body):
        self.endpoint = endpoint
        self.status = status
        self.body = body
        super().__init__(f"{endpoint}: HTTP {status} {body}")


class Api:
    def __init__(self, key=None, panel=None):
        if not panel:
            print("error: panel_url is missing; run python3 scripts/setup.py",
                  file=sys.stderr)
            raise SystemExit(2)
        self.panel = str(panel).rstrip("/")
        self.key = key or os.environ.get("DOKPLOY_API_KEY", "").strip()
        if not self.key:
            print("error: DOKPLOY_API_KEY is empty; resolve it from the OpenBot "
                  "vault (openbot.list_api_keys or openbot.request_api_key) or set "
                  "it in the environment of this command", file=sys.stderr)
            raise SystemExit(2)

    def _open(self, endpoint, data=None, params=None):
        url = f"{self.panel}/api/{endpoint}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        request = urllib.request.Request(url, data=data, method="POST" if data else "GET")
        request.add_header("x-api-key", self.key)
        request.add_header("user-agent", USER_AGENT)
        request.add_header("accept", "application/json")
        if data:
            request.add_header("content-type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=90) as response:
                raw = response.read().decode()
        except urllib.error.HTTPError as error:
            raise ApiError(endpoint, error.code, error.read().decode()[:400]) from None
        except urllib.error.URLError as error:
            raise SystemExit(f"{endpoint}: panel unreachable ({error.reason})") from None
        return json.loads(raw) if raw.strip() else {}

    def get(self, endpoint, **params):
        return self._open(endpoint, params=params)

    def post(self, endpoint, payload):
        return self._open(endpoint, data=json.dumps(payload).encode())


def resolve_project(api, wanted):
    projects = api.get("project.all")
    for project in projects:
        if project["projectId"] == wanted or project["name"].lower() == wanted.lower():
            return project
    names = ", ".join(f"{p['name']} ({p['projectId']})" for p in projects)
    raise SystemExit(f"no project matches '{wanted}'. On the panel: {names}")


def resolve_environment(project, wanted=None):
    environments = project.get("environments") or []
    if not environments:
        raise SystemExit(f"project '{project['name']}' has no environment")
    if wanted:
        for environment in environments:
            if environment["name"].lower() == wanted.lower() or environment["environmentId"] == wanted:
                return environment
        names = ", ".join(e["name"] for e in environments)
        raise SystemExit(f"no environment '{wanted}'. Present: {names}")
    for environment in environments:
        if environment.get("isDefault"):
            return environment
    return environments[0]


def resolve_provider(api, wanted=None):
    providers = api.get("github.githubProviders")
    if not providers:
        raise SystemExit("no GitHub provider on this panel")
    if wanted:
        for provider in providers:
            if provider["githubId"] == wanted or provider["gitProvider"]["name"].lower() == wanted.lower():
                return provider
        names = ", ".join(p["gitProvider"]["name"] for p in providers)
        raise SystemExit(f"no GitHub provider '{wanted}'. Present: {names}")
    if len(providers) == 1:
        return providers[0]
    names = ", ".join(p["gitProvider"]["name"] for p in providers)
    raise SystemExit(f"several GitHub providers, pass --provider. Present: {names}")


def find_compose(project, name):
    for environment in project.get("environments") or []:
        for compose in environment.get("compose") or []:
            if compose.get("name", "").lower() == name.lower():
                return compose
    return None


def compose_names(project):
    return [c.get("name", "").lower()
            for environment in project.get("environments") or []
            for c in environment.get("compose") or []]

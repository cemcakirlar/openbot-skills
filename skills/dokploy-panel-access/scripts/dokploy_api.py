"""Thin client for the Dokploy panel API used by dokploy-panel-access.

The panel address comes from this skill's config (or DOKPLOY_URL) and the API
key from DOKPLOY_API_KEY in the environment. The client names itself in the
user agent because some proxies refuse Python's default one.

Exit codes are decided by the caller; a missing panel address or key raises
ConfigNeeded so the CLI can exit 2 with the secure next step.
"""

import json
import os
import urllib.error
import urllib.parse
import urllib.request

import config

USER_AGENT = "openbot-dokploy-panel-access/1.0"


class ConfigNeeded(RuntimeError):
    """The panel address or the vault key is missing; exit 2 from the CLI."""


class Unreachable(RuntimeError):
    """The panel could not be reached; exit 1 from the CLI."""


class ApiError(RuntimeError):
    def __init__(self, endpoint, status, body):
        self.endpoint = endpoint
        self.status = status
        self.body = body
        super().__init__(f"{endpoint}: HTTP {status} {body}")


class Api:
    def __init__(self, key=None, panel=None):
        if not panel:
            try:
                panel = config.load()["panel_url"]
            except config.ConfigMissing as exc:
                raise ConfigNeeded(
                    f"config is missing or incomplete ({exc}); "
                    "run: python3 scripts/setup.py") from None
        self.panel = str(panel).rstrip("/")
        self.key = key or os.environ.get("DOKPLOY_API_KEY", "").strip()
        if not self.key:
            raise ConfigNeeded(
                "DOKPLOY_API_KEY is empty; resolve it from the OpenBot vault "
                "(openbot.list_api_keys or openbot.request_api_key) or set it in "
                "the environment of this command")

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
            raise Unreachable(f"{endpoint}: panel unreachable ({error.reason})") from None
        return json.loads(raw) if raw.strip() else {}

    def get(self, endpoint, **params):
        return self._open(endpoint, params=params)

    def post(self, endpoint, payload):
        return self._open(endpoint, data=json.dumps(payload).encode())

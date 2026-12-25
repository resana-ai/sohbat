"""Sohbat's manifest asks Core for the scopes its calls need, and only those.

Core checks a scope on every Platform API route (``resana_core/scopes.py``: 403
``insufficient_scope`` without it, and a route missing from the table is refused). The services call
Core with the ``sohbat-api`` service token, which asks for ``platform``: every core scope the client
lists in ``deploy/resana/product.yaml``. These tests read each call of the platform client, look its
route up in Core's own table (a snapshot in ``tests/data``) and hold the manifest to it.
"""

import ast
import importlib.util
import re
from functools import cache
from pathlib import Path
from types import ModuleType

import yaml

REPO = Path(__file__).resolve().parents[4]
CLIENT_FILES = [
    REPO / "apps" / "api" / "src" / "sohbat_api" / "platform" / "http.py",
    REPO / "packages" / "py-common" / "src" / "sohbat_common" / "ai.py",
    REPO / "packages" / "py-common" / "src" / "sohbat_common" / "speech.py",
]
MANIFEST = REPO / "deploy" / "resana" / "product.yaml"
CORE_SCOPES = Path(__file__).resolve().parents[1] / "data" / "core_scopes.py"
METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE"}


@cache
def core_scopes() -> ModuleType:
    spec = importlib.util.spec_from_file_location("core_scopes_snapshot", CORE_SCOPES)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _template(node: ast.expr) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(
            str(part.value) if isinstance(part, ast.Constant) else "{}" for part in node.values
        )
    return None


def platform_calls() -> list[tuple[str, str]]:
    """Every ``_call(method, path)`` and ``client.request(method, path)`` of the platform clients:
    (method, path with ``{}`` for each formatted part)."""
    calls: list[tuple[str, str]] = []
    for file in CLIENT_FILES:
        for node in ast.walk(ast.parse(file.read_text())):
            if not (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr in {"_call", "request"}
                and len(node.args) >= 2
            ):
                continue
            method = node.args[0]
            if not (isinstance(method, ast.Constant) and str(method.value) in METHODS):
                continue
            template = _template(node.args[1])
            assert template is not None, f"{file.name} line {node.lineno}: a literal path"
            calls.append((str(method.value), template))
    return calls


def route_of(method: str, path: str) -> tuple[str, tuple[str, ...]] | None:
    scopes = core_scopes()
    probe = path.split("?")[0].replace("{}", "x")
    matches = []
    for (table_method, route), needed in scopes.ROUTE_SCOPES.items():
        pattern = re.sub(r"\{\w+:path\}", ".+", route.removeprefix(scopes.PREFIX))
        pattern = re.sub(r"\{\w+\}", "[^/]+", pattern)
        if table_method == method and re.fullmatch(pattern, probe):
            matches.append((route, needed))
    return min(matches, key=lambda m: m[0].count("{")) if matches else None


def client_scopes(client_id: str) -> list[str]:
    manifest = yaml.safe_load(MANIFEST.read_text())
    (client,) = [c for c in manifest["oidc_clients"] if c["client_id"] == client_id]
    return [str(s) for s in client["scopes"]]


def test_the_clients_make_calls() -> None:
    assert len(platform_calls()) > 20


def test_every_platform_call_is_a_route_core_knows() -> None:
    unknown = [call for call in platform_calls() if route_of(*call) is None]
    assert not unknown, f"Core refuses routes missing from its table: {unknown}"


def test_sohbat_api_holds_the_scope_of_every_call() -> None:
    scopes = core_scopes()
    held = scopes.held(scopes.defaults(client_scopes("sohbat-api")))
    short = {
        f"{method} {path}": route[1]
        for method, path in platform_calls()
        if (route := route_of(method, path)) and not set(route[1]) <= held
    }
    assert not short, f"sohbat-api would get 403 insufficient_scope: {short}"


def test_sohbat_api_lists_no_core_scope_it_does_not_use() -> None:
    scopes = core_scopes()
    needed = {s for call in platform_calls() if (route := route_of(*call)) for s in route[1]}
    listed = scopes.listed(client_scopes("sohbat-api"))
    unused = [s for s in listed if not scopes.implied(s) & needed]
    assert not unused, f"listed but never called: {unused}"
    broader = [
        s
        for s in listed
        if s.endswith(":write") and s not in needed and s.replace(":write", ":read") in needed
    ]
    assert not broader, f"a :read is enough for {broader}"


def test_the_web_client_never_gets_staff_scopes_by_default() -> None:
    scopes = core_scopes()
    listed = client_scopes("sohbat-web")
    assert "core.admin" not in scopes.defaults(listed)
    assert "core.admin" not in scopes.listed(listed)


def test_the_manifest_names_only_core_scopes_core_knows() -> None:
    scopes = core_scopes()
    for client in ("sohbat-api", "sohbat-web"):
        for scope in client_scopes(client):
            if scope.startswith("core."):
                assert scope in scopes.CORE_SCOPES, scope

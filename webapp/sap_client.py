"""A real OData client, with the mock SAP store as the offline fallback.

Why this exists
---------------
The app talks to SAP through one narrow surface: three read-only entity sets
(Assets, Teams, Materials) and the maintenance-order draft set with an approve
action. Until now that surface was served entirely by the in-memory mock. This
module adds the other side of it: a client that speaks OData V2/V4 over HTTPS,
discovers the service from `$metadata`, and can be pointed at any SAP gateway
(or an SAP BTP trial service) with three environment variables:

    ROADGUARD_SAP_BASE_URL   e.g. https://my-trial.hana.ondemand.com
    ROADGUARD_SAP_SERVICE    e.g. /sap/opu/odata/sap/ZROADGUARD_SRV
    ROADGUARD_SAP_USER / ROADGUARD_SAP_PASSWORD   (basic auth, optional)
    ROADGUARD_SAP_TOKEN      (bearer token, wins over basic auth)

When no base URL is set, or when the service cannot be reached or does not
expose the entity sets the app needs, every call falls through to the mock and
says so in the response (`backend`). Nothing in the app claims to be connected
to SAP until `backend` reads `odata`.

Honesty note: this client has been tested against recorded OData responses, not
against a live SAP system. SAP's BTP trial environment was offline when this was
written (their own notice), so the first live call has not happened yet.
"""
from __future__ import annotations

import base64
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, List, Optional, Tuple
from xml.etree import ElementTree as ET

NS = {
    "edmx": "http://schemas.microsoft.com/ado/2007/06/edmx",
    "edm": "http://schemas.microsoft.com/ado/2008/09/edm",
    "edm4": "http://docs.oasis-open.org/odata/ns/edm",
}

REQUIRED_ENTITY_SETS = ("Assets", "Teams", "Materials")


class ODataError(RuntimeError):
    """A call to the OData service failed, or the service does not fit the app."""


def _auth_header(user: Optional[str], password: Optional[str], token: Optional[str]) -> Dict[str, str]:
    if token:
        return {"Authorization": f"Bearer {token}"}
    if user:
        raw = f"{user}:{password or ''}".encode("utf-8")
        return {"Authorization": "Basic " + base64.b64encode(raw).decode("ascii")}
    return {}


def http_fetch(url: str, headers: Dict[str, str], timeout: float = 10.0) -> Tuple[int, str]:
    """The one network call in this module; injectable so tests need no network."""
    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:  # a status we can still interpret
        return exc.code, exc.read().decode("utf-8", "replace")


class ODataClient:
    """Minimal OData V2/V4 client: metadata discovery, list, get, create."""

    def __init__(self, base_url: str, service: str = "", user: Optional[str] = None,
                 password: Optional[str] = None, token: Optional[str] = None,
                 fetch: Callable[..., Tuple[int, str]] = http_fetch, timeout: float = 10.0):
        self.base_url = base_url.rstrip("/")
        self.service = service.strip("/")
        self.timeout = timeout
        self.fetch = fetch
        self.headers = {"Accept": "application/json",
                        **_auth_header(user, password, token)}

    # -- URLs -------------------------------------------------------------
    def service_url(self, path: str = "") -> str:
        parts = [self.base_url]
        if self.service:
            parts.append(self.service)
        if path:
            parts.append(path.lstrip("/"))
        return "/".join(p.rstrip("/") for p in parts if p)

    # -- primitives -------------------------------------------------------
    def _get(self, path: str, params: Optional[Dict[str, Any]] = None) -> str:
        url = self.service_url(path)
        if params:
            url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        status, body = self.fetch(url, self.headers, self.timeout)
        if status >= 400:
            raise ODataError(f"GET {url} -> {status}: {body[:200]}")
        return body

    # -- discovery --------------------------------------------------------
    def metadata(self) -> Dict[str, Any]:
        """Parse `$metadata` into the entity sets this service exposes."""
        xml = self._get("$metadata")
        try:
            root = ET.fromstring(xml)
        except ET.ParseError as exc:
            raise ODataError(f"$metadata is not XML: {exc}") from exc

        entity_types: Dict[str, Dict[str, Any]] = {}
        for et in root.iter():
            if et.tag.endswith("EntityType"):
                name = et.attrib.get("Name", "")
                # PropertyRef sits inside <Key>, so walk the subtree, not just children
                keys = [k.attrib.get("Name") for k in et.iter()
                        if k.tag.endswith("PropertyRef")]
                entity_types[name] = {"keys": [k for k in keys if k]}

        sets: Dict[str, Dict[str, Any]] = {}
        for es in root.iter():
            if es.tag.endswith("EntitySet"):
                name = es.attrib.get("Name", "")
                etype = es.attrib.get("EntityType", "").split(".")[-1]
                sets[name] = {"entity_type": etype,
                              "keys": entity_types.get(etype, {}).get("keys", [])}
        if not sets:
            raise ODataError("$metadata declares no entity sets")
        return {"entity_sets": sets, "entity_types": entity_types, "version": self._version(xml)}

    @staticmethod
    def _version(xml: str) -> str:
        return "4.0" if "ODataService" in xml and "Version=\"4.0\"" in xml else "2.0"

    def require(self, names=REQUIRED_ENTITY_SETS) -> Dict[str, Any]:
        """Metadata, but fail loudly if the app's entity sets are missing."""
        meta = self.metadata()
        missing = [n for n in names if n not in meta["entity_sets"]]
        if missing:
            raise ODataError("service is missing entity sets: " + ", ".join(missing))
        return meta

    # -- reads ------------------------------------------------------------
    @staticmethod
    def _unwrap(body: str) -> List[Dict[str, Any]]:
        """OData V2 wraps in {"d":{"results":[...]}}, V4 in {"value":[...]}."""
        payload = json.loads(body)
        if isinstance(payload, dict):
            if "d" in payload:
                d = payload["d"]
                return d.get("results", d) if isinstance(d, dict) else d
            if "value" in payload:
                return payload["value"]
        return payload if isinstance(payload, list) else [payload]

    def list_entities(self, name: str, top: Optional[int] = None,
                      filter_: Optional[str] = None) -> List[Dict[str, Any]]:
        params = {"$top": top, "$filter": filter_,
                  "$format": "json" if self._version("") == "2.0" else None}
        return self._unwrap(self._get(name, params))

    def get_entity(self, name: str, keys: Dict[str, Any]) -> Dict[str, Any]:
        key = ",".join(f"{k}='{v}'" for k, v in keys.items())
        rows = self._unwrap(self._get(f"{name}({key})"))
        return rows[0] if rows else {}

    # -- writes -----------------------------------------------------------
    def create_entity(self, name: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = self.service_url(name)
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, method="POST",
                                     headers={**self.headers, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as exc:
            raise ODataError(f"POST {url} -> {exc.code}: {exc.read()[:200]!r}") from exc


class SapGateway:
    """The app's SAP surface: real OData when configured and healthy, else the mock.

    Every response carries `backend`, so the UI and the audit trail can say which
    one answered. A configured but unhealthy service falls back on the first
    call and is remembered, rather than retried on every request.
    """

    def __init__(self, mock, client: Optional[ODataClient] = None):
        self.mock = mock
        self.client = client
        self.failure: Optional[str] = None
        self._checked = False

    # -- construction -----------------------------------------------------
    @classmethod
    def from_env(cls, mock) -> "SapGateway":
        base = os.environ.get("ROADGUARD_SAP_BASE_URL")
        if not base:
            return cls(mock, None)
        client = ODataClient(
            base_url=base,
            service=os.environ.get("ROADGUARD_SAP_SERVICE", ""),
            user=os.environ.get("ROADGUARD_SAP_USER"),
            password=os.environ.get("ROADGUARD_SAP_PASSWORD"),
            token=os.environ.get("ROADGUARD_SAP_TOKEN"),
        )
        return cls(mock, client)

    # -- state ------------------------------------------------------------
    @property
    def backend(self) -> str:
        return "odata" if (self.client is not None and self.failure is None) else "mock"

    def health(self) -> Dict[str, Any]:
        """One metadata call, cached: is the real service usable?"""
        if self.client is None:
            return {"backend": "mock", "reason": "no base URL configured"}
        if not self._checked:
            try:
                meta = self.client.require()
                self.meta = meta
            except ODataError as exc:
                self.failure = str(exc)
            self._checked = True
        return {"backend": self.backend,
                "reason": self.failure or "service exposes the required entity sets",
                "entity_sets": sorted(getattr(self, "meta", {}).get("entity_sets", {}))}

    # -- calls ------------------------------------------------------------
    def _real(self) -> bool:
        return self.health()["backend"] == "odata"

    def assets(self) -> Dict[str, Any]:
        if self._real():
            return {"backend": "odata", "value": self.client.list_entities("Assets", top=5000)}
        return {"backend": "mock", **self.mock.assets()}

    def teams(self) -> Dict[str, Any]:
        if self._real():
            return {"backend": "odata", "value": self.client.list_entities("Teams")}
        return {"backend": "mock", **self.mock.teams()}

    def materials(self) -> Dict[str, Any]:
        if self._real():
            return {"backend": "odata", "value": self.client.list_entities("Materials")}
        return {"backend": "mock", **self.mock.materials()}

    def create_draft(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if self._real():
            return {"backend": "odata",
                    "d": self.client.create_entity("MaintenanceOrderDrafts", payload)}
        return {"backend": "mock", **self.mock.create_draft(payload)}

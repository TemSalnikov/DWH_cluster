from __future__ import annotations

import io
import zipfile
from typing import Any

import httpx
import yaml

from .config import settings


class SupersetAuthError(Exception):
    """Invalid credentials or expired token."""


class SupersetClient:
    """Minimal Superset API client for manifest sync and user ACL checks."""

    def __init__(
        self,
        base_url: str | None = None,
        username: str | None = None,
        password: str | None = None,
        access_token: str | None = None,
    ) -> None:
        self.base_url = (base_url or settings.superset_url).rstrip("/")
        self.username = username or settings.superset_username
        self.password = password or settings.superset_password
        self._token: str | None = access_token

    @classmethod
    def from_token(cls, access_token: str, base_url: str | None = None) -> SupersetClient:
        return cls(base_url=base_url, access_token=access_token)

    def login(self) -> None:
        self.login_user()

    def login_user(self) -> str:
        """Authenticate and return access_token. Raises SupersetAuthError on bad creds."""
        username = (self.username or "").strip()
        password = self.password or ""
        if not username or not password:
            raise SupersetAuthError("Укажите логин и пароль")

        try:
            with httpx.Client(timeout=30.0) as client:
                resp = client.post(
                    f"{self.base_url}/api/v1/security/login",
                    json={
                        "username": username,
                        "password": password,
                        "provider": "db",
                        "refresh": True,
                    },
                )
        except httpx.HTTPError as exc:
            raise SupersetAuthError(f"Superset недоступен ({self.base_url}): {exc}") from exc

        if resp.status_code in (401, 403):
            raise SupersetAuthError("Неверный логин или пароль Superset")
        if resp.status_code >= 400:
            detail = resp.text[:300]
            raise SupersetAuthError(f"Ошибка входа в Superset ({resp.status_code}): {detail}")

        token = (resp.json() or {}).get("access_token")
        if not token:
            raise SupersetAuthError("Superset не вернул access_token")
        self._token = token
        self.username = username
        return token

    def _headers(self) -> dict[str, str]:
        if not self._token:
            self.login()
        assert self._token
        return {"Authorization": f"Bearer {self._token}"}

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        with httpx.Client(timeout=60.0) as client:
            resp = client.get(
                f"{self.base_url}{path}",
                headers=self._headers(),
                params=params,
            )
            if resp.status_code in (401, 403):
                raise SupersetAuthError("Сессия Superset недействительна или нет прав")
            resp.raise_for_status()
            return resp.json()

    def get_bytes(self, path: str, params: dict[str, Any] | None = None) -> bytes:
        with httpx.Client(timeout=120.0) as client:
            resp = client.get(
                f"{self.base_url}{path}",
                headers=self._headers(),
                params=params,
            )
            if resp.status_code in (401, 403):
                raise SupersetAuthError("Сессия Superset недействительна или нет прав")
            resp.raise_for_status()
            return resp.content

    def list_accessible_dashboard_ids(self, candidates: set[int] | None = None) -> set[int]:
        """
        Dashboard ids visible to the current token.
        Prefer /dashboard/ list; also merge chart.dashboards; probe candidates if needed.
        """
        known = self._list_dashboard_ids_from_api() | self._list_dashboard_ids_from_charts()
        if candidates:
            for dash_id in candidates - known:
                if self.probe_dashboard_access(dash_id):
                    known.add(dash_id)
            return known & candidates
        return known

    def probe_dashboard_access(self, dashboard_id: int) -> bool:
        """Best-effort access check for a single dashboard id (JWT-safe)."""
        with httpx.Client(timeout=45.0) as client:
            headers = self._headers()
            detail = client.get(
                f"{self.base_url}/api/v1/dashboard/{dashboard_id}",
                headers=headers,
            )
            if detail.status_code == 200:
                return True
            if detail.status_code in (401, 403):
                return False

            q = (
                f"(filters:!((col:id,opr:eq,value:{int(dashboard_id)})),"
                f"page:0,page_size:1)"
            )
            listed = client.get(
                f"{self.base_url}/api/v1/dashboard/",
                headers=headers,
                params={"q": q},
            )
            if listed.status_code == 200:
                rows = (listed.json() or {}).get("result") or []
                if any(int(r.get("id")) == int(dashboard_id) for r in rows if r.get("id") is not None):
                    return True
            if listed.status_code in (401, 403):
                return False

            exported = client.get(
                f"{self.base_url}/api/v1/dashboard/export/",
                headers=headers,
                params={"q": f"!({int(dashboard_id)})"},
            )
            if exported.status_code == 200 and len(exported.content) > 64:
                return True
            return False

    def _list_dashboard_ids_from_api(self) -> set[int]:
        ids: set[int] = set()
        page = 0
        while page <= 50:
            data = self.get("/api/v1/dashboard/", params={"q": f"(page:{page},page_size:100)"})
            batch = data.get("result") or []
            for item in batch:
                dash_id = item.get("id")
                if dash_id is not None:
                    ids.add(int(dash_id))
            if len(batch) < 100:
                break
            page += 1
        return ids

    def _list_dashboard_ids_from_charts(self) -> set[int]:
        ids: set[int] = set()
        page = 0
        while page <= 50:
            data = self.get("/api/v1/chart/", params={"q": f"(page:{page},page_size:100)"})
            batch = data.get("result") or []
            if not batch:
                break
            for chart in batch:
                for dash in chart.get("dashboards") or []:
                    dash_id = dash.get("id")
                    if dash_id is not None:
                        ids.add(int(dash_id))
            if len(batch) < 100:
                break
            page += 1
        return ids

    def export_dashboard_bundle(self, dashboard_id: int) -> dict[str, Any]:
        """
        Download dashboard export ZIP and parse dashboard/datasets/charts YAML.
        Endpoint works with JWT even when GET /dashboard/{id} returns 404.
        """
        raw = self.get_bytes(
            "/api/v1/dashboard/export/",
            params={"q": f"!({dashboard_id})"},
        )
        dashboards: list[dict[str, Any]] = []
        datasets: list[dict[str, Any]] = []
        charts: list[dict[str, Any]] = []
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            for name in zf.namelist():
                if not name.endswith((".yaml", ".yml")):
                    continue
                data = yaml.safe_load(zf.read(name)) or {}
                low = name.lower()
                if "/dashboards/" in low:
                    dashboards.append(data)
                elif "/datasets/" in low:
                    datasets.append(data)
                elif "/charts/" in low:
                    charts.append(data)
        if not dashboards:
            raise RuntimeError(f"В export ZIP нет дашборда id={dashboard_id}")
        return {
            "dashboard": dashboards[0],
            "datasets": datasets,
            "charts": charts,
        }

    def list_charts_for_dashboard(self, dashboard_id: int) -> list[dict[str, Any]]:
        """Dashboard list/detail may 404 for JWT; recover via chart.dashboards."""
        by_id: dict[int, dict[str, Any]] = {}
        page = 0
        while page <= 50:
            q = f"(page:{page},page_size:100)"
            data = self.get("/api/v1/chart/", params={"q": q})
            batch = data.get("result") or []
            if not batch:
                break
            for chart in batch:
                for dash in chart.get("dashboards") or []:
                    if dash.get("id") == dashboard_id:
                        by_id[chart["id"]] = chart
                        break
            if len(batch) < 100:
                break
            page += 1
        return list(by_id.values())

"""Minimal GridDB Cloud Web API client used by the load and analysis scripts.

On the free GridDB Cloud tier every operation is an authenticated HTTPS request
carrying JSON, so all we need is `requests`. Credentials come from a local .env.
"""
import base64
import os
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


class GridDBClient:
    def __init__(self):
        self.base = os.environ["GRIDDB_WEBAPI_URL"].rstrip("/")
        token = base64.b64encode(
            f'{os.environ["GRIDDB_USER"]}:{os.environ["GRIDDB_PASSWORD"]}'.encode()
        ).decode()
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Basic {token}",
                "Content-Type": "application/json",
                # GridDB Cloud sits behind an Azure WAF that blocks the default
                # "python-requests" User-Agent, so set a plain one.
                "User-Agent": "griddb-energy-analysis/1.0",
            }
        )

    def container_exists(self, name: str) -> bool:
        url = f"{self.base}/containers/{name}/info"
        return self.session.get(url, timeout=30).status_code == 200

    def create_timeseries(self, name: str, columns: list[tuple[str, str]]) -> bool:
        """Create a TIME_SERIES container. Returns False if it already exists."""
        if self.container_exists(name):
            return False
        body = {
            "container_name": name,
            "container_type": "TIME_SERIES",
            "rowkey": True,
            "columns": [{"name": n, "type": t} for n, t in columns],
        }
        self.session.post(f"{self.base}/containers", json=body, timeout=60).raise_for_status()
        return True

    def put_rows(self, name: str, rows: list[list], batch: int = 2000) -> None:
        """Bulk-insert rows in batches (one PUT per batch)."""
        url = f"{self.base}/containers/{name}/rows"
        for i in range(0, len(rows), batch):
            self.session.put(url, json=rows[i : i + batch], timeout=180).raise_for_status()

    def sql_select(self, statement: str) -> list:
        body = [{"type": "sql-select", "stmt": statement}]
        r = self.session.post(f"{self.base}/sql", json=body, timeout=180)
        r.raise_for_status()
        return r.json()

    def tql(self, name: str, statement: str) -> list:
        body = [{"name": name, "stmt": statement, "columns": []}]
        r = self.session.post(f"{self.base}/tql", json=body, timeout=180)
        r.raise_for_status()
        return r.json()

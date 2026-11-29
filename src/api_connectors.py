"""Authorised company data-source connectors (stubs).

Each connector is ready to be wired up once credentials are provided via
environment variables. No connector makes any live call without them —
calling fetch() with missing credentials raises a clear error.

Supported sources (documented in README):
    SAP, Oracle Financials, Zoho Books, QuickBooks

To add a new source: subclass BaseConnector, implement fetch(), and
register it in CONNECTORS.
"""
from __future__ import annotations
import os
from abc import ABC, abstractmethod
import pandas as pd

class BaseConnector(ABC):
    name: str = "base"
    required_env: tuple[str, ...] = ()

    def is_configured(self) -> bool:
        return all(os.environ.get(k) for k in self.required_env)

    def _require(self) -> None:
        missing = [k for k in self.required_env if not os.environ.get(k)]
        if missing:
            raise RuntimeError(
                f"{self.name} connector is not configured. "
                f"Set these environment variables: {', '.join(missing)}"
            )

    @abstractmethod
    def fetch(self) -> pd.DataFrame:  # pragma: no cover
        """Return a DataFrame with the 8 required expense columns."""

class SAPConnector(BaseConnector):
    name = "SAP"
    required_env = ("SAP_BASE_URL", "SAP_CLIENT_ID", "SAP_CLIENT_SECRET")
    def fetch(self) -> pd.DataFrame:
        self._require()
        raise NotImplementedError(
            "SAP connector stub. Implement fetch() against your SAP "
            "S/4HANA OData endpoint once credentials are set."
        )

class OracleConnector(BaseConnector):
    name = "Oracle Financials"
    required_env = ("ORACLE_BASE_URL", "ORACLE_USER", "ORACLE_PASSWORD")
    def fetch(self) -> pd.DataFrame:
        self._require()
        raise NotImplementedError("Oracle connector stub.")

class ZohoConnector(BaseConnector):
    name = "Zoho Books"
    required_env = ("ZOHO_CLIENT_ID", "ZOHO_CLIENT_SECRET", "ZOHO_REFRESH_TOKEN")
    def fetch(self) -> pd.DataFrame:
        self._require()
        raise NotImplementedError("Zoho Books connector stub.")

class QuickBooksConnector(BaseConnector):
    name = "QuickBooks"
    required_env = ("QBO_CLIENT_ID", "QBO_CLIENT_SECRET", "QBO_REALM_ID")
    def fetch(self) -> pd.DataFrame:
        self._require()
        raise NotImplementedError("QuickBooks connector stub.")

CONNECTORS = {
    "sap": SAPConnector(),
    "oracle": OracleConnector(),
    "zoho": ZohoConnector(),
    "quickbooks": QuickBooksConnector(),
}

def available_connectors() -> dict[str, bool]:
    return {name: c.is_configured() for name, c in CONNECTORS.items()}

def fetch_from(source: str) -> pd.DataFrame:
    key = source.lower()
    if key not in CONNECTORS:
        raise ValueError(f"Unknown source '{source}'. Available: {list(CONNECTORS)}")
    return CONNECTORS[key].fetch()

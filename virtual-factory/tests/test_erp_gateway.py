from __future__ import annotations

from dataclasses import replace

from integrations import erp as erp_module
from integrations.erp import ErpGateway


class _Response:
    def __init__(self, status_code: int, text: str, data: dict | None = None) -> None:
        self.status_code = status_code
        self.text = text
        self._data = data or {}

    def json(self) -> dict:
        return self._data


def _configured_settings(test_settings):
    return replace(
        test_settings,
        erpnext_api_key="fixed-key",
        erpnext_api_secret="fixed-secret",
    )


def test_customer_lookup_retries_transient_authentication_error(test_settings, monkeypatch):
    responses = [
        _Response(401, "frappe.exceptions.AuthenticationError"),
        _Response(200, "", {"data": {"name": "H Motors", "customer_name": "H Motors"}}),
    ]
    calls = []

    def fake_request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return responses.pop(0)

    monkeypatch.setattr(erp_module, "ERPNEXT_RETRY_DELAY_SEC", 0)
    monkeypatch.setattr(erp_module.requests, "request", fake_request)

    result = ErpGateway(_configured_settings(test_settings)).get_or_create_customer("H Motors")

    assert result == {"success": True, "name": "H Motors", "customer_name": "H Motors"}
    assert [call[0] for call in calls] == ["GET", "GET"]


def test_customer_lookup_returns_error_after_authentication_retries(test_settings, monkeypatch):
    def fake_request(method, url, **kwargs):
        del method, url, kwargs
        return _Response(401, "frappe.exceptions.AuthenticationError")

    monkeypatch.setattr(erp_module, "ERPNEXT_RETRY_ATTEMPTS", 2)
    monkeypatch.setattr(erp_module, "ERPNEXT_RETRY_DELAY_SEC", 0)
    monkeypatch.setattr(erp_module.requests, "request", fake_request)

    result = ErpGateway(_configured_settings(test_settings)).get_or_create_customer("H Motors")

    assert result["success"] is False
    assert "AuthenticationError" in result["error"]

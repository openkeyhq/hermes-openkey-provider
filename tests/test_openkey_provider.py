"""Offline tests: a loopback server stands in for OpenKey's /v1/models.

Run with the Python that has Hermes Agent installed:
    python -m pytest tests
"""

import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "openkey_provider", Path(__file__).resolve().parents[1] / "__init__.py"
)
plugin = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(plugin)

ROWS = [
    {"id": "openai/gpt-5-nano", "output_modalities": ["text"], "context_window": 400000,
     "capabilities": {"tools": True, "vision": True, "reasoning": True}},
    {"id": "anthropic/claude-3-haiku", "output_modalities": ["text"], "context_window": 200000,
     "capabilities": {"tools": True, "vision": True, "reasoning": False}},
    {"id": "perplexity/sonar", "output_modalities": ["text"], "capabilities": {"tools": False}},
    {"id": "google/gemini-2.5-flash-preview-tts", "output_modalities": ["audio"],
     "capabilities": {"tools": False}},
    {"id": "openai/text-embedding-3-small", "output_modalities": ["embedding"],
     "capabilities": {"tools": False}},
    {"id": "google/gemini-3-pro-image", "output_modalities": ["image", "text"],
     "capabilities": {"tools": False}},
    {"id": "acme/bare-row", "object": "model"},
]


class _Catalog(BaseHTTPRequestHandler):
    status = 200
    seen_auth = []

    def do_GET(self):
        type(self).seen_auth.append(self.headers.get("Authorization"))
        body = json.dumps({"object": "list", "data": ROWS}).encode()
        self.send_response(type(self).status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def gateway():
    _Catalog.status = 200
    _Catalog.seen_auth = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Catalog)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/v1"
    server.shutdown()
    server.server_close()


def _profile(base_url):
    return plugin.OpenKeyProfile(name="openkey-test", base_url=base_url, auth_type="api_key")


def test_registered_under_openkey():
    from providers import get_provider_profile

    profile = get_provider_profile("openkey")
    assert profile is not None
    assert profile.base_url == "https://api.openkey.ai/v1"
    assert profile.env_vars[0] == "OPENKEY_API_KEY"


def test_base_url_override_is_not_the_sdk_variable():
    # OpenKey's SDKs read OPENKEY_BASE_URL as the API root (no /v1); Hermes needs the /v1 form.
    profile = plugin.openkey
    assert profile.env_vars[-1] == "OPENKEY_HERMES_BASE_URL"
    assert "OPENKEY_BASE_URL" not in profile.env_vars


def test_picker_offers_only_text_models_that_take_tools(gateway):
    ids = _profile(gateway).fetch_models(api_key="sk-ok-test", base_url=gateway)
    assert ids == ["openai/gpt-5-nano", "anthropic/claude-3-haiku", "acme/bare-row"]
    assert _Catalog.seen_auth == ["Bearer sk-ok-test"]


def test_catalog_fills_model_capabilities(gateway):
    profile = _profile(gateway)
    profile.fetch_models(api_key="sk-ok-test", base_url=gateway)
    assert profile.model_capabilities["openai/gpt-5-nano"] == {
        "supports_tools": True, "supports_vision": True, "supports_reasoning": True,
        "context_window": 400000,
    }
    assert "acme/bare-row" not in profile.model_capabilities
    assert "perplexity/sonar" not in profile.model_capabilities


def test_context_length_comes_from_the_catalog(gateway):
    profile = _profile(gateway)
    assert profile.live_context_length("anthropic/claude-3-haiku", api_key="sk-ok-test", base_url=gateway) == 200000
    assert profile.live_context_length("openai/gpt-5-nano", api_key="sk-ok-test", base_url=gateway) == 400000
    assert len(_Catalog.seen_auth) == 1, "the second lookup reads the first fetch"


def test_failed_catalog_falls_back(gateway):
    _Catalog.status = 503
    profile = _profile(gateway)
    assert profile.fetch_models(api_key="sk-ok-test", base_url=gateway) is None
    assert profile.live_context_length("openai/gpt-5-nano", api_key="sk-ok-test", base_url=gateway) is None


def test_an_oversized_catalog_is_refused(gateway, monkeypatch):
    monkeypatch.setattr(plugin, "_MAX_CATALOG_BYTES", 64)
    assert _profile(gateway).fetch_models(api_key="sk-ok-test", base_url=gateway) is None

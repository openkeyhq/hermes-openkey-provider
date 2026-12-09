"""OpenKey model provider for Hermes Agent: one OpenKey key, every model the key can reach."""

import json
import logging
import urllib.request

from hermes_cli.urllib_security import open_credentialed_url
from hermes_cli.version_info import hermes_user_agent
from providers import register_provider
from providers.base import LazyHeaders, ProviderProfile

logger = logging.getLogger(__name__)

_CAPABILITY_FIELDS = (("tools", "supports_tools"), ("vision", "supports_vision"), ("reasoning", "supports_reasoning"))
# The whole catalog is under 1 MB; a far larger answer is not a model list, so it is not read into memory.
_MAX_CATALOG_BYTES = 8 << 20


def _serves_agent_turns(row: dict) -> bool:
    # Every Hermes turn carries tool schemas, so TTS, embedding, image and no-tool rows would only fail.
    # A row without these fields (an older gateway) is kept.
    outputs = row.get("output_modalities")
    if isinstance(outputs, list) and "text" not in outputs:
        return False
    caps = row.get("capabilities")
    return not (isinstance(caps, dict) and caps.get("tools") is False)


def _declared_capabilities(row: dict) -> dict:
    caps = row.get("capabilities") if isinstance(row.get("capabilities"), dict) else {}
    declared = {dst: caps[src] for src, dst in _CAPABILITY_FIELDS if isinstance(caps.get(src), bool)}
    window = row.get("context_window")
    if isinstance(window, int) and not isinstance(window, bool) and window > 0:
        declared["context_window"] = window
    return declared


class OpenKeyProfile(ProviderProfile):
    """OpenKey is not on models.dev, so its own /v1/models rows supply the picker and the capabilities."""

    def fetch_models(self, *, api_key=None, base_url=None, timeout=8.0):
        url = (base_url or self.base_url).rstrip("/") + "/models"
        req = urllib.request.Request(url, headers={"Accept": "application/json", **self.default_headers})
        if api_key:
            req.add_header("Authorization", f"Bearer {api_key}")
        try:
            with open_credentialed_url(req, timeout=timeout) as resp:
                raw = resp.read(_MAX_CATALOG_BYTES + 1)
            if len(raw) > _MAX_CATALOG_BYTES:
                raise ValueError(f"models response is over {_MAX_CATALOG_BYTES} bytes")
            payload = json.loads(raw.decode())
            rows = payload.get("data")
            if not isinstance(rows, list):
                raise ValueError("no data list in the models response")
        except Exception as exc:
            logger.debug("openkey: model list from %s failed: %s", url, exc)
            return None

        ids = []
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not _serves_agent_turns(row):
                continue
            ids.append(row["id"])
            declared = _declared_capabilities(row)
            if declared:
                self.model_capabilities[row["id"]] = declared
        return ids

    def live_context_length(self, model, *, api_key="", base_url=""):
        if not self.model_capabilities:
            self.fetch_models(api_key=api_key or None, base_url=base_url or None)
        return self.model_capabilities.get(model, {}).get("context_window")


openkey = OpenKeyProfile(
    name="openkey",
    aliases=("openkey-ai", "openkey.ai"),
    display_name="OpenKey",
    description="OpenKey — OpenAI, Anthropic, Google, DeepSeek and more with one API key",
    signup_url="https://openkey.ai/console/keys",
    # Not OPENKEY_BASE_URL: OpenKey's SDKs read that as the API root, and Hermes needs the /v1 form.
    env_vars=("OPENKEY_API_KEY", "OPENKEY_HERMES_BASE_URL"),
    base_url="https://api.openkey.ai/v1",
    auth_type="api_key",
    aggregator=True,
    default_headers=LazyHeaders({"User-Agent": lambda: hermes_user_agent("HermesAgent")}),
)

register_provider(openkey)

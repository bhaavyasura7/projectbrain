"""Owner-triggered connectivity check. Does not send workspace data."""
import asyncio
from decimal import Decimal
import http.client
import json
import os
from urllib.parse import urlparse

from .model_config import ModelConfig
from .model_gateway import ModelGateway, ProviderFailure, ProviderResponse, TokenBounds

MODEL = os.environ.get("PB_SARVAM_MODEL", "sarvam-105b").strip() or "sarvam-105b"
PROMPTS = {
    "extraction": 'Connectivity check. Respond with JSON containing an empty candidates array and an abstain_reason of "No input".',
    "planning": 'Connectivity check. Respond with JSON containing an empty drafts array and an abstain_reason of "No input".',
}
PING = "Verify JSON response capability without generating project records."


def configured():
    return bool(os.environ.get("SARVAM_API_KEY", "").strip())


def configured_model() -> str:
    return os.environ.get("PB_SARVAM_MODEL", MODEL).strip() or MODEL


def endpoint_spec() -> tuple[str, str, str, float]:
    """Return `(scheme, netloc, completions_path, timeout_seconds)` from env or Sarvam defaults."""
    raw_url = os.environ.get("SARVAM_LLM_BASE_URL", "").strip()
    timeout_raw = os.environ.get("PB_SARVAM_TIMEOUT", "20").strip()
    try:
        timeout_seconds = max(1.0, min(120.0, float(timeout_raw)))
    except ValueError:
        timeout_seconds = 20.0
    if not raw_url:
        return "https", "api.sarvam.ai", "/v2/chat/completions", timeout_seconds
    parsed = urlparse(raw_url)
    scheme = parsed.scheme if parsed.scheme in ("http", "https") else "https"
    netloc = parsed.netloc or "api.sarvam.ai"
    base_path = parsed.path.rstrip("/")
    if base_path.endswith("/chat/completions"):
        path = base_path
    elif base_path:
        path = f"{base_path}/chat/completions"
    else:
        path = "/v2/chat/completions"
    return scheme, netloc, path, timeout_seconds


def pricing_rates() -> tuple[Decimal, Decimal]:
    def _dec(env_key: str, default: str) -> Decimal:
        val = os.environ.get(env_key, default).strip()
        try:
            parsed = Decimal(val)
            return parsed if parsed >= 0 else Decimal(default)
        except Exception:
            return Decimal(default)
    return _dec("PB_SARVAM_INR_IN", "10"), _dec("PB_SARVAM_INR_OUT", "25")


class SarvamCheck:
    kind = "hosted"

    def bounds(self, request, model):
        if not request.synthetic or model != configured_model():
            raise ValueError("Connectivity checks only")
        return TokenBounds(len(PROMPTS[request.operation].encode()) + len(PING.encode()) + 256,
                           request.max_output_tokens)

    async def generate(self, request, model, bounds):
        self.bounds(request, model)
        return await self.complete(PROMPTS[request.operation], PING, bounds)

    async def complete(self, system, message, bounds):
        body = json.dumps({
            "model": configured_model(), "max_tokens": bounds.output_tokens, "reasoning_effort": None,
            "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": message}],
        }).encode()
        return await asyncio.to_thread(self._send, body)

    @staticmethod
    def _send(body):
        scheme, netloc, path, timeout_seconds = endpoint_spec()
        conn_cls = http.client.HTTPConnection if scheme == "http" else http.client.HTTPSConnection
        connection = conn_cls(netloc, timeout=timeout_seconds)
        try:
            connection.request("POST", path, body, {
                "Content-Type": "application/json",
                "api-subscription-key": os.environ["SARVAM_API_KEY"].strip(),
            })
            response = connection.getresponse()
            if response.status != 200:
                raise ProviderFailure({401: "access_denied", 403: "access_denied", 402: "no_credit",
                                       429: "rate_limit", 400: "invalid"}.get(response.status, "unavailable"))
            raw = response.read(65537)
            if len(raw) > 65536:
                raise ProviderFailure("invalid")
            data = json.loads(raw)
            choice = data["choices"][0]
            if choice["finish_reason"] != "stop":
                raise ProviderFailure("invalid")
            usage = data["usage"]
            return ProviderResponse(json.loads(choice["message"]["content"]),
                                    usage["prompt_tokens"], usage["completion_tokens"])
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderFailure("invalid") from None
        finally:
            connection.close()


def check_gateway(sessions, *, authorize=None, adapter=None):
    # Separate from normal model selection so a diagnostic can never be a fallback.
    active_model = configured_model()
    inr_in, inr_out = pricing_rates()
    budget_raw = os.environ.get("PB_SARVAM_CHECK_BUDGET_INR", "1").strip()
    try:
        monthly_inr = max(Decimal(0), Decimal(budget_raw))
    except Exception:
        monthly_inr = Decimal(1)
    _, _, _, timeout_seconds = endpoint_spec()
    config = ModelConfig.model_validate({
        "providers": {"sarvam": {"kind": "hosted", "key_env": "SARVAM_API_KEY", "approved_for_real_data": authorize is not None}},
        "llm": {"candidates": [{"id": active_model, "provider": "sarvam", "inr_in": inr_in, "inr_out": inr_out}],
                "extraction": {"primary": active_model}, "planning": {"primary": active_model}},
        "limits": {"monthly_inr": monthly_inr, "max_retries": 0, "timeout_seconds": min(120.0, timeout_seconds + 5.0)},
    })
    return ModelGateway(sessions, config, {"sarvam": adapter or SarvamCheck()}, authorize=authorize)

"""Thin chat wrapper over two SDKs: Anthropic (Claude) and any OpenAI-compatible API.

OpenAI-compatible covers OpenAI, DeepSeek, Qwen/DashScope, Kimi, Zhipu, Gemini (compat
endpoint), OpenRouter and local Ollama. A "mock" provider exists for free layout tests.
"""
from __future__ import annotations

import base64
import re
import threading
import time

from .config import Settings

# Claude models that accept server-side refusal fallbacks (fallbacks: "default").
_FALLBACK_MODELS = {"claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5",
                    "claude-sonnet-5-5"}


class LLMError(RuntimeError):
    pass


_KEYLIKE = re.compile(r"\b(sk|sk-ant|sk-proj|gsk|AIza|key)[-_A-Za-z0-9*]{8,}")


def redact(text: str, key: str = "") -> str:
    """Remove the API key (and anything key-shaped) from error text before it is shown or logged."""
    if key and len(key) > 4:
        text = text.replace(key, "[key hidden]")
    return _KEYLIKE.sub("[key hidden]", text)


class LLM:
    def __init__(self, settings: Settings, vision: bool = False):
        self.s = settings
        self.provider = settings.provider
        self.model = (settings.vision_model if vision else settings.model) or settings.model
        self.usage = {"input": 0, "output": 0, "calls": 0}
        self._lock = threading.Lock()
        key = settings.resolved_api_key()
        if self.provider == "anthropic":
            import anthropic
            self._anthropic = anthropic
            self.client = anthropic.Anthropic(api_key=key or None, max_retries=5, timeout=600)
        elif self.provider == "openai":
            import openai
            self._openai = openai
            if not key and "localhost" not in (settings.base_url or ""):
                raise LLMError("No API key. Paste it in the UI, or set DOCTRANS_API_KEY.")
            self.client = openai.OpenAI(api_key=key or "ollama", base_url=settings.base_url or None,
                                        max_retries=5, timeout=600)
        elif self.provider == "mock":
            self.client = None
        else:
            raise LLMError(f"Unknown provider {self.provider!r}")

    # ------------------------------------------------------------------ public
    def chat(self, system: str, user: str, images: list[bytes] | None = None,
             max_tokens: int = 16000) -> str:
        for attempt in range(4):
            try:
                if self.provider == "anthropic":
                    return self._chat_anthropic(system, user, images, max_tokens)
                if self.provider == "openai":
                    return self._chat_openai(system, user, images, max_tokens)
                return _mock_reply(user, images)
            except LLMError:
                raise
            except Exception as e:  # network hiccups beyond the SDK's own retries
                if _fatal(e) or attempt == 3:
                    raise LLMError(redact(f"{type(e).__name__}: {e}", self.s.resolved_api_key())) from None
                time.sleep(5 * (attempt + 1))
        raise LLMError("unreachable")

    def ping(self) -> str:
        """One tiny request, no long retries: confirms key + model + endpoint work."""
        if self.provider == "mock":
            return "OK (mock)"
        self.client = self.client.with_options(max_retries=1, timeout=90)
        sys_p, user = "You are a connection test.", "Reply with the single word OK."
        if self.provider == "anthropic":
            return self._chat_anthropic(sys_p, user, None, 1000).strip()
        return self._chat_openai(sys_p, user, None, 1000).strip()

    # ------------------------------------------------------------- providers
    def _chat_anthropic(self, system, user, images, max_tokens):
        content = []
        for img in images or []:
            content.append({"type": "image", "source": {
                "type": "base64", "media_type": _mime(img),
                "data": base64.standard_b64encode(img).decode()}})
        content.append({"type": "text", "text": user})
        kwargs = dict(
            model=self.model,
            max_tokens=max(max_tokens, 16000),
            # Same system prompt for every batch -> cached after the first call.
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": content}],
        )
        if self.s.effort:
            kwargs["output_config"] = {"effort": self.s.effort}
        if self.model in _FALLBACK_MODELS:
            stream_ctx = self.client.beta.messages.stream(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
        else:
            stream_ctx = self.client.messages.stream(**kwargs)
        with stream_ctx as stream:
            msg = stream.get_final_message()
        if msg.stop_reason == "refusal":
            cat = getattr(getattr(msg, "stop_details", None), "category", None)
            raise LLMError(f"Model declined the request (refusal, category={cat}).")
        self._count(msg.usage.input_tokens, msg.usage.output_tokens)
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        if msg.stop_reason == "max_tokens":
            text += "\n<!--TRUNCATED-->"
        return text

    def _chat_openai(self, system, user, images, max_tokens):
        if images:
            content = [{"type": "text", "text": user}] + [
                {"type": "image_url", "image_url": {
                    "url": f"data:{_mime(img)};base64,{base64.b64encode(img).decode()}"}}
                for img in images]
        else:
            content = user
        kwargs = dict(model=self.model,
                      messages=[{"role": "system", "content": system},
                                {"role": "user", "content": content}])
        if self.s.temperature is not None:
            kwargs["temperature"] = self.s.temperature
        try:
            resp = self.client.chat.completions.create(max_tokens=max_tokens, **kwargs)
        except self._openai.BadRequestError as e:
            # Some models want max_completion_tokens or reject large max_tokens.
            if "max_tokens" in str(e) or "max_completion_tokens" in str(e):
                resp = self.client.chat.completions.create(**kwargs)
            else:
                raise
        choice = resp.choices[0]
        if resp.usage:
            self._count(resp.usage.prompt_tokens or 0, resp.usage.completion_tokens or 0)
        text = choice.message.content or ""
        # Reasoning models on some servers (GWDG Qwen/GLM/DeepSeek, Ollama) inline their thinking.
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
        text = re.sub(r"^.*?</think>", "", text, flags=re.S)
        if choice.finish_reason == "length":
            text += "\n<!--TRUNCATED-->"
        return text

    def _count(self, i, o):
        with self._lock:
            self.usage["input"] += i
            self.usage["output"] += o
            self.usage["calls"] += 1


def list_models(settings: Settings, timeout: float = 30) -> list[str]:
    """Model IDs offered by the endpoint (GET /models; GWDG documents POST, so try both)."""
    if settings.provider == "mock":
        return ["mock"]
    if settings.provider == "anthropic":
        import anthropic
        client = anthropic.Anthropic(api_key=settings.resolved_api_key() or None, timeout=timeout, max_retries=0)
        return sorted(m.id for m in client.models.list())
    import httpx
    key = settings.resolved_api_key()
    url = (settings.base_url or "https://api.openai.com/v1").rstrip("/") + "/models"
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    last = None
    for method in ("GET", "POST"):
        try:
            r = httpx.request(method, url, headers=headers, timeout=timeout)
            if r.status_code == 200:
                data = r.json()
                items = data.get("data", data) if isinstance(data, dict) else data
                return sorted(str(m.get("id", m)) if isinstance(m, dict) else str(m) for m in items)
            last = f"HTTP {r.status_code}: {r.text[:200]}"
        except Exception as e:
            last = str(e)
    raise LLMError(redact(f"Could not list models: {last}", key))


def friendly_error(e: Exception) -> str:
    """Plain-language explanation of a provider error for the UI."""
    t = redact(str(e))
    low = t.lower()
    if "no api key" in low:
        return "No API key yet: paste your key into the API key box."
    if "401" in t or "authentication" in low or "invalid api key" in low or "unknown api key" in low:
        return "The provider rejected the API key. Check that you copied the whole key and picked the matching provider."
    if "403" in t or "permission" in low:
        return "The key is valid but not allowed to use this model or service (403). Check your plan / model access."
    if "404" in t or "model_not_found" in low or "does not exist" in low or "not found" in low:
        return "Model name not found at this provider. Click 'List models' and pick one, or type the exact name."
    if "429" in t or "rate limit" in low or "quota" in low or "insufficient" in low:
        return "Rate limit or quota reached (429). Wait a minute, lower 'Parallel requests', or top up your account."
    if "connect" in low or "timed out" in low or "timeout" in low or "name resolution" in low:
        return "Cannot reach the provider. Check your internet connection (or VPN) and the Base URL under Advanced."
    return t[:400]


def _fatal(e: Exception) -> bool:
    name = type(e).__name__
    return name in {"AuthenticationError", "PermissionDeniedError", "NotFoundError",
                    "BadRequestError", "UnprocessableEntityError"}


def _mime(data: bytes) -> str:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:3] == b"GIF":
        return "image/gif"
    return "image/png"


def _mock_reply(user: str, images) -> str:
    """Pseudo-translation so the whole pipeline can be tested without an API key."""
    if "TERM-EXTRACTION" in user:
        return "[]"
    if images:
        return "(mock transcription)"
    segs = re.findall(r'<seg id="([^"]+)">(.*?)</seg>', user, flags=re.S)
    out = []
    for sid, txt in segs:
        t = txt.strip()
        t = f"译·{t[:10]}" if sid.startswith("L") else f"【译】{t}"   # labels stay short
        out.append(f'<seg id="{sid}">{t}</seg>')
    return "\n".join(out)

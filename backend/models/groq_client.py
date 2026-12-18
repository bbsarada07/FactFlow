"""Groq inference via the OpenAI-compatible API.

call_nano  -> fast tier (NANO_MODEL), used by most agents
call_ultra -> deep tier (ULTRA_MODEL), used by Deep Reasoning
call_vision -> extracts text from screenshots when Tesseract is unavailable
"""
import json
import re
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

import openai
from loguru import logger
from openai import AsyncOpenAI
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from config import settings

_client: AsyncOpenAI | None = None
_openai: AsyncOpenAI | None = None
_backup_off_until = 0.0
BACKUP_OFF_SECONDS = 600
_gemini: AsyncOpenAI | None = None
_gemini_off_until = 0.0
# Groq models whose daily quota is used up, and until when (monotonic). Calls to them fail at once instead of
# waiting out a limit that lasts hours.
_day_off: dict[str, float] = {}
DAY_OFF_DEFAULT_SECONDS = 1800
DAY_OFF_MAX_SECONDS = 3 * 3600

# Claim-extraction instruction for screenshots (shared with the Gemma client).
VISION_PROMPT = (
    "Read this screenshot. Reply in exactly this format and nothing else:\n"
    "TEXT:\n<every piece of readable text, exactly, in its original language>\n"
    "CUES:\n- <up to 4 short visible cues about how the post looks, e.g. \"no source named\", "
    "\"caption says share now\", \"image appears edited\"; write \"none\" if there are none>\n"
    "Do not say whether the content is true or false."
)

RETRYABLE = (
    openai.RateLimitError,
    openai.APIConnectionError,
    openai.APITimeoutError,
    openai.InternalServerError,
)


class LLMError(RuntimeError):
    pass


class LLMJSONError(LLMError):
    pass


class DailyLimitError(LLMError):
    """A Groq model's requests- or tokens-per-day quota is used up; retrying today will not help."""


@dataclass
class LLMResult:
    data: dict
    model: str
    ms: int
    tokens: int


@dataclass
class Usage:
    """Token usage of every model call made while this meter is active (see track_usage)."""

    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    by_stage: dict[str, int] = field(default_factory=dict)

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def as_dict(self) -> dict:
        return {"llm_calls": self.calls, "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens, "total_tokens": self.total_tokens,
                "by_stage": dict(self.by_stage)}


_usage: ContextVar[Usage | None] = ContextVar("llm_usage", default=None)
_stage: ContextVar[str] = ContextVar("llm_usage_stage", default="other")


def track_usage() -> Usage:
    """Start counting tokens for the current task and the tasks it starts."""
    meter = Usage()
    _usage.set(meter)
    return meter


@contextmanager
def usage_stage(name: str):
    """Attribute model calls inside this block to `name` in the active meter's by_stage."""
    token = _stage.set(name)
    try:
        yield
    finally:
        _stage.reset(token)


def _record_usage(usage) -> None:
    meter = _usage.get()
    if meter is None or usage is None:
        return
    prompt, completion = int(getattr(usage, "prompt_tokens", 0) or 0), int(getattr(usage, "completion_tokens", 0) or 0)
    meter.calls += 1
    meter.prompt_tokens += prompt
    meter.completion_tokens += completion
    stage = _stage.get()
    meter.by_stage[stage] = meter.by_stage.get(stage, 0) + prompt + completion


def client() -> AsyncOpenAI:
    global _client
    if _client is None:
        if not settings.GROQ_API_KEY:
            raise LLMError("GROQ_API_KEY is not set in backend/.env")
        _client = AsyncOpenAI(
            api_key=settings.GROQ_API_KEY,
            base_url=settings.GROQ_BASE_URL,
            timeout=settings.LLM_TIMEOUT_SECONDS,
            max_retries=0,
        )
    return _client


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


def parse_json(raw: str) -> dict:
    text = _FENCE.sub("", (raw or "").strip())
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise LLMJSONError(f"Model did not return JSON: {text[:200]!r}")
        try:
            value = json.loads(text[start : end + 1])
        except json.JSONDecodeError as exc:
            raise LLMJSONError(f"Malformed JSON from model: {exc}") from exc
    if not isinstance(value, dict):
        raise LLMJSONError("Model returned JSON that is not an object")
    return value


def _extra_params(model: str, effort: str) -> dict:
    return {"reasoning_effort": effort} if effort and "gpt-oss" in model else {}


_TRY_AGAIN = re.compile(r"try again in ([\d.]+)(ms|s)")
_backoff = wait_exponential(multiplier=0.8, min=0.8, max=8)


def _wait(state) -> float:
    """Honour the provider's retry hint on 429s (free tiers have tight per-minute token limits)."""
    exc = state.outcome.exception() if state.outcome else None
    if isinstance(exc, openai.RateLimitError):
        header = exc.response.headers.get("retry-after") if exc.response is not None else None
        try:
            return min(float(header) + 0.3, 20)
        except (TypeError, ValueError):
            pass
        m = _TRY_AGAIN.search(str(exc))
        if m:
            secs = float(m.group(1)) / (1000 if m.group(2) == "ms" else 1)
            return min(secs + 0.3, 20)
        return 6.0
    return _backoff(state)


_DURATION = re.compile(r"try again in ((?:\d+h)?(?:\d+m(?!s))?(?:[\d.]+s)?)")


def _seconds(text: str) -> float | None:
    """'1h2m3.5s' / '7m12.48s' / '40s' -> seconds; None when absent."""
    m = _DURATION.search(text)
    if not m or not m.group(1):
        return None
    total = 0.0
    for value, unit in re.findall(r"([\d.]+)([hms])", m.group(1)):
        total += float(value) * {"h": 3600, "m": 60, "s": 1}[unit]
    return total or None


def _is_daily_limit(exc: Exception) -> bool:
    text = str(exc).lower()
    return "per day" in text or "(rpd)" in text or "(tpd)" in text


def day_limited(model: str) -> bool:
    until = _day_off.get(model)
    return until is not None and time.monotonic() < until


async def _chat_json_once(model: str, effort: str, system: str, user: str, max_tokens: int, temperature: float) -> LLMResult:
    if day_limited(model):
        raise DailyLimitError(f"{model}: daily quota used up")
    t0 = time.perf_counter()
    tokens = 0
    for budget in (max_tokens, max_tokens * 2):
        last = budget != max_tokens
        try:
            resp = await client().chat.completions.create(
                model=model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                response_format={"type": "json_object"},
                temperature=temperature,
                max_tokens=budget,
                **_extra_params(model, effort),
            )
        except openai.RateLimitError as exc:
            if not _is_daily_limit(exc):
                raise
            wait = min(_seconds(str(exc)) or DAY_OFF_DEFAULT_SECONDS, DAY_OFF_MAX_SECONDS)
            _day_off[model] = time.monotonic() + wait
            logger.warning(f"{model} daily quota used up; skipping it for {int(wait // 60)} minutes")
            raise DailyLimitError(f"{model}: daily quota used up") from exc
        except openai.BadRequestError as exc:
            # Groq rejects JSON-mode generations that were cut off or malformed.
            if "json_validate_failed" not in str(exc):
                raise
            if last:
                raise LLMJSONError(f"{model} could not produce valid JSON") from exc
            logger.debug(f"{model} JSON validation failed at max_tokens={budget}; retrying with a larger budget")
            continue
        tokens += resp.usage.total_tokens if resp.usage else 0
        _record_usage(resp.usage)
        content = resp.choices[0].message.content or ""
        try:
            data = parse_json(content)
            break
        except LLMJSONError:
            if resp.choices[0].finish_reason != "length" or last:
                raise
            logger.debug(f"{model} hit max_tokens={budget}; retrying with a larger budget")
    ms = int((time.perf_counter() - t0) * 1000)
    logger.debug(f"{model} {ms}ms {tokens}tok")
    return LLMResult(data=data, model=model, ms=ms, tokens=tokens)


# One model call, retried on transient errors (rate limits included, honouring the provider's wait hint).
_chat_json = retry(
    retry=retry_if_exception_type((*RETRYABLE, LLMJSONError)),
    stop=stop_after_attempt(5),
    wait=_wait,
    reraise=True,
)(_chat_json_once)

# The same, except that a rate limit is not waited out: it is raised at once so the caller can switch models.
_chat_json_no_rate_wait = retry(
    retry=retry_if_exception_type((*(e for e in RETRYABLE if e is not openai.RateLimitError), LLMJSONError)),
    stop=stop_after_attempt(3),
    wait=_backoff,
    reraise=True,
)(_chat_json_once)


# ------------------------------------------------------------------- OpenAI backup provider


def openai_client() -> AsyncOpenAI:
    global _openai
    if _openai is None:
        _openai = AsyncOpenAI(api_key=settings.OPENAI_API_KEY, base_url=settings.OPENAI_BASE_URL,
                              timeout=settings.LLM_TIMEOUT_SECONDS, max_retries=1)
    return _openai


def backup_ready() -> bool:
    return bool(settings.OPENAI_API_KEY) and time.monotonic() >= _backup_off_until


async def call_openai(system: str, user: str, max_tokens: int) -> LLMResult:
    """One JSON call to OPENAI_MODEL. Reasoning models get room to think on top of `max_tokens`."""
    global _backup_off_until
    model = settings.OPENAI_MODEL
    params = {"model": model, "response_format": {"type": "json_object"},
              "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    reasoning = model.startswith(("gpt-5", "o1", "o3", "o4"))
    params["max_completion_tokens"] = max_tokens * 3 if reasoning else max_tokens
    if reasoning and settings.OPENAI_REASONING_EFFORT:
        params["reasoning_effort"] = settings.OPENAI_REASONING_EFFORT
    t0 = time.perf_counter()
    try:
        resp = await openai_client().chat.completions.create(**params)
    except openai.RateLimitError as exc:
        if "insufficient_quota" in str(exc) or "credit" in str(exc).lower():
            _backup_off_until = time.monotonic() + BACKUP_OFF_SECONDS
            logger.warning(f"OpenAI backup has no credits; switched off for {BACKUP_OFF_SECONDS // 60} minutes")
        raise LLMError(f"OpenAI call failed: rate limited ({type(exc).__name__})") from exc
    except openai.APIError as exc:
        raise LLMError(f"OpenAI call failed: {type(exc).__name__}") from exc
    _record_usage(resp.usage)
    data = parse_json(resp.choices[0].message.content or "")
    ms = int((time.perf_counter() - t0) * 1000)
    return LLMResult(data=data, model=model, ms=ms, tokens=resp.usage.total_tokens if resp.usage else 0)


def gemini_text_client() -> AsyncOpenAI:
    global _gemini
    if _gemini is None:
        _gemini = AsyncOpenAI(api_key=settings.GEMINI_API_KEY, base_url=settings.GEMINI_OPENAI_BASE_URL,
                              timeout=settings.LLM_TIMEOUT_SECONDS, max_retries=1)
    return _gemini


def gemini_backup_ready() -> bool:
    return (settings.GEMINI_TEXT_BACKUP and bool(settings.GEMINI_API_KEY)
            and time.monotonic() >= _gemini_off_until)


async def call_gemini_text(system: str, user: str, max_tokens: int) -> LLMResult:
    """One JSON call to GEMINI_TEXT_MODEL through Gemini's OpenAI-compatible endpoint."""
    global _gemini_off_until
    model = settings.GEMINI_TEXT_MODEL
    t0 = time.perf_counter()
    try:
        resp = await gemini_text_client().chat.completions.create(
            model=model, response_format={"type": "json_object"}, max_tokens=max_tokens, temperature=0.2,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
    except openai.RateLimitError as exc:
        _gemini_off_until = time.monotonic() + (BACKUP_OFF_SECONDS if _is_daily_limit(exc) else 30)
        raise LLMError(f"Gemini call failed: rate limited ({type(exc).__name__})") from exc
    except openai.APIError as exc:
        raise LLMError(f"Gemini call failed: {type(exc).__name__}") from exc
    _record_usage(resp.usage)
    data = parse_json(resp.choices[0].message.content or "")
    ms = int((time.perf_counter() - t0) * 1000)
    return LLMResult(data=data, model=model, ms=ms, tokens=resp.usage.total_tokens if resp.usage else 0)


async def _or_backup(primary, system: str, user: str, max_tokens: int) -> LLMResult:
    """Run the Groq call; if it fails for good, make the same call on the OpenAI backup, then the Gemini one."""
    try:
        return await primary()
    except LLMError as exc:
        if backup_ready():
            logger.info(f"Groq call failed ({type(exc).__name__}); using OpenAI {settings.OPENAI_MODEL} for this call")
            try:
                return await call_openai(system, user, max_tokens)
            except LLMError as backup_exc:
                logger.info(f"OpenAI backup failed ({backup_exc})")
        if gemini_backup_ready():
            logger.info(f"Groq call failed ({type(exc).__name__}); using Gemini {settings.GEMINI_TEXT_MODEL} for this call")
            try:
                return await call_gemini_text(system, user, max_tokens)
            except LLMError as backup_exc:
                logger.info(f"Gemini backup failed ({backup_exc})")
        raise exc from None


async def call_nano(system: str, user: str, max_tokens: int = 1500, temperature: float = 0.2) -> LLMResult:
    return await _or_backup(lambda: _groq_nano(system, user, max_tokens, temperature), system, user, max_tokens)


async def call_judge(system: str, user: str, max_tokens: int = 1600, temperature: float = 0.2) -> LLMResult:
    if settings.OPENAI_JUDGE and backup_ready():
        try:
            return await call_openai(system, user, max_tokens)
        except LLMError as exc:
            logger.info(f"OpenAI judge failed ({exc}); using Groq")
    return await _or_backup(lambda: _groq_judge(system, user, max_tokens, temperature), system, user, max_tokens)


async def call_ultra(system: str, user: str, max_tokens: int = 3000, temperature: float = 0.2) -> LLMResult:
    return await _or_backup(lambda: _groq_ultra(system, user, max_tokens, temperature), system, user, max_tokens)


# ----------------------------------------------------------------------------- Groq calls


async def _groq_nano(system: str, user: str, max_tokens: int = 1500, temperature: float = 0.2) -> LLMResult:
    """The fast model. Groq's free tier gives each model its own tokens-per-minute budget (8,000 for
    gpt-oss-20b), and one fact-check makes several calls, so back-to-back checks run into it. A
    rate-limited call moves to the larger model, which has a separate budget, instead of waiting."""
    try:
        return await _chat_json_no_rate_wait(settings.NANO_MODEL, settings.NANO_REASONING_EFFORT, system, user,
                                             max_tokens, temperature)
    except (openai.RateLimitError, DailyLimitError):
        if not settings.ULTRA_MODEL or settings.ULTRA_MODEL == settings.NANO_MODEL:
            return await _nano_waiting(system, user, max_tokens, temperature)
        logger.info(f"{settings.NANO_MODEL} is rate limited; using {settings.ULTRA_MODEL} for this call")
        try:
            return await _chat_json(settings.ULTRA_MODEL, settings.NANO_REASONING_EFFORT, system, user, max_tokens,
                                    temperature)
        except openai.APIError as exc:
            raise LLMError(f"Nano model call failed (rate limited; fallback model failed too): {exc}") from exc
    except openai.APIError as exc:
        raise LLMError(f"Nano model call failed: {exc}") from exc


async def _groq_judge(system: str, user: str, max_tokens: int = 1600, temperature: float = 0.2) -> LLMResult:
    """The larger model, for the judgement that decides a verdict: which evidence is relevant and what it shows.
    The fast model was too stingy there (it marked "All 14 types of Rs 10 coin valid: RBI" as unrelated to a claim
    that Rs 10 coins are being banned). It runs at low reasoning effort to stay quick, and a rate-limited call falls
    back to the fast model, which has its own per-minute budget."""
    if not settings.ULTRA_MODEL or settings.ULTRA_MODEL == settings.NANO_MODEL:
        return await _groq_nano(system, user, max_tokens=max_tokens, temperature=temperature)
    try:
        return await _chat_json_no_rate_wait(settings.ULTRA_MODEL, settings.NANO_REASONING_EFFORT, system, user,
                                             max_tokens, temperature)
    except (openai.RateLimitError, DailyLimitError):
        logger.info(f"{settings.ULTRA_MODEL} is rate limited; using {settings.NANO_MODEL} for this judgement")
        return await _groq_nano(system, user, max_tokens=max_tokens, temperature=temperature)
    except openai.APIError as exc:
        raise LLMError(f"Judge model call failed: {exc}") from exc


async def _nano_waiting(system: str, user: str, max_tokens: int, temperature: float) -> LLMResult:
    try:
        return await _chat_json(settings.NANO_MODEL, settings.NANO_REASONING_EFFORT, system, user, max_tokens, temperature)
    except openai.APIError as exc:
        raise LLMError(f"Nano model call failed: {exc}") from exc


async def _groq_ultra(system: str, user: str, max_tokens: int = 3000, temperature: float = 0.2) -> LLMResult:
    try:
        return await _chat_json(settings.ULTRA_MODEL, settings.ULTRA_REASONING_EFFORT, system, user, max_tokens, temperature)
    except openai.APIError as exc:
        raise LLMError(f"Ultra model call failed: {exc}") from exc


@retry(
    retry=retry_if_exception_type(RETRYABLE),
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=0.8, min=0.8, max=8),
    reraise=True,
)
async def call_vision(image_b64: str, mime: str = "image/png") -> str:
    """Transcribe all readable text in an image (screenshot of a forward, post, etc.)."""
    resp = await client().chat.completions.create(
        model=settings.VISION_MODEL,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": VISION_PROMPT,
                    },
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{image_b64}"}},
                ],
            }
        ],
        temperature=0,
        max_tokens=1200,
    )
    return (resp.choices[0].message.content or "").strip()

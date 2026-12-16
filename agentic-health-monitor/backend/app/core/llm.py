"""
app/core/llm.py
Groq client with retry logic for all LLM agents.
Supports legacy JWT keys and new sb_publishable_ key format.
"""
import json
import logging
import re
import time
from typing import Type, TypeVar
from groq import Groq
from pydantic import BaseModel
from app.core.config import get_settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

_MAX_RETRIES = 3
_RETRY_DELAY = 1.0


def _get_client() -> Groq:
    return Groq(api_key=get_settings().groq_api_key)


def _strip_thinking(text: str) -> str:
    """
    Some Qwen/reasoning model variants emit <think>...</think> before the
    actual JSON answer. Strip them so JSON parsing never fails on that.
    """
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
    return cleaned.strip()


def chat_completion(
    messages: list[dict],
    model: str | None = None,
    temperature: float | None = None,
    json_mode: bool = False,
) -> str:
    cfg = get_settings()
    kwargs: dict = {
        "model": model or cfg.groq_model,
        "messages": messages,
        "temperature": temperature if temperature is not None else cfg.groq_temperature,
    }
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    client = _get_client()
    last_exc: Exception | None = None

    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            response = client.chat.completions.create(**kwargs)
            content = response.choices[0].message.content or ""
            content = _strip_thinking(content)
            print(f"[LLM] attempt={attempt} | model={kwargs['model']} | chars={len(content)}")
            print(f"[LLM RAW] {content[:400]}")
            return content
        except Exception as exc:
            last_exc = exc
            print(f"[LLM] attempt={attempt} FAILED: {exc}")
            if attempt < _MAX_RETRIES:
                time.sleep(_RETRY_DELAY * attempt)

    raise RuntimeError(
        f"LLM call failed after {_MAX_RETRIES} attempts: {last_exc}"
    ) from last_exc


def chat_structured(
    messages: list[dict],
    output_model: Type[T],
    model: str | None = None,
    temperature: float | None = None,
) -> T:
    last_exc: Exception | None = None

    for attempt in range(1, _MAX_RETRIES + 1):
        try:
            raw = chat_completion(
                messages, model=model, temperature=temperature, json_mode=True
            )

            cleaned = raw.strip()
            # Strip markdown code fences
            if cleaned.startswith("```"):
                cleaned = cleaned.split("```")[1]
                if cleaned.startswith("json"):
                    cleaned = cleaned[4:]
                cleaned = cleaned.strip()

            data = json.loads(cleaned)
            result = output_model.model_validate(data)
            return result

        except Exception as exc:
            last_exc = exc
            print(
                f"[chat_structured] attempt={attempt} failed for "
                f"{output_model.__name__}: {exc}"
            )
            if attempt < _MAX_RETRIES:
                time.sleep(_RETRY_DELAY)

    raise ValueError(
        f"LLM response could not be parsed into {output_model.__name__} "
        f"after {_MAX_RETRIES} attempts: {last_exc}"
    ) from last_exc

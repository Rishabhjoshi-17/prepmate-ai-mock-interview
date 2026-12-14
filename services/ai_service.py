"""Dual-mode AI Service layer supporting Live AI (OpenAI/Gemini) and Local Demo Mode."""

import json
import os
import re
import requests
from flask import current_app, has_app_context


def _extract_json_block(text: str):
    """Parse JSON from raw LLM text, stripping optional markdown fences."""
    if not text:
        return None
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned, re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    try:
        return json.loads(cleaned)
    except (ValueError, TypeError):
        # Attempt to locate the first JSON object or array
        start_obj = cleaned.find("{")
        start_arr = cleaned.find("[")
        candidates = [idx for idx in (start_obj, start_arr) if idx != -1]
        if not candidates:
            return None
        start = min(candidates)
        end_char = "}" if cleaned[start] == "{" else "]"
        end = cleaned.rfind(end_char)
        if end > start:
            try:
                return json.loads(cleaned[start : end + 1])
            except (ValueError, TypeError):
                return None
        return None


def _cfg(key: str, default: str = ""):
    if has_app_context():
        return current_app.config.get(key, default)
    return os.getenv(key, default)


def get_ai_status() -> dict:
    """Return current AI service mode without exposing secret keys."""
    provider = (_cfg("AI_PROVIDER", "auto") or "auto").lower()
    openai_key = _cfg("OPENAI_API_KEY", "") or ""
    gemini_key = _cfg("GEMINI_API_KEY", "") or ""

    if provider == "demo":
        return {
            "mode": "demo_local",
            "provider": "local",
            "label": "Local Demo Mode",
            "live_available": False,
        }

    if provider in ("openai", "auto") and openai_key and not openai_key.startswith("your-"):
        return {
            "mode": "live_ai",
            "provider": "openai",
            "label": f"Live AI Mode (OpenAI {_cfg('OPENAI_MODEL', 'gpt-4o-mini')})",
            "live_available": True,
        }

    if provider in ("gemini", "auto") and gemini_key and not gemini_key.startswith("your-"):
        return {
            "mode": "live_ai",
            "provider": "gemini",
            "label": f"Live AI Mode (Gemini {_cfg('GEMINI_MODEL', 'gemini-2.0-flash')})",
            "live_available": True,
        }

    return {
        "mode": "demo_local",
        "provider": "local",
        "label": "Local Demo Mode",
        "live_available": False,
    }


def call_llm_json(system_prompt: str, user_prompt: str):
    """
    Call the configured LLM provider expecting structured JSON back.
    Returns parsed dict/list on success, or None if unavailable/failing so callers
    can gracefully fall back to Local Demo Mode.
    """
    status = get_ai_status()
    if not status["live_available"]:
        return None

    timeout = int(_cfg("AI_TIMEOUT_SECONDS", 20))
    provider = status["provider"]

    try:
        if provider == "openai":
            api_key = _cfg("OPENAI_API_KEY")
            model = _cfg("OPENAI_MODEL", "gpt-4o-mini")
            resp = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "temperature": 0.3,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=timeout,
            )
            if resp.status_code != 200:
                return None
            payload = resp.json()
            content = payload["choices"][0]["message"]["content"]
            return _extract_json_block(content)

        if provider == "gemini":
            api_key = _cfg("GEMINI_API_KEY")
            model = _cfg("GEMINI_MODEL", "gemini-2.0-flash")
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent?key={api_key}"
            )
            resp = requests.post(
                url,
                headers={"Content-Type": "application/json"},
                json={
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"parts": [{"text": user_prompt}]}],
                    "generationConfig": {
                        "temperature": 0.3,
                        "responseMimeType": "application/json",
                    },
                },
                timeout=timeout,
            )
            if resp.status_code != 200:
                return None
            payload = resp.json()
            candidates = payload.get("candidates", [])
            if not candidates:
                return None
            parts = candidates[0].get("content", {}).get("parts", [])
            if not parts:
                return None
            return _extract_json_block(parts[0].get("text", ""))
    except (requests.RequestException, KeyError, IndexError, ValueError, TypeError):
        return None

    return None

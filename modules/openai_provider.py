"""
ColorInsight — Penyedia AI OpenAI-compatible

Dipakai untuk endpoint apa pun yang bicara protokol OpenAI /chat/completions:
OpenAI, OpenRouter, 9router, Ollama, LM Studio, llama.cpp server, vLLM, dsb.

Konfigurasi di .env:
    AI_PROVIDER=openai
    OPENAI_BASE_URL=http://127.0.0.1:20128/v1
    OPENAI_MODEL=hermes-aux
    OPENAI_API_KEY=...          # opsional untuk endpoint lokal
"""

import logging
import random
import re
import time

import config
from modules.ai_common import (
    AIUnavailable,
    bgr_to_data_url,
    celebrities_prompt,
    chat_system_prompt,
    makeup_prompt,
    outfit_prompt,
    parse_celebrities,
    style_prompt,
)

logger = logging.getLogger(__name__)

_client = None


# ── Client ─────────────────────────────────────────────────────────────────
def reset_cache() -> None:
    global _client
    _client = None


def current_model() -> str:
    return config.OPENAI_MODEL or "belum diatur"


def available_models() -> list:
    """Endpoint OpenAI-compatible hanya memakai satu model (dari .env)."""
    return [config.OPENAI_MODEL] if config.OPENAI_MODEL else []


def _get_client():
    global _client
    if _client is None:
        if not config.openai_available():
            raise RuntimeError(
                "Endpoint OpenAI belum dikonfigurasi. Isi OPENAI_BASE_URL "
                "(dan OPENAI_MODEL) di .env."
            )
        from openai import OpenAI

        _client = OpenAI(
            api_key=config.OPENAI_API_KEY or "not-needed",
            base_url=config.OPENAI_BASE_URL or None,
            timeout=config.OPENAI_TIMEOUT,
            max_retries=0,          # retry diatur sendiri (butuh log + fallback)
        )
    return _client


# ── Error handling ─────────────────────────────────────────────────────────
def _status_code(exc) -> int:
    code = getattr(exc, "status_code", None)
    if isinstance(code, int):
        return code
    match = re.search(r"\b(4\d\d|5\d\d)\b", str(exc))
    return int(match.group(1)) if match else 0


def _is_rate_limit(exc) -> bool:
    text = str(exc).lower()
    return _status_code(exc) == 429 or "rate limit" in text or "quota" in text


def _is_auth(exc) -> bool:
    return _status_code(exc) in (401, 403)


def _is_model_problem(exc) -> bool:
    text = str(exc).lower()
    return _status_code(exc) == 404 or "model_not_found" in text or "does not exist" in text


def _token_param_unsupported(exc) -> bool:
    """Sebagian model baru menolak `max_tokens` dan minta `max_completion_tokens`."""
    text = str(exc).lower()
    return "max_tokens" in text and ("unsupported" in text or "not supported" in text or "unknown" in text)


# ── Panggilan chat ─────────────────────────────────────────────────────────
def _chat(messages, temperature: float = 0.75, max_tokens: int = 800, max_retries=None) -> str:
    retries = config.OPENAI_MAX_RETRIES if max_retries is None else max_retries
    use_new_param = False
    budget = max_tokens
    attempt = 0
    bumped_budget = False
    last_error = None

    while attempt <= retries:
        token_kwargs = (
            {"max_completion_tokens": budget} if use_new_param else {"max_tokens": budget}
        )
        try:
            response = _get_client().chat.completions.create(
                model=config.OPENAI_MODEL,
                messages=messages,
                temperature=temperature,
                **token_kwargs,
            )
            choice = response.choices[0]
            text = (choice.message.content or "").strip()
            if not text:
                # Model reasoning bisa menghabiskan seluruh budget untuk "berpikir"
                # lalu mengembalikan content kosong dengan finish_reason=length.
                if getattr(choice, "finish_reason", None) == "length" and not bumped_budget:
                    bumped_budget = True
                    budget = min(max(budget * 3, 900), 4000)
                    logger.info("Jawaban kosong karena batas token; naikkan batas ke %d", budget)
                    continue
                raise ValueError("Endpoint mengembalikan jawaban kosong.")
            logger.info("Endpoint OpenAI (%s) menjawab, model=%s", config.OPENAI_BASE_URL, config.OPENAI_MODEL)
            return text
        except Exception as exc:
            last_error = exc

            # Nama parameter token berbeda antar model/provider. Ganti parameter
            # tanpa menghabiskan jatah retry.
            if _token_param_unsupported(exc) and not use_new_param:
                logger.info("Endpoint menolak max_tokens, ulangi dengan max_completion_tokens")
                use_new_param = True
                continue

            if _is_auth(exc):
                raise AIUnavailable(
                    "Endpoint AI menolak kredensial (401/403). Periksa OPENAI_API_KEY di .env."
                ) from exc

            if _is_model_problem(exc):
                raise AIUnavailable(
                    f"Model '{config.OPENAI_MODEL}' tidak ada di endpoint {config.OPENAI_BASE_URL}. "
                    f"Periksa OPENAI_MODEL di .env (daftar model: curl {config.OPENAI_BASE_URL}/models)."
                ) from exc

            if _is_rate_limit(exc) or _status_code(exc) >= 500:
                attempt += 1
                if attempt <= retries:
                    wait = min(2 ** (attempt - 1) * 2, 20) + random.uniform(0, 1)
                    logger.warning("Endpoint AI sibuk, tunggu %.1fs (percobaan %d/%d)", wait, attempt, retries)
                    time.sleep(wait)
                    continue
                break

            raise

    raise AIUnavailable(
        "Endpoint AI tidak bisa dipakai saat ini. "
        "Periksa OPENAI_BASE_URL / OPENAI_MODEL di .env, dan pastikan endpoint-nya hidup."
    ) from last_error


# ── API publik (dipakai modules/llm.py) ───────────────────────────────────
def analyze_personal_style(image_array, season: dict) -> str:
    return _chat(
        [{
            "role": "user",
            "content": [
                {"type": "text", "text": style_prompt(season)},
                {"type": "image_url", "image_url": {"url": bgr_to_data_url(image_array)}},
            ],
        }],
        temperature=0.75,
        max_tokens=800,
    )


def score_outfit(outfit_array, season: dict) -> str:
    return _chat(
        [{
            "role": "user",
            "content": [
                {"type": "text", "text": outfit_prompt(season)},
                {"type": "image_url", "image_url": {"url": bgr_to_data_url(outfit_array)}},
            ],
        }],
        temperature=0.7,
        max_tokens=700,
    )


def get_makeup_recommendations(season: dict) -> str:
    return _chat(
        [{"role": "user", "content": makeup_prompt(season)}],
        temperature=0.8,
        max_tokens=700,
    )


def _chat_messages(history, message: str) -> list:
    """
    Riwayat chat → format messages OpenAI: role user/assistant, teks bersih,
    digabung kalau berurutan sama, maksimal 10 giliran.
    """
    messages = []
    for item in (history or [])[-10:]:
        if not isinstance(item, dict):
            continue
        role = "user" if item.get("role") == "user" else "assistant"
        text = str(item.get("content") or "").strip()
        if not text:
            continue
        if messages and messages[-1]["role"] == role:
            messages[-1]["content"] += "\n" + text
            continue
        messages.append({"role": role, "content": text})
    while messages and messages[0]["role"] != "user":
        messages.pop(0)
    messages.append({"role": "user", "content": message})
    return messages


def chat_with_ai(message: str, history: list, season) -> str:
    messages = [{"role": "system", "content": chat_system_prompt(season)}]
    messages.extend(_chat_messages(history, message))
    return _chat(messages, temperature=0.9, max_tokens=500, max_retries=1)


def generate_asian_celebrities(season: dict) -> list:
    try:
        raw = _chat(
            [{"role": "user", "content": celebrities_prompt(season)}],
            temperature=0.6,
            # Model reasoning bisa menghabiskan seluruh anggaran untuk berpikir
            # lalu mengembalikan content kosong. 1200 cukup untuk empat objek
            # JSON pendek; kalau tetap kosong, _chat menaikkan batasnya sendiri.
            max_tokens=1200,
        )
        return parse_celebrities(raw)
    except Exception as exc:
        logger.error("Gagal generate selebriti dinamis (endpoint OpenAI): %s", exc)
        return []
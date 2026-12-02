"""Satu antarmuka untuk 3 provider LLM: Anthropic, OpenAI, Gemini. Semua mengembalikan JSON."""
from __future__ import annotations

import json
import logging
import re

from ..config import Settings

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    pass


def complete_json(settings: Settings, system: str, user: str, schema: dict) -> dict:
    provider = settings.llm.provider
    key = settings.api_key(provider)
    if not key:
        raise LLMError(f"API key {provider} belum diisi di Pengaturan.")
    if provider == "anthropic":
        text = _anthropic(key, settings.llm.anthropic_model, system, user, schema)
    elif provider == "openai":
        text = _openai(key, settings.llm.openai_model, system, user, schema)
    elif provider == "gemini":
        text = _gemini(key, settings.llm.gemini_model, system, user, schema)
    else:
        raise LLMError(f"Provider tidak dikenal: {provider}")
    return parse_json(text)


def parse_json(text: str) -> dict:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # cadangan: ambil blok JSON pertama (mis. jika dibungkus ```json)
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass
    raise LLMError("Jawaban AI bukan JSON yang valid. Coba ulangi.")


def _anthropic(key: str, model: str, system: str, user: str, schema: dict) -> str:
    import anthropic

    client = anthropic.Anthropic(api_key=key)
    params = dict(
        model=model,
        max_tokens=32000,
        system=system,
        messages=[{"role": "user", "content": user}],
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": schema}},
    )
    try:
        # fallback sisi server: kalau model menolak, permintaan dilanjutkan model cadangan
        with client.beta.messages.stream(
            betas=["server-side-fallback-2026-07-01"], fallbacks="default", **params
        ) as stream:
            message = stream.get_final_message()
    except anthropic.BadRequestError as exc:
        log.info("Fallback tidak didukung untuk model ini, kirim ulang tanpa fallback: %s", exc)
        with client.messages.stream(**params) as stream:
            message = stream.get_final_message()
    except anthropic.AuthenticationError as exc:
        raise LLMError("API key Anthropic tidak valid.") from exc
    except anthropic.RateLimitError as exc:
        raise LLMError("Batas pemakaian Anthropic tercapai. Tunggu sebentar lalu ulangi.") from exc
    except anthropic.APIConnectionError as exc:
        raise LLMError("Tidak bisa terhubung ke Anthropic. Periksa koneksi internet.") from exc

    if message.stop_reason == "refusal":
        raise LLMError("AI menolak memproses transkrip ini.")
    if message.stop_reason == "max_tokens":
        raise LLMError("Jawaban AI terpotong (terlalu panjang). Kurangi jumlah klip maksimal.")
    text = "".join(b.text for b in message.content if b.type == "text")
    if not text:
        raise LLMError("AI tidak mengembalikan jawaban.")
    return text


def _openai(key: str, model: str, system: str, user: str, schema: dict) -> str:
    import openai

    client = openai.OpenAI(api_key=key)
    try:
        resp = client.responses.create(
            model=model,
            instructions=system,
            input=user,
            text={"format": {"type": "json_schema", "name": "clips", "schema": schema, "strict": True}},
        )
    except openai.AuthenticationError as exc:
        raise LLMError("API key OpenAI tidak valid.") from exc
    except openai.RateLimitError as exc:
        raise LLMError("Batas pemakaian atau saldo OpenAI habis.") from exc
    except openai.APIConnectionError as exc:
        raise LLMError("Tidak bisa terhubung ke OpenAI. Periksa koneksi internet.") from exc
    return resp.output_text


def _gemini(key: str, model: str, system: str, user: str, schema: dict) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=key)
    try:
        resp = client.models.generate_content(
            model=model,
            contents=user,
            config=types.GenerateContentConfig(
                system_instruction=system,
                response_mime_type="application/json",
                response_json_schema=schema,
            ),
        )
    except Exception as exc:  # SDK Gemini memakai kelas error sendiri
        raise LLMError(f"Gagal memanggil Gemini: {exc}") from exc
    if not resp.text:
        raise LLMError("Gemini tidak mengembalikan jawaban.")
    return resp.text

"""Satu antarmuka untuk 3 provider LLM: Anthropic, OpenAI, Gemini. Semua mengembalikan JSON."""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass

from .. import usage
from ..config import Settings

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    pass


@dataclass
class Reply:
    """Jawaban satu panggilan + token untuk catatan pemakaian. `error` diisi bila jawabannya tak terpakai
    (mis. terpotong) padahal tetap ditagih."""
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    error: str = ""


def complete_json(settings: Settings, system: str, user: str, schema: dict, kind: str = "other") -> dict:
    """`kind`: jenis panggilan untuk catatan pemakaian AI (select, teaser, judge, meta, fix, ...)."""
    provider = settings.llm.provider
    key = settings.api_key(provider)
    if not key:
        raise LLMError(f"API key {provider} belum diisi di Pengaturan.")
    calls = {"anthropic": (_anthropic, settings.llm.anthropic_model),
             "openai": (_openai, settings.llm.openai_model),
             "gemini": (_gemini, settings.llm.gemini_model)}
    if provider not in calls:
        raise LLMError(f"Provider tidak dikenal: {provider}")
    fn, model = calls[provider]
    with usage.timer() as took:
        reply = fn(key, model, system, user, schema)
    usage.record(settings, kind=kind, provider=provider, model=reply.model or model,
                 input_tokens=reply.input_tokens, output_tokens=reply.output_tokens,
                 seconds=took[0], ok=not reply.error)
    if reply.error:
        raise LLMError(reply.error)
    return parse_json(reply.text)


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


def _anthropic(key: str, model: str, system: str, user: str, schema: dict) -> Reply:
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

    u = message.usage
    # semua token masukan (termasuk cache bila ada) dihitung harga input: perkiraan sedikit di atas
    tokens_in = ((u.input_tokens or 0) + (getattr(u, "cache_creation_input_tokens", 0) or 0)
                 + (getattr(u, "cache_read_input_tokens", 0) or 0))
    text = "".join(b.text for b in message.content if b.type == "text")
    error = ""
    if message.stop_reason == "refusal":
        error = "AI menolak memproses transkrip ini."
    elif message.stop_reason == "max_tokens":
        error = "Jawaban AI terpotong (terlalu panjang). Kurangi jumlah klip maksimal."
    elif not text:
        error = "AI tidak mengembalikan jawaban."
    # message.model = model yang benar-benar menjawab (bisa model cadangan setelah fallback)
    return Reply(text, str(getattr(message, "model", "") or model), tokens_in, u.output_tokens or 0, error)


def _openai(key: str, model: str, system: str, user: str, schema: dict) -> Reply:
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
    u = getattr(resp, "usage", None)
    return Reply(resp.output_text, str(getattr(resp, "model", "") or model),
                 getattr(u, "input_tokens", 0) or 0, getattr(u, "output_tokens", 0) or 0)


def _gemini(key: str, model: str, system: str, user: str, schema: dict) -> Reply:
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
    u = getattr(resp, "usage_metadata", None)
    # token "berpikir" Gemini ditagih sebagai output
    out = (getattr(u, "candidates_token_count", 0) or 0) + (getattr(u, "thoughts_token_count", 0) or 0)
    return Reply(resp.text or "", model, getattr(u, "prompt_token_count", 0) or 0, out,
                 "" if resp.text else "Gemini tidak mengembalikan jawaban.")

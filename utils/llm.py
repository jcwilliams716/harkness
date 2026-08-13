# utils/llm.py — Harkness shared LLM layer
#
# One place for the Anthropic client, the model string, retry/backoff, JSON
# parsing, and — importantly — prompt-cache helpers.
#
# Prompt caching is the main token lever in Harkness. Several stages issue
# multiple calls that share a large, identical prefix (the long-form rules +
# data room text across Parts A/B/C, the roundtable context across the
# memo/questions/DD synthesis, and the investor context + raw excerpts across
# every analyst). Marking that shared prefix with cache_control lets Claude
# reuse it at ~10% of the input cost on the 2nd..Nth call, with byte-identical
# content — so there is no effect on output quality.

import os
import time
import json

import anthropic

client = anthropic.Anthropic()

# Central model string. Override with HARKNESS_MODEL without touching code.
MODEL = os.environ.get("HARKNESS_MODEL", "claude-opus-4-6")


# ── Cache-aware content builders ──────────────────────────────────────────────

def cached(text: str) -> dict:
    """A text block marked as a prompt-cache breakpoint (cache everything up to
    and including this block)."""
    return {"type": "text", "text": text, "cache_control": {"type": "ephemeral"}}


def text_block(text: str) -> dict:
    return {"type": "text", "text": text}


def system_blocks(shared: str, specific: str) -> list[dict]:
    """System prompt split into a cacheable shared prefix and a per-call suffix.
    The shared block must be byte-identical across the calls meant to share it."""
    return [cached(shared), text_block(specific)]


def cached_user(shared: str, task: str) -> list[dict]:
    """A user message whose large shared prefix is cached and whose per-call task
    text follows uncached."""
    return [cached(shared), text_block(task)]


# ── Calls ─────────────────────────────────────────────────────────────────────

def call(system, user, *, max_tokens: int = 2000, temperature: float = 0.2,
         model: str | None = None, max_retries: int = 5) -> str:
    """Single Claude call with rate-limit backoff. `system` and `user` may each be
    a plain string or a list of content blocks (see the builders above).
    Returns the assistant text (markdown JSON fences stripped)."""
    kwargs = {
        "model": model or MODEL,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": [{"role": "user", "content": user}],
    }
    if system is not None:
        kwargs["system"] = system

    for attempt in range(max_retries):
        try:
            response = client.messages.create(**kwargs)
            return response.content[0].text.strip()
        except (anthropic.RateLimitError, anthropic.APIError) as e:
            is_rate = (
                isinstance(e, anthropic.RateLimitError)
                or "rate_limit" in str(e).lower()
                or "429" in str(e)
            )
            if is_rate and attempt < max_retries - 1:
                wait = min(15 * (2 ** attempt), 120)
                print(f"    [RATE LIMIT] Waiting {wait}s ({attempt+1}/{max_retries})...")
                time.sleep(wait)
            else:
                raise
    raise RuntimeError(f"Claude call failed after {max_retries} retries")


# ── JSON helpers ──────────────────────────────────────────────────────────────

def strip_fences(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1] if "\n" in raw else ""
        if raw.endswith("```"):
            raw = raw.rsplit("```", 1)[0]
    return raw.strip()


def parse_json(raw: str, fallback_key: str = "_raw") -> dict:
    try:
        return json.loads(strip_fences(raw))
    except json.JSONDecodeError:
        return {fallback_key: raw, "_parse_error": True}

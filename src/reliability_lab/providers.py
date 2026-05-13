from __future__ import annotations

import os
import random
import time
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

_OPENAI_CHAT_MODEL = "gpt-4o-mini"
# gpt-4o-mini pricing (USD per 1K tokens): input 0.00015, output 0.0006
_OPENAI_INPUT_PRICE = 0.00015
_OPENAI_OUTPUT_PRICE = 0.0006


class ProviderError(RuntimeError):
    """Raised when a fake provider fails."""


@dataclass(slots=True)
class ProviderResponse:
    provider: str
    text: str
    latency_ms: float
    input_tokens: int
    output_tokens: int
    estimated_cost: float


class FakeLLMProvider:
    """Deterministic-enough fake provider for local chaos tests.

    This avoids real API keys while still simulating latency, failures, and cost.
    """

    def __init__(self, name: str, fail_rate: float, base_latency_ms: int, cost_per_1k_tokens: float):
        self.name = name
        self.fail_rate = fail_rate
        self.base_latency_ms = base_latency_ms
        self.cost_per_1k_tokens = cost_per_1k_tokens

    def complete(self, prompt: str) -> ProviderResponse:
        start = time.perf_counter()
        jitter_ms = random.randint(0, 60)
        time.sleep((self.base_latency_ms + jitter_ms) / 1000.0)
        if random.random() < self.fail_rate:
            raise ProviderError(f"{self.name} simulated failure")
        input_tokens = max(1, len(prompt.split()))
        output_tokens = random.randint(20, 80)
        cost = (input_tokens + output_tokens) / 1000.0 * self.cost_per_1k_tokens
        latency_ms = (time.perf_counter() - start) * 1000
        return ProviderResponse(
            provider=self.name,
            text=f"[{self.name}] reliable answer for: {prompt[:60]}",
            latency_ms=latency_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost=cost,
        )


class RealLLMProvider:
    """Calls OpenAI gpt-4o-mini.

    `fail_rate` is an *injected* failure ratio that pre-empts the API call so
    chaos scenarios still exercise the circuit breaker without burning tokens.
    """

    def __init__(self, name: str, fail_rate: float, base_latency_ms: int, cost_per_1k_tokens: float):
        from openai import OpenAI

        self.name = name
        self.fail_rate = fail_rate
        self.base_latency_ms = base_latency_ms  # unused for real provider, kept for parity
        self.cost_per_1k_tokens = cost_per_1k_tokens  # unused; we use OpenAI's real pricing
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY not set in environment / .env")
        self._client = OpenAI(api_key=api_key, timeout=15.0)

    def complete(self, prompt: str) -> ProviderResponse:
        start = time.perf_counter()
        if random.random() < self.fail_rate:
            raise ProviderError(f"{self.name} injected chaos failure")
        try:
            resp = self._client.chat.completions.create(
                model=_OPENAI_CHAT_MODEL,
                messages=[
                    {"role": "system", "content": "You are a concise customer-support assistant. Answer in <=2 sentences."},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=120,
            )
        except Exception as exc:
            raise ProviderError(f"{self.name} openai error: {exc}") from exc
        latency_ms = (time.perf_counter() - start) * 1000
        choice_text = (resp.choices[0].message.content or "").strip()
        usage = resp.usage
        input_tokens = usage.prompt_tokens if usage else max(1, len(prompt.split()))
        output_tokens = usage.completion_tokens if usage else len(choice_text.split())
        cost = (
            input_tokens / 1000.0 * _OPENAI_INPUT_PRICE
            + output_tokens / 1000.0 * _OPENAI_OUTPUT_PRICE
        )
        return ProviderResponse(
            provider=self.name,
            text=f"[{self.name}] {choice_text}",
            latency_ms=latency_ms,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost=cost,
        )

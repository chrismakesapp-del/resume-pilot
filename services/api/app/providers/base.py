import json
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class LLMResult:
    data: dict[str, Any]
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    estimated_cost_usd: float


def extract_json_object(raw_text: str) -> dict[str, Any]:
    """Robustly parse JSON from an LLM response (handling optional markdown code fences)."""
    cleaned = raw_text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        cleaned = cleaned[start : end + 1]
    return json.loads(cleaned)


class LLMProvider(ABC):
    provider_name: str

    def __init__(self, model: str) -> None:
        self.model = model

    @abstractmethod
    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        stage_name: str,
        context_payload: dict[str, Any] | None = None,
    ) -> LLMResult:
        raise NotImplementedError

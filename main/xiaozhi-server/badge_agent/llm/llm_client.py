import json
import re
from pathlib import Path
from typing import Any, Dict, Optional

from config.logger import setup_logging
from core.utils.util import extract_json_from_string

TAG = __name__
logger = setup_logging()

_PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


class LLMClient:
    """封装小智 LLM Provider，供 router 和 tools 调用。"""

    def __init__(self, llm_provider, session_id: str = "badge_agent"):
        self.llm = llm_provider
        self.session_id = session_id

    def load_prompt(self, name: str) -> str:
        path = _PROMPTS_DIR / f"{name}.txt"
        if not path.exists():
            raise FileNotFoundError(f"Prompt file not found: {path}")
        return path.read_text(encoding="utf-8").strip()

    def chat(
        self,
        system_prompt: str,
        user_input: str,
        *,
        temperature: Optional[float] = 0.1,
        max_tokens: Optional[int] = 1024,
    ) -> str:
        kwargs: Dict[str, Any] = {}
        if temperature is not None:
            kwargs["temperature"] = temperature
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens

        result = self.llm.response_no_stream(
            system_prompt,
            user_input,
            **kwargs,
        )
        return (result or "").strip()

    def chat_json(
        self,
        system_prompt: str,
        user_input: str,
        *,
        temperature: Optional[float] = 0.1,
        max_tokens: Optional[int] = 1024,
    ) -> Dict[str, Any]:
        raw = self.chat(
            system_prompt,
            user_input,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return self.parse_json(raw)

    @staticmethod
    def parse_json(text: str) -> Dict[str, Any]:
        cleaned = LLMClient._strip_markdown_fence(text.strip())

        try:
            data = json.loads(cleaned)
            if isinstance(data, dict):
                return data
        except (json.JSONDecodeError, ValueError):
            pass

        extracted = extract_json_from_string(cleaned)
        if extracted:
            try:
                data = json.loads(extracted)
                if isinstance(data, dict):
                    return data
            except (json.JSONDecodeError, ValueError):
                pass

        match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', cleaned, re.DOTALL)
        if match:
            try:
                data = json.loads(match.group(0))
                if isinstance(data, dict):
                    return data
            except (json.JSONDecodeError, ValueError):
                pass

        raise ValueError(f"无法从 LLM 响应中解析 JSON: {text[:200]}")

    @staticmethod
    def _strip_markdown_fence(text: str) -> str:
        if not text.startswith("```"):
            return text
        lines = text.split("\n")
        if lines and lines[-1].strip() == "```":
            return "\n".join(lines[1:-1]).strip()
        return text

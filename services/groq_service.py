import json
import os
from typing import Any

from groq import Groq
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import PromptTemplate
try:
    from langchain_groq import ChatGroq
except ImportError:  # pragma: no cover - optional dependency fallback
    ChatGroq = None


class GroqServiceError(Exception):
    """Raised when Groq-based plan generation fails."""


class GroqService:
    def __init__(self) -> None:
        api_key = os.getenv("GROQ_API_KEY")
        if not api_key:
            raise GroqServiceError("Missing GROQ_API_KEY environment variable.")
        self.api_key = api_key
        self.client = Groq(api_key=api_key)
        # Use a current Groq model by default; can be overridden via env.
        self.model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        self.langchain_llm = (
            ChatGroq(
                api_key=self.api_key,
                model=self.model,
                temperature=0.3,
            )
            if ChatGroq is not None
            else None
        )
        self.json_parser = JsonOutputParser()
        self.langchain_prompt = PromptTemplate.from_template(
            "System instruction: {system_prompt}\n"
            "User request:\n{user_prompt}\n\n"
            "Return only valid JSON.\n"
            "{format_instructions}"
        )

    @staticmethod
    def _validate_plan_schema(payload: dict[str, Any]) -> None:
        if not isinstance(payload, dict):
            raise GroqServiceError("Plan output must be a JSON object.")

        required = {"total_days", "subjects", "plan"}
        if not required.issubset(payload.keys()):
            raise GroqServiceError("Plan JSON missing required keys.")

        if not isinstance(payload.get("total_days"), int):
            raise GroqServiceError("total_days must be an integer.")
        if not isinstance(payload.get("subjects"), list):
            raise GroqServiceError("subjects must be a list.")
        if not isinstance(payload.get("plan"), list):
            raise GroqServiceError("plan must be a list.")

        for item in payload["plan"]:
            if not isinstance(item, dict):
                raise GroqServiceError("Each plan item must be an object.")
            if not isinstance(item.get("day"), int):
                raise GroqServiceError("Each plan item must include integer day.")
            if not isinstance(item.get("tasks"), list):
                raise GroqServiceError("Each plan item must include list tasks.")

    def generate_json_with_retries(
        self,
        prompt: str,
        *,
        max_retries: int = 3,
        system_prompt: str = "You are an expert study planner.",
    ) -> dict[str, Any]:
        previous_output = ""
        last_error: Exception | None = None

        for attempt in range(max_retries):
            try:
                user_prompt = prompt
                if attempt > 0:
                    user_prompt = (
                        "Fix this JSON and return valid JSON only: "
                        f"{previous_output}"
                    )

                # Primary path: LangChain prompt + parser.
                if self.langchain_llm is not None:
                    chain = self.langchain_prompt | self.langchain_llm | self.json_parser
                    parsed = chain.invoke(
                        {
                            "system_prompt": system_prompt,
                            "user_prompt": user_prompt,
                            "format_instructions": self.json_parser.get_format_instructions(),
                        }
                    )
                    if isinstance(parsed, dict):
                        previous_output = json.dumps(parsed)
                        return parsed

            except Exception as exc:
                last_error = exc
                # Fallback path: direct Groq SDK call, then JSON parse.
                try:
                    response = self.client.chat.completions.create(
                        model=self.model,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        temperature=0.3,
                    )
                    content = response.choices[0].message.content if response.choices else None
                    if not content:
                        raise GroqServiceError("Groq returned empty response content.")
                    previous_output = content
                    parsed = json.loads(content)
                    if isinstance(parsed, dict):
                        return parsed
                except Exception as fallback_exc:
                    last_error = fallback_exc

        raise GroqServiceError(
            f"Failed to generate valid JSON after retries: {last_error}"
        )

    def generate_plan(self, prompt: str) -> dict[str, Any]:
        payload = self.generate_json_with_retries(prompt=prompt, max_retries=3)
        self._validate_plan_schema(payload)
        return payload

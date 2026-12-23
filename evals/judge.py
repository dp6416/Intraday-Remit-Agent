"""DeepEval judge: a gateway chat model wrapped so DeepEval metrics can use it."""

import json
import re

from deepeval.models import DeepEvalBaseLLM
from langchain_openai import ChatOpenAI

from remit_agent import config


class GatewayJudge(DeepEvalBaseLLM):
    def __init__(self) -> None:
        self.model = ChatOpenAI(
            model=config.JUDGE_MODEL, api_key=config.OPENAI_API_KEY, base_url=config.LLM_API_BASE,
            temperature=config.TEMPERATURE, timeout=60, max_retries=2,
        )

    def load_model(self):
        return self.model

    def generate(self, prompt: str, schema=None):
        if schema is None:
            return self.model.invoke(prompt).content
        try:
            return self.model.with_structured_output(schema).invoke(prompt)
        except Exception:  # noqa: BLE001 - fall back to parsing JSON from plain text
            text = self.model.invoke(prompt + "\n\nReply with JSON only.").content
            match = re.search(r"\{.*\}", text, re.DOTALL)
            return schema(**json.loads(match.group(0)))

    async def a_generate(self, prompt: str, schema=None):
        return self.generate(prompt, schema)

    def get_model_name(self) -> str:
        return config.JUDGE_MODEL

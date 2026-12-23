"""Turns raw CV and job offer text into structured data with the LLM.

Services depend on `DocumentAnalyzer`, not on Ollama directly, so tests can
swap in a fake analyzer and run without a model.
"""

import logging
from typing import Protocol

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel

from dojo.ai.llm.client import get_chat_model
from dojo.ai.prompts.analysis import CV_ANALYSIS_PROMPT, JOB_ANALYSIS_PROMPT
from dojo.ai.schemas import CandidateProfile, JobRequirements
from dojo.core.config import get_settings
from dojo.core.exceptions import ServiceUnavailableError

logger = logging.getLogger(__name__)

# Keep the prompt inside the model's context window (~8k tokens).
MAX_INPUT_CHARS = 16_000


class DocumentAnalyzer(Protocol):
    def analyze_cv(self, text: str) -> CandidateProfile: ...

    def analyze_job_offer(self, text: str) -> JobRequirements: ...


class LLMDocumentAnalyzer:
    def __init__(self, model: BaseChatModel | None = None) -> None:
        self.model = model or get_chat_model(temperature=0.0)

    def analyze_cv(self, text: str) -> CandidateProfile:
        return self._extract(CV_ANALYSIS_PROMPT, text, CandidateProfile)

    def analyze_job_offer(self, text: str) -> JobRequirements:
        return self._extract(JOB_ANALYSIS_PROMPT, text, JobRequirements)

    def _extract[T: BaseModel](self, prompt: ChatPromptTemplate, text: str, schema: type[T]) -> T:
        chain = prompt | self.model.with_structured_output(schema, method="json_schema")
        try:
            result = chain.invoke({"text": text[:MAX_INPUT_CHARS]})
        except Exception as exc:  # connection refused, model missing, invalid JSON...
            logger.exception("LLM analysis failed")
            raise ServiceUnavailableError(
                "The AI model is unavailable. Is Ollama running?"
            ) from exc
        return schema.model_validate(result)


def get_document_analyzer() -> DocumentAnalyzer:
    """FastAPI dependency; tests override it with a fake."""
    if get_settings().ai_backend == "offline":
        from dojo.ai.offline import OfflineAnalyzer

        return OfflineAnalyzer()
    return LLMDocumentAnalyzer()

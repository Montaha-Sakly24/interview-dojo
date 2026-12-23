"""The one place that knows which LLM we use. Swap providers here only."""

from functools import lru_cache

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_ollama import ChatOllama

from dojo.core.config import get_settings


@lru_cache
def get_chat_model(
    temperature: float = 0.0, model: str | None = None, max_tokens: int = 1024
) -> BaseChatModel:
    """Return a chat model running locally on Ollama.

    temperature 0 for extraction and scoring (stable, repeatable output);
    higher values for creative tasks like generating interview questions.
    `max_tokens` caps the output: a runaway generation must not hang a request.
    `model` overrides the configured one (the evals compare models with it).
    """
    settings = get_settings()
    return ChatOllama(
        model=model or settings.ollama_model,
        base_url=settings.ollama_base_url,
        temperature=temperature,
        num_ctx=8192,
        num_predict=max_tokens,
    )

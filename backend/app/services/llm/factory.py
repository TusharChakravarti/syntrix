
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_openai import ChatOpenAI

from app.core.config import settings


def create_routine_llm() -> BaseChatModel:
    """Create Gemini Flash-Lite for routine investigation tasks."""

    if settings.gemini_api_key is None:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    return ChatGoogleGenerativeAI(
        model=settings.gemini_routine_model,
        google_api_key=settings.gemini_api_key.get_secret_value(),
        timeout=settings.gemini_timeout_seconds,
        max_retries=settings.gemini_max_retries,
        max_output_tokens=2048,
    )


def create_reasoning_llm() -> BaseChatModel:
    """Create Gemini Flash for complex investigation and synthesis."""

    if settings.gemini_api_key is None:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    return ChatGoogleGenerativeAI(
        model=settings.gemini_reasoning_model,
        google_api_key=settings.gemini_api_key.get_secret_value(),
        timeout=settings.gemini_timeout_seconds,
        max_retries=settings.gemini_max_retries,
        max_output_tokens=8192,
    )


def create_fallback_llm() -> BaseChatModel:
    """Create the optional Groq Qwen fallback."""

    if not settings.groq_fallback_enabled:
        raise RuntimeError("Groq Qwen fallback is disabled.")

    if settings.groq_api_key is None:
        raise RuntimeError("GROQ_API_KEY is not configured.")

    return ChatOpenAI(
        model=settings.groq_fallback_model,
        api_key=settings.groq_api_key.get_secret_value(),
        base_url=settings.groq_base_url,
        timeout=settings.groq_timeout_seconds,
        max_retries=settings.groq_max_retries,
    )
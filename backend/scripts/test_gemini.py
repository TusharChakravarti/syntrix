import time

from langchain_google_genai import ChatGoogleGenerativeAI

from app.core.config import settings


PROMPT = """
You are a precise software engineering assistant.

Explain how a dependency graph helps investigate a bug
in a large Java application.

Give:
1. Three practical investigation steps.
2. One limitation of static dependency graphs.

Keep the answer concise and technically accurate.
"""


def test_model(model_name: str) -> None:
    print("\n" + "=" * 65)
    print("Testing:", model_name)
    print("=" * 65)

    llm = ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=settings.gemini_api_key.get_secret_value(),
        temperature=0.2,
        max_output_tokens=1024,
    )

    started = time.perf_counter()

    try:
        response = llm.invoke(PROMPT)

        elapsed = time.perf_counter() - started

        print("\nResponse:\n")
        print(response.content)

        print("\nResponse metadata:")
        print(response.response_metadata)

        print("\nElapsed:", round(elapsed, 2), "seconds")
        print("STATUS: SUCCESS")

    except Exception as exc:
        print("\nSTATUS: FAILED")
        print(type(exc).__name__, str(exc))


def main() -> None:
    if settings.gemini_api_key is None:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    print("Gemini API configuration detected.")

    test_model(settings.gemini_routine_model)
    test_model(settings.gemini_reasoning_model)


if __name__ == "__main__":
    main()
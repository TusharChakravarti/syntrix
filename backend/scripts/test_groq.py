import time
import requests

from app.core.config import settings


def main():
    if settings.groq_api_key is None:
        raise RuntimeError("GROQ_API_KEY is not configured.")

    url = settings.groq_base_url.rstrip("/") + "/chat/completions"

    payload = {
        "model": settings.groq_model,
        "messages": [
            {
                "role": "system",
                "content": "You are a precise software engineering assistant.",
            },
            {
                "role": "user",
                "content": (
                    "Explain how a dependency graph helps investigate "
                    "a bug in a large Java application. Give three "
                    "practical steps and one limitation."
                ),
            },
        ],
        "max_tokens": 1536,
    }

    print("Model:", settings.groq_model)
    started = time.perf_counter()

    try:
        response = requests.post(
            url,
            headers={
                "Authorization": (
                    "Bearer " + settings.groq_api_key.get_secret_value()
                ),
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=settings.groq_timeout_seconds,
        )

        print("HTTP:", response.status_code)
        response.raise_for_status()

        data = response.json()
        choice = data["choices"][0]

        print("\nResponse:\n")
        print(choice["message"]["content"])
        print("\nFinish reason:", choice.get("finish_reason"))
        print("Elapsed:", round(time.perf_counter() - started, 2), "seconds")
        print("\nSTATUS: SUCCESS")

    except requests.RequestException as exc:
        print("\nSTATUS: FAILED")
        print(type(exc).__name__, str(exc))


if __name__ == "__main__":
    main()

from app.services.llm.factory import (
    create_routine_llm,
    create_reasoning_llm,
)


def main():
    prompt = (
        "In two sentences, explain why dependency graphs "
        "are useful for codebase investigation."
    )

    models = [
        ("ROUTINE", create_routine_llm()),
        ("REASONING", create_reasoning_llm()),
    ]

    for role, llm in models:
        print(f"\n========== {role} MODEL ==========")

        response = llm.invoke(prompt)

        content = response.content

        if isinstance(content, list):
            content = "\n".join(
                block["text"]
                for block in content
                if isinstance(block, dict)
                and block.get("type") == "text"
            )

        print(content)
        print("\nFinish reason:", response.response_metadata.get(
            "finish_reason"
        ))


if __name__ == "__main__":
    main()

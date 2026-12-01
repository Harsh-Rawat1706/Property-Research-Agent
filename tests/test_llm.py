from backend.config.llm import llm


def main() -> None:
    response = llm.invoke(
        "Explain real estate investment in 2 sentences."
    )
    print(response.content)


if __name__ == "__main__":
    main()
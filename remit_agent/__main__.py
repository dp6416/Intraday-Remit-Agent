"""Command-line chat for testing the agent locally: uv run python -m remit_agent."""

from remit_agent import config
from remit_agent.pipeline import answer


def main() -> None:
    history: list[dict] = []
    preferences: list[str] = []
    print("Intraday REMIT Agent. Type 'quit' to exit.")
    while True:
        question = input("\nYou: ").strip()
        if question.lower() in {"quit", "exit"}:
            break
        if not question:
            continue
        result = answer(question, history[-config.MAX_HISTORY_MESSAGES:], preferences)
        print(f"\n{result.answer}")
        for pref in result.new_preferences:
            if pref not in preferences:
                preferences.append(pref)
        history += [{"role": "user", "content": question}, {"role": "assistant", "content": result.answer}]


if __name__ == "__main__":
    main()

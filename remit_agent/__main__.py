"""Command-line chat for testing the agent locally: uv run python -m remit_agent."""
from remit_agent import config
from remit_agent.agent import build_agent
from remit_agent.tools import search_regulations_and_reports


TOOLS = [search_regulations_and_reports]
def main():
    while True:
        q=input("Ask or (quit): ").strip()
        if not q:
            continue
        if q.lower() in {"quit", "exit"}:
            break
        agent = build_agent(tools=TOOLS)
    
        result = agent.invoke({"messages":[{"role":"user", "content":q}]})
        print(f"\n{result['messages'][-1].content}\n")


if __name__ == "__main__":
    main()
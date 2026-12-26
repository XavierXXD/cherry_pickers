import sys
from agents.orchestrator import OrchestratorAgent


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python3 main.py <TICKER>")
        sys.exit(1)

    ticker = sys.argv[1].upper().strip()
    orchestrator = OrchestratorAgent()
    result = orchestrator.run(ticker)
    print(result.summary)


if __name__ == "__main__":
    main()

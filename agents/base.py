from dataclasses import dataclass, field
from typing import Any, Dict, List
from abc import ABC, abstractmethod


@dataclass
class AgentResult:
    agent_name: str
    ticker: str
    status: str  # "success" | "degraded" | "error"
    summary: str
    data: Dict[str, Any] = field(default_factory=dict)
    sources: List[str] = field(default_factory=list)


class BaseAgent(ABC):
    name: str = "BaseAgent"

    @abstractmethod
    def run(self, ticker: str) -> AgentResult:
        """Execute the agent's task for the given stock ticker."""
        raise NotImplementedError

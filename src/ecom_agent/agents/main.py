import os
from collections.abc import Sequence
from typing import Any

from deepagents import DeepAgentState
from langchain.agents.middleware import AgentMiddleware, AgentState

from ecom_agent.agents.agent_factory import AgentFactory
from ecom_agent.agents.main_agent_state import MainAgentState
from ecom_agent.middlewares.turn_summary import turn_summary
from ecom_agent.utils.trace_wrapper import trace_wrapper


class MainAgentFactory(AgentFactory):
    @property
    def name(self) -> str:
        return "main_agent"

    def get_state_schema(self) -> type[DeepAgentState] | None:
        return MainAgentState

    def get_middlewares(self) -> Sequence[AgentMiddleware[AgentState[Any], None, Any]]:
        return [turn_summary]


main_agent_factory = MainAgentFactory()

factory = main_agent_factory.factory

factory_with_trace = trace_wrapper(
    factory,
    enviroment=os.getenv("TRACE_ENVIRONMENT"),
)

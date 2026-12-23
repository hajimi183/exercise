from deepagents import DeepAgentState
from langchain.agents.middleware import Runtime, after_agent
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage


def _is_visible_msg(msg: BaseMessage) -> bool:
    if isinstance(msg, HumanMessage):
        return True
    if isinstance(msg, AIMessage):
        if isinstance(msg.content, str):
            return True
        if isinstance(msg.content, list):
            has_tool_call = any(c.get("type") == "tool_use" for c in msg.content)  # type: ignore
            if not has_tool_call:
                return True
    if isinstance(msg, ToolMessage):
        if str(msg.content).startswith("Returning structured response:"):
            return True
    return False


@after_agent
async def turn_summary(state: DeepAgentState, runtime: Runtime):
    """把本次会话中用户可见的消息整理成 turn_summary。"""
    messages = state["messages"]
    summary = [
        {"role": msg.type, "content": msg.content}
        for msg in messages
        if _is_visible_msg(msg)
    ]
    return {"turn_summary": summary}

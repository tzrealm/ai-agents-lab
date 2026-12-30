"""The stage 3 ReAct agent, rebuilt as a LangGraph StateGraph.

    START -> agent --(tool calls?)--> tools -> agent -> ... -> END
                  \\--(step cap hit)--> give_up -> END

Optional human-in-the-loop: with ``require_approval`` set, tool calls whose
name is in that set go through a ``review`` node that pauses the graph with
``interrupt()`` until someone resumes it with ``Command(resume="approve")``
or ``Command(resume="reject")``. Pausing needs a checkpointer.
"""

from __future__ import annotations

from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.types import Command, interrupt

SYSTEM_PROMPT = (
    "You are a careful assistant working in a small file workspace. "
    "Use the calculator for any arithmetic. Base answers on tool results. "
    "When the task is done, reply with a short final answer and no tool calls."
)


# #region state
class AgentState(MessagesState):
    """`messages` (inherited) uses the add_messages reducer: node updates are
    appended, not overwritten. `steps` has no reducer, so each update replaces it.
    With a checkpointer both survive across turns, so `agent` restarts `steps`."""

    steps: int
# #endregion state


def build_agent(
    model: BaseChatModel,
    tools: list[BaseTool],
    *,
    max_steps: int = 8,
    require_approval: frozenset[str] = frozenset(),
    checkpointer=None,
):
    """Wire up and compile the agent graph."""
    model_with_tools = model.bind_tools(tools)

    # #region nodes
    def agent(state: AgentState) -> dict:
        """Call the model once with the full history; count the step."""
        # A human message on top means a new turn. The checkpointer restored the
        # previous turn's count, so start again or a long chat would hit the cap.
        new_turn = isinstance(state["messages"][-1], HumanMessage)
        steps = 0 if new_turn else state.get("steps", 0)
        reply = model_with_tools.invoke([SystemMessage(SYSTEM_PROMPT), *state["messages"]])
        return {"messages": [reply], "steps": steps + 1}

    def give_up(state: AgentState) -> dict:
        """End the run cleanly. Model APIs usually expect a result for every tool
        call, so answer the pending ones or the next turn on this thread may fail."""
        skipped = [ToolMessage("Not run: step limit reached.", tool_call_id=c["id"], status="error")
                   for c in state["messages"][-1].tool_calls]
        return {"messages": [*skipped, AIMessage(f"Stopped: reached the {max_steps}-step limit.")]}
    # #endregion nodes

    # #region review
    def review(state: AgentState) -> Command[Literal["tools", "agent"]]:
        """Pause for a human decision before risky tool calls run."""
        calls = state["messages"][-1].tool_calls
        risky = [c for c in calls if c["name"] in require_approval]
        if not risky:
            return Command(goto="tools")
        # Everything before interrupt() re-runs on resume, so keep it side-effect free.
        decision = interrupt({"question": "Approve these tool calls?", "tool_calls": risky})
        if decision == "approve":
            return Command(goto="tools")
        denied = [ToolMessage("Denied by the user.", tool_call_id=c["id"]) for c in calls]
        return Command(goto="agent", update={"messages": denied})
    # #endregion review

    # #region router
    def route_after_agent(state: AgentState) -> str:
        """The conditional edge: the model's reply decides where we go next."""
        last = state["messages"][-1]
        if not getattr(last, "tool_calls", None):
            return END  # a plain answer ends the run
        if state["steps"] >= max_steps:
            return "give_up"  # iteration cap: our own stop condition
        return "review" if require_approval else "tools"
    # #endregion router

    # #region wiring
    builder = StateGraph(AgentState)
    builder.add_node("agent", agent)
    builder.add_node("tools", ToolNode(tools, handle_tool_errors=True))
    builder.add_node("give_up", give_up)
    builder.add_edge(START, "agent")
    builder.add_edge("tools", "agent")
    builder.add_edge("give_up", END)
    targets = ["tools", "give_up", END]
    if require_approval:
        builder.add_node("review", review)  # routes itself via Command(goto=...)
        targets.append("review")
    builder.add_conditional_edges("agent", route_after_agent, targets)
    return builder.compile(checkpointer=checkpointer)
    # #endregion wiring

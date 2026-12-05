"""A deterministic chat model for offline tests and demos.

LangChain ships fake chat models in ``langchain_core.language_models.fake_chat_models``,
but their ``bind_tools`` is not implemented, which a tool-calling agent needs.
This one is ~30 lines: it replays a fixed list of ``AIMessage`` objects (which may
carry ``tool_calls``) and records every prompt it was given.
"""

from __future__ import annotations

from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult


# #region fake
class ScriptedChatModel(BaseChatModel):
    """Returns the scripted replies in order; repeats the last one when exhausted."""

    replies: list[AIMessage]
    calls: list[list[BaseMessage]] = []
    position: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "ScriptedChatModel":
        return self  # the script already knows which tools it will "call"

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs) -> ChatResult:
        self.calls.append(list(messages))
        # Copy so each turn is a fresh message: add_messages assigns ids in place,
        # and a reused object would replace the earlier turn instead of appending.
        reply = self.replies[min(self.position, len(self.replies) - 1)].model_copy(deep=True)
        self.position += 1
        return ChatResult(generations=[ChatGeneration(message=reply)])
# #endregion fake


def tool_call(name: str, args: dict, call_id: str) -> dict:
    """Build a LangChain tool-call dict."""
    return {"name": name, "args": args, "id": call_id, "type": "tool_call"}


def calls_tools(*calls: dict, text: str = "") -> AIMessage:
    return AIMessage(content=text, tool_calls=list(calls))


def says(text: str) -> AIMessage:
    return AIMessage(content=text)

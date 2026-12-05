from types import SimpleNamespace

from llm import AnthropicLLM, TextBlock, ToolUseBlock


class FakeMessages:
    def __init__(self, response):
        self.response = response
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        return self.response


def test_anthropic_provider_parses_blocks_and_keeps_raw_content() -> None:
    """Exercise AnthropicLLM's parsing with a stand-in client: no SDK, no network."""
    raw = [
        SimpleNamespace(type="thinking", thinking="", signature="sig"),
        SimpleNamespace(type="text", text="Checking."),
        SimpleNamespace(type="tool_use", id="toolu_1", name="get_weather", input={"city": "Paris"}),
    ]
    messages_api = FakeMessages(SimpleNamespace(content=raw, stop_reason="tool_use"))
    llm = object.__new__(AnthropicLLM)  # skip __init__, which would import the SDK
    llm.client = SimpleNamespace(messages=messages_api)
    llm.model, llm.max_tokens = "claude-opus-5-5", 16000

    response = llm.complete(system="sys", messages=[{"role": "user", "content": "hi"}], tools=[])

    assert response.content == [TextBlock("Checking."), ToolUseBlock("toolu_1", "get_weather", {"city": "Paris"})]
    assert response.stop_reason == "tool_use"
    assert response.raw_content is raw  # thinking block preserved for the next request
    sent = messages_api.kwargs
    assert sent["model"] == "claude-opus-5-5" and sent["max_tokens"] == 16000
    assert not {"temperature", "top_p", "top_k", "tool_choice", "thinking"} & set(sent)

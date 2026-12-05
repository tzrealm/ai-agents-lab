# The Agent Loop

An agent is a language model that runs in a loop. On every turn the model reads its context, then either calls a tool or returns a final answer. The harness executes the requested tool, appends the result to the conversation, and calls the model again.

The loop needs explicit stop conditions. A step limit protects against an agent that keeps calling the same tool forever. A cost budget caps how many tokens a single run may spend. A wall-clock timeout catches tools that hang.

ReAct is the best-known pattern for this loop: the model alternates between reasoning about what to do next and acting through a tool call. Each observation from a tool feeds the next round of reasoning.

When a tool fails, the harness should return the error message to the model instead of crashing. Models are often able to recover from a clear error, for example by fixing a malformed argument or trying a different tool.

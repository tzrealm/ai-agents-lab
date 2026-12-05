# Token costs of multi-agent systems

Every subagent is a separate model conversation with its own system prompt, its own instructions, and its own tool results. A multi-agent system therefore spends many more tokens than a single chat or a single agent answering the same question. The extra cost is paid on every run, not once.

The cost is worth paying only when the task is valuable enough. Broad research questions, where more searching finds better sources, can justify the spend. Routine or low-value questions usually cannot.

Teams control cost in a few ways: cap the number of subagents, cap the number of searches each subagent may run, use a smaller and cheaper model for workers while keeping a stronger model for planning and synthesis, and ask workers to return condensed notes instead of raw documents so the lead's context stays small.

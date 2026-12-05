# Context isolation

Context isolation means each worker starts with a fresh context that contains only its own task description, not the lead agent's full history. Isolation keeps each worker focused: it is not distracted by unrelated tool results, and it cannot be confused by other workers' intermediate mistakes.

Isolation also protects the lead agent. Raw search results, long documents, and failed attempts stay inside the worker. Only a condensed summary comes back, so the lead's context window is spent on decisions instead of noise.

The price of isolation is lost context. A worker only knows what its task description tells it. If the description omits the goal, the output format, or the boundaries of the task, the worker may duplicate another worker's effort or answer a slightly different question. Writing a complete task description is the main skill in delegating to subagents.

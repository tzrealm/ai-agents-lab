# Context Windows

The context window is the maximum amount of text a model can read in one call. Everything the model knows during a turn has to fit inside it: the system prompt, the conversation history, tool definitions, tool results, and any retrieved documents.

Long contexts are expensive and slow. They also do not guarantee that the model uses every part equally well. Research on long inputs found that models tend to use information at the beginning and the end of the context better than information buried in the middle.

Context engineering is the practice of choosing what goes into the window on each turn. Typical techniques include summarizing old turns, dropping stale tool results, and loading documents only when they are needed.

Compaction is a specific technique for long sessions: when the history grows too large, the harness replaces older messages with a summary so the conversation can continue.

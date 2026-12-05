# Agent Memory

Short-term memory is the conversation inside the context window. It disappears when the session ends or when old turns are compacted away.

Long-term memory lives outside the model, in files, databases, or vector stores, and the agent reads and writes it through tools. A useful way to classify long-term memory is by what it stores. Episodic memory records specific past events, such as what happened in last week's session. Semantic memory stores facts, such as a user's preferred programming language. Procedural memory stores how to do things, such as instructions, skills, or code.

Writing to memory is a design decision, not a side effect. An agent that saves everything fills its store with noise. Many systems ask the model to decide what is worth remembering, or extract memories in a separate background step after the conversation.

Memories also go stale. A good memory system can update or delete entries when facts change, and it can rank memories by recency and importance as well as relevance.

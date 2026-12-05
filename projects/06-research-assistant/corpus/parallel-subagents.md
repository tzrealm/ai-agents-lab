# Parallel research subagents

Parallel subagents help most when a question has breadth: several independent angles that can be explored at the same time. Each subagent searches one angle, reads the sources it finds, and returns a short summary to the lead agent. Because the subagents run concurrently, the wall-clock time of a broad search can drop sharply compared with one agent searching every angle in turn.

The benefit depends on independence. If the angles are truly separate, such as comparing several products or surveying several time periods, the subagents rarely need each other's results. If each step depends on the previous one, parallel workers mostly wait, and a single agent working sequentially is simpler and just as fast.

A good rule of thumb is to scale the number of subagents with the breadth of the question. A simple factual lookup needs one agent. A comparison of a few options might need one subagent per option.

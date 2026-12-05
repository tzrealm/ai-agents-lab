# Coordination failures

When several agents act in parallel, each one makes small implicit decisions: which definition to use, which style to follow, which edge cases matter. If agents cannot see each other's decisions, their outputs may conflict, and someone has to reconcile them afterwards.

Conflicts are most harmful when agents write to shared state, such as editing the same files or the same document. Read-only work, such as searching and summarizing, is much safer to parallelize because the results are merged by one agent at the end.

Common mitigations are to give every worker the same high-level goal and constraints, to keep writes single-threaded through one agent, to assign each worker a disjoint area of ownership, and to add an explicit merge step that checks the combined result for contradictions.

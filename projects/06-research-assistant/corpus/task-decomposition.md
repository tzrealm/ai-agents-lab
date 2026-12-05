# Task decomposition

The orchestrator's first job is to break a question into subtasks. Good subtasks are independent, cover the question without large overlaps, and are small enough for one worker to finish within its budget.

Each subtask description should state the objective, a suggested starting query, the expected output format, and the boundaries: what is out of scope because another worker covers it. Vague descriptions such as "research the topic" lead to duplicated work and gaps.

Decomposition is dynamic in the orchestrator-workers pattern: the orchestrator decides the subtasks for each specific input rather than following a fixed list written in code. This is what separates it from simple parallelization, where the split is decided in advance by the developer.

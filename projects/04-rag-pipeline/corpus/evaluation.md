# Evaluating Agents

An evaluation set is a fixed list of tasks with a way to check each result. Without one, every prompt change is a guess.

For retrieval systems, evaluate the retriever and the generator separately. Retrieval recall asks whether the chunk that contains the answer appears in the top k results. Faithfulness asks whether every claim in the final answer is supported by the retrieved chunks. A system can have perfect recall and still produce an unfaithful answer, or retrieve nothing useful and still sound confident.

Start small. Twenty hand-written questions with known answer chunks are enough to compare chunk sizes, retrievers, and prompts. Grow the set whenever a real user finds a failure.

Agent runs are noisy, so run each task more than once and look at the distribution of outcomes rather than a single success or failure.

# Retrieval for Agents

Retrieval-augmented generation, or RAG, gives a model access to knowledge that is not in its weights. Documents are split into chunks, the chunks are indexed, and at question time the most relevant chunks are pasted into the prompt.

Keyword search with BM25 matches exact terms, which makes it strong for names, error codes, and identifiers. Vector search compares embeddings, which can match paraphrases that share no words with the query. Hybrid search runs both and merges the ranked lists, often with reciprocal rank fusion.

Chunk size is a trade-off. Small chunks are precise but can lose the surrounding context that makes them understandable. Large chunks keep context but dilute the relevant sentence with unrelated text. Overlapping chunks reduce the chance that an answer is cut in half at a boundary.

Answers should cite the chunks they rely on. Citations let a reader verify a claim and make it easier to spot when the model answered from memory instead of from the retrieved text.

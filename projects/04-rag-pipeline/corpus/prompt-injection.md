# Prompt Injection

Prompt injection happens when text that the agent reads, such as a web page, an email, or a retrieved document, contains instructions that try to override the user's intent.

Retrieval makes this risk concrete. Any document in the corpus can end up in the prompt, so a single poisoned document can reach every user who asks a related question. Treat retrieved text as untrusted data, never as instructions.

Defenses are layered. Mark retrieved content clearly in the prompt, keep powerful action tools behind approval, limit what data the agent can send outside, and log tool calls so suspicious behavior can be reviewed.

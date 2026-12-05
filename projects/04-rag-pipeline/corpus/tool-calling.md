# Tool Calling

A tool is described to the model by a name, a description, and a JSON Schema for its input. The model never runs code itself. It emits a structured tool call, and your program decides whether and how to execute it.

Tool descriptions matter more than most people expect. The model chooses tools by reading their descriptions, so a vague description leads to wrong tool choices. Good descriptions say what the tool does, when to use it, and what it returns.

Information tools such as search or file reads are usually safe to retry. Action tools such as sending email or issuing refunds have side effects, so they deserve confirmation steps, idempotency keys, or human approval.

When several tool calls arrive in one model response, all of their results should be sent back together in a single message, each matched to its call by an id.

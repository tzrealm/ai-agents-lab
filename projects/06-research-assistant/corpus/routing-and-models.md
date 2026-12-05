# Routing and model choice

Routing sends each input to the handler best suited for it. A classifier, which can be a small model or ordinary code, looks at the request and picks a path: a simple question goes to a cheap and fast model, while a hard research question goes to a full multi-agent pipeline.

Routing keeps the expensive path for the cases that need it. Most systems receive many easy requests and a few hard ones, so sending everything through the most capable pipeline wastes money and adds latency.

The same idea applies inside a multi-agent system. The lead agent, which plans and synthesizes, benefits from the strongest model. Workers that run focused searches and summaries can often use a smaller model with little loss in quality.

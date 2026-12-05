# Evaluator loops

In an evaluator loop, one model call produces a draft and another call critiques it against explicit criteria. The generator then revises the draft using the critique, and the cycle repeats. The pattern works well when the criteria are clear and when a revision measurably improves the result, for example adding missing citations or answering the question directly.

Every evaluator loop needs stopping criteria. Typical ones are: the evaluator approves the draft, a maximum number of rounds is reached, or a revision makes no change. Without a round cap, a strict evaluator and a stubborn generator can loop forever and waste tokens.

An evaluator with a fresh context is often a better reviewer than the generator itself, because it judges the draft on its own merits instead of the reasoning that produced it. Clear, checkable criteria make the evaluator's job easier and its verdicts more consistent.

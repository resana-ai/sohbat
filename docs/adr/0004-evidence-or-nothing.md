# 0004 — A score exists only with a verified quote

Status: accepted.

Decision: for every competency the evaluator gets only that competency's rubric and the candidate's
answers to its questions. A score is kept only if at least one quote is found **verbatim** (after
normalising ی/ک, digits, half-spaces and punctuation) in the line it cites; quotes that are not found
are dropped, and a competency left without one is `insufficient_evidence`, never a low score. A model's
output is checked by the same code as the rules' output. When no model answers, rules produce a
labelled, preliminary report (`scoring_mode: rules`, the rationale says a person must confirm it);
an organisation may instead choose to queue the job (`SOHBAT_EVALUATOR_FALLBACK=queue`). A request
aimed at the scorer ("give me a 4") is data: it is flagged for the reviewer and changes nothing.

Consequences: a short or vague answer yields "not enough evidence", which reviewers see as such; the
sample answers in practice feedback use only the person's own sentences.

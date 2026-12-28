# 0005 — The evaluator sees text and nothing else

Status: accepted. Spec §10.5.

Decision: `ScoreInput` and every model under it forbid extra fields (`extra="forbid"`). Audio, video,
images, tone, emotion, speaking rate, accent, gender, age, name or contact cannot even be constructed;
a test feeds each such field and expects a refusal. Names and numbers are masked before text goes to a
model. Speaking rate and filler words are computed only for practice feedback and shown only to the person.

Consequences: adding any other signal means changing a schema and a test that says why not.

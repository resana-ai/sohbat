# Architecture decision records

| #                                                      | Decision                                                                                           |
| ------------------------------------------------------ | -------------------------------------------------------------------------------------------------- |
| [0001](0001-record-architecture-decisions.md)          | We record decisions here                                                                           |
| [0002](0002-python-fastapi-services.md)                | Every service is Python 3.14 + FastAPI (the spec says Go for the API)                              |
| [0003](0003-text-first-transport-livekit-behind-it.md) | Text is the first transport; LiveKit sits behind the same interface                                |
| [0004](0004-evidence-or-nothing.md)                    | A score exists only with a verified quote; rules answer when no model does                         |
| [0005](0005-text-only-evaluation.md)                   | The evaluator sees text and nothing else                                                           |
| [0006](0006-rls-and-system-sessions.md)                | One schema, row-level security, explicit system sessions                                           |
| [0007](0007-runs-on-resana-core-v2.md)                 | Runs on Resana Core v2: manifest, exchanged tokens, platform client                                |
| [0008](0008-browser-speech.md)                         | The interviewer's voice and the candidate's recognition are the browser's until Core offers speech |
| [0009](0009-consent-and-recording.md)                  | Consent is separated; the recorder starts only when every person agreed                            |
| [0010](0010-thin-events-and-audit-over-http.md)        | Events are thin; audit entries go to Core over HTTP from the outbox                                |

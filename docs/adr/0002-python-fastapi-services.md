# 0002 — Every service is Python 3.14 and FastAPI

Status: accepted. **Deviation from the spec**, which names Go for `sohbat-api`.

Context: the engineering handbook fixes one backend stack for every Resana repository. The API,
the conductor and the evaluator share domain code (the interview kit, Persian text handling, quote
verification, the event catalogue); three languages would mean three copies of the rules that decide
fairness and evidence.

Decision: Python 3.14, FastAPI, SQLAlchemy 2.1 async, Alembic, one uv workspace. The realtime part
(turn detection, speech-to-text calls) is I/O bound and CPU-light; turn detection is energy based and
runs per session on the conductor.

Consequences: the API's hot paths are I/O, so a pod handles the 10 requests per second per candidate
the room needs; the conductor's capacity is sessions per pod (20), scaled on CPU.

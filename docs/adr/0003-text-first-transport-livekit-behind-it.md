# 0003 — Text first; LiveKit behind the same interface

Status: accepted.

Context: the room must work on a bad network, with a screen reader, without a media server and without
speech services (Core has batch transcription and no synthesis). The spec's milestone M0 is a voice
loop on LiveKit.

Decision: the conductor talks to a candidate through a `Transport`. `BusTransport` (Valkey streams;
the room's long poll and typed answers) is complete and is what text mode, the browser's own speech
mode and the fallback use. `LiveKitTransport` extends it with the candidate's microphone: a local energy
detector cuts turns (900 ms of silence, or "my answer is finished"), Core's transcription endpoint
turns a turn into text, and the engine receives the same `Inbound` it would from typing. What the
interviewer says is mirrored as captions on the data channel, where the browser speaks it.
LiveKit is optional at every step: no key, no server, an unreachable server, or speech-to-text down all
end in text, announced to the candidate, never in a failed interview.

The media plane is audio only (grants allow one microphone source; no camera, no screen), tokens are
for one room and ten minutes, and the recorder is Egress, audio only, to the product's bucket.

Consequences: the voice loop's latency is a batch transcription call plus the engine, not the 1.2 s
of the spec until Core has streaming transcription and synthesis (docs/integration-requests.md). The
LiveKit client and server code is tested against fakes here; it has not been run against a media
server in this environment.

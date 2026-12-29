# Conductor capacity

**Alert** `SohbatConductorTurns` or `media-capacity` (503 with `Retry-After`) at join.

A conductor pod runs up to 20 interviews. Sessions wait in the Valkey stream `sohbat:waiting` (consumer group
`conductors`); a pod that dies hands its sessions back after 30 seconds.

1. `sohbat_conductor_queue_depth` and `sohbat_conductor_sessions_active` (port 8801 `/metrics`).
2. Scale up (`components.conductor.keda.maxReplicas`); until then candidates are offered text or asynchronous mode by the room.
3. A slow turn (> 1.2 s p99) is usually Core's AI or transcription latency: check [core-unavailable](core-unavailable.md). Follow-up
   selection times out at 800 ms and falls back to the next question, so slowness shows as fewer follow-ups, not as silence.

"""Prometheus metrics and the probes of the worker, on a tiny HTTP server (no framework needed)."""

import anyio
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

SESSIONS_ACTIVE = Gauge("sohbat_conductor_sessions_active", "Interviews this worker is running")
QUEUE_DEPTH = Gauge("sohbat_conductor_queue_depth", "Sessions waiting for a conductor")
SESSIONS = Counter("sohbat_conductor_sessions_total", "Sessions by how they ended", ["outcome"])
TURN_SECONDS = Histogram(
    "sohbat_conductor_turn_seconds",
    "Candidate turn → interviewer reply, text mode",
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 0.7, 1.2, 2.0, 5.0),
)
PROBES = Counter("sohbat_conductor_probe_selection_total", "Follow-up decisions", ["by", "action"])
READY = {"ok": False}


async def serve(port: int) -> None:
    async def handle(stream: anyio.abc.SocketStream) -> None:
        async with stream:
            try:
                data = await stream.receive(2048)
            except anyio.EndOfStream, anyio.BrokenResourceError:
                return
            line = data.split(b"\r\n", 1)[0].decode(errors="ignore")
            path = line.split(" ")[1] if line.count(" ") >= 2 else "/"
            if path.startswith("/metrics"):
                body, status, ctype = generate_latest(), "200 OK", CONTENT_TYPE_LATEST
            elif path.startswith("/readyz"):
                ok = READY["ok"]
                body, status, ctype = (
                    (b"ok" if ok else b"starting"),
                    ("200 OK" if ok else "503 Service Unavailable"),
                    "text/plain",
                )
            else:
                body, status, ctype = b"ok", "200 OK", "text/plain"
            head = f"HTTP/1.1 {status}\r\nContent-Type: {ctype}\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n"
            await stream.send(head.encode() + body)

    listener = await anyio.create_tcp_listener(local_host="0.0.0.0", local_port=port)  # noqa: S104 - container port
    await listener.serve(handle)

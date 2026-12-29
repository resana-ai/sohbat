# Media server (LiveKit)

Voice interviews need `sohbat-media`. When it is down the API's join answers with `transport: "text"` and the
room carries on typing (with the browser's speech where it exists); nothing fails.

1. API log `media_unavailable`; LiveKit's `/` on port 7880; TURN on 443.
2. Recordings: the recorder is Egress, audio only; a finished file arrives as a signed webhook (`/v1/media/webhook`). A recording that
   is missing after a call usually means the candidate did not consent (check `sessions.recording_consent`) or Egress could not reach the bucket.
3. After a media outage nothing needs repairing: interrupted sessions resume from the same question with the link they were sent.

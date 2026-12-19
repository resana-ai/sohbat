import { registerOTel } from "@vercel/otel";

export function register() {
  registerOTel({ serviceName: "sohbat-room" }); // exports OTLP to OTEL_EXPORTER_OTLP_ENDPOINT
}

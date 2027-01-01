# docker buildx bake — every image of the product, multi-arch, with SBOM and provenance.
# Native CI exports each Next image by digest before assigning the joint version tag.
variable "NATIVE_BY_DIGEST" { default = "false" }
variable "TAG" { default = "dev" }
variable "REGISTRY" { default = "ghcr.io/resana-ai/sohbat" }
variable "MIRROR" { default = "docker.io" }

group "default" { targets = ["api", "conductor", "evaluator", "web", "room"] }

target "_python" {
  dockerfile = "deploy/docker/python.Dockerfile"
  platforms  = ["linux/amd64", "linux/arm64"]
  attest     = ["type=provenance,mode=max", "type=sbom"]
  args       = { MIRROR = MIRROR }
}

target "_next" {
  dockerfile = "deploy/docker/next.Dockerfile"
  platforms  = ["linux/amd64", "linux/arm64"]
  attest     = ["type=provenance,mode=max", "type=sbom"]
  args       = { MIRROR = MIRROR }
}

# sohbat-api: the REST API, MCP server, outbox relay and event consumers (python -m sohbat_api)
target "api" {
  inherits = ["_python"]
  args     = { APP = "api" }
  tags     = ["${REGISTRY}/api:${TAG}"]
}

# sohbat-conductor: the realtime interviewer (python -m sohbat_conductor)
target "conductor" {
  inherits = ["_python"]
  args     = { APP = "conductor" }
  tags     = ["${REGISTRY}/conductor:${TAG}"]
}

# sohbat-evaluator: evidence-based reports, practice feedback, scorecard drafts (python -m sohbat_evaluator)
target "evaluator" {
  inherits = ["_python"]
  args     = { APP = "evaluator" }
  tags     = ["${REGISTRY}/evaluator:${TAG}"]
}

# sohbat-web: practice, kits, rounds, reports and the interview assistant (sohbat.resana.ai)
target "web" {
  inherits = ["_next"]
  args     = { APP = "web" }
  tags     = NATIVE_BY_DIGEST == "true" ? [] : ["${REGISTRY}/web:${TAG}"]
}

# sohbat-room: the candidate's interview room (room.sohbat.resana.ai)
target "room" {
  inherits = ["_next"]
  args     = { APP = "room" }
  tags     = NATIVE_BY_DIGEST == "true" ? [] : ["${REGISTRY}/room:${TAG}"]
}

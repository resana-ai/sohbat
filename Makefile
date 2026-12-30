# The same interface in every Resana repository (handbook §5). `make help` lists the targets.
.DEFAULT_GOAL := help
.PHONY: help install dev down seed-demo token lint format test test-unit test-integration test-web e2e \
        openapi events scopes chart images diagrams media media-capture docs config-table check-contracts clean

MIRROR ?= docker.io
export MIRROR
CORE ?= /home/user/resana-core

help: ## list the targets
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

install: ## install Python and JavaScript dependencies from the lockfiles
	uv sync --locked --all-packages
	pnpm install --frozen-lockfile

dev: ## run the whole product locally (web :3800, room :3810, API :8800); Core stand-in unless SOHBAT_PLATFORM_MODE=http
	docker compose up --build --watch

down: ## stop the stack and drop its volumes
	docker compose down --volumes --remove-orphans

demo_token = uv run --locked --package sohbat-api python scripts/dev_token.py | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])'

seed-demo: ## fictional Persian demo data (kits, a round, a few interviews) into the running stack
	@set -eu; \
	if [ -z "$${SEED_TOKEN:-}" ]; then SEED_TOKEN="$$($(demo_token))"; fi; \
	export SEED_TOKEN; \
	docker compose run --rm -e SEED_TOKEN -e SEED_ORG -e SEED_API_URL=http://api:8000 seed

token: ## print an access token of the demo person from the Core in $$DEV_CORE
	@$(demo_token)

lint: ## lint and type-check everything
	uv run ruff check . && uv run ruff format --check . && uv run mypy apps packages scripts
	pnpm -r lint && pnpm -r typecheck

format: ## format Python and TypeScript
	uv run ruff check --fix . && uv run ruff format .

test: ## unit + integration + contract tests (needs Docker for Testcontainers) and the web tests
	uv run pytest --cov
	pnpm -r test

test-unit: ## fast tests only, no Docker
	uv run pytest -m "not integration" apps/api/tests/unit apps/conductor apps/evaluator packages
	pnpm -r test

test-integration: ## API tests against a real PostgreSQL 18, Valkey and MinIO
	uv run pytest -m integration

test-web: ## Vitest of both web apps
	pnpm -r test

e2e: ## end-to-end and accessibility checks of both web apps against the compose stack with demo data
	docker compose up --build --detach --wait
	$(MAKE) seed-demo
	BASE_URL=http://localhost:3800 pnpm --filter sohbat-web e2e --project=desktop-fa --project=mobile-fa --project=desktop-en
	BASE_URL=http://localhost:3810 pnpm --filter sohbat-room e2e --project=desktop-fa --project=mobile-fa --project=desktop-en

openapi: ## export the OpenAPI contract to contracts/openapi/
	uv run python -m sohbat_api.export_openapi > contracts/openapi/sohbat.json

events: ## export the JSON Schema of every published event into contracts/events/
	uv run python -m sohbat_api.events.catalog contracts/events

scopes: ## refresh the snapshot of Core's scope table the manifest test reads
	./scripts/refresh_core_scopes.sh

check-contracts: ## the manifest and the event contracts against Resana Core (needs a Core checkout in $(CORE))
	cd $(CORE) && uv run --frozen python scripts/sync_manifests.py --check $(CURDIR)
	cd $(CORE) && uv run --frozen python -m resana_core.tools.check_event_contracts $(CURDIR)/contracts/events --manifest $(CURDIR)/deploy/resana/product.yaml

chart: ## lint and validate the Helm chart
	helm dependency build deploy/helm/sohbat
	helm lint deploy/helm/sohbat --strict
	helm template sohbat deploy/helm/sohbat | kubeconform -strict -summary -kubernetes-version 1.37.0 \
	  -schema-location default \
	  -schema-location 'https://raw.githubusercontent.com/datreeio/CRDs-catalog/main/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json'

images: ## build every image for the local platform
	docker buildx bake --set '*.platform=' --load

diagrams: ## check the inline Mermaid architecture diagrams in the README
	@grep -q '^```mermaid' README.md

media: ## build the public apps and capture anonymous English screens in docs/media/public-en
	pnpm --filter sohbat-web build
	pnpm --filter sohbat-room build
	$(MAKE) media-capture

media-capture: ## capture the current production builds in a fresh browser
	pnpm --filter sohbat-web exec playwright test e2e/public-demo.spec.ts --project=demo --workers=1

config-table: ## regenerate docs/configuration.md from Settings
	uv run python scripts/config_table.py --write

docs: diagrams media config-table ## all generated documentation

clean: ## remove build output and caches
	rm -rf .pytest_cache .mypy_cache .ruff_cache .hypothesis .coverage coverage.xml \
	  apps/*/.next apps/*/coverage apps/*/playwright-report apps/*/test-results deploy/helm/*/charts

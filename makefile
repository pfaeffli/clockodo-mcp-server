BLUE      := $(shell tput -Txterm setaf 4)
GREEN     := $(shell tput -Txterm setaf 2)
TURQUOISE := $(shell tput -Txterm setaf 6)
WHITE     := $(shell tput -Txterm setaf 7)
YELLOW    := $(shell tput -Txterm setaf 3)
GREY      := $(shell tput -Txterm setaf 1)
RESET     := $(shell tput -Txterm sgr0)

HELP_FUN = \
	%help; \
	use Data::Dumper; \
	while(<>) { \
		if (/^([_a-zA-Z0-9\-%]+)\s*:.*\#\#(?:@([a-zA-Z0-9\-_\s]+))?\t(.*)$$/ \
			|| /^([_a-zA-Z0-9\-%]+)\s*:.*\#\#(?:@([a-zA-Z0-9\-]+))?\s(.*)$$/) { \
			$$c = $$2; $$t = $$1; $$d = $$3; \
			push @{$$help{$$c}}, [$$t, $$d, $$ARGV] unless grep { grep { grep /^$$t$$/, $$_->[0] } @{$$help{$$_}} } keys %help; \
		} \
	}; \
	for (sort keys %help) { \
		printf("${WHITE}%24s:${RESET}\n\n", $$_); \
		for (@{$$help{$$_}}) { \
			printf("%s%25s${RESET}%s  %s${RESET}\n", \
				( $$_->[2] eq "makefile" || $$_->[0] eq "help" ? "${YELLOW}" : "${GREY}"), \
				$$_->[0], \
				( $$_->[2] eq "makefile" || $$_->[0] eq "help" ? "${GREEN}" : "${GREY}"), \
				$$_->[1] \
			); \
		} \
		print "\n"; \
	}

.DEFAULT_GOAL := help

.PHONY: help
help:: ##@Usage Show this help.
	@echo ""
	@printf "%30s " "${YELLOW}TARGETS"
	@echo "${RESET}"
	@echo ""
	@perl -e '$(HELP_FUN)' $(MAKEFILE_LIST)

.PHONY: build-mcp test blackbox-test live-test lint type format format-check manual-test clean security-scan vulnerability-scan license-check docker-scan sbom all-scans

build-mcp:	##@Docker Build clockodo-mcp:latest image
	docker build -t clockodo-mcp:latest .

test:	##@Testing Run pytest with coverage in container
	docker compose -f docker-compose.test.yml run --rm test

blackbox-test:	##@Testing Run only the black-box MCP suite (tests/blackbox) in container
	docker compose -f docker-compose.test.yml run --rm test pytest -o cache_dir=/tmp/.pytest_cache -m blackbox /app/tests/blackbox

LIVE_IMAGE := clockodo-mcp-live-test

live-test:	##@Testing Run the live QA suite against a Clockodo TEST company (needs manual-test/.env.live)
	@test -f manual-test/.env.live || { echo "manual-test/.env.live missing: copy manual-test/.env.live.template and fill it in (trial company only!)"; exit 1; }
	docker build -q -f Dockerfile.dev -t $(LIVE_IMAGE) .
	docker run --rm --env-file manual-test/.env.live -v "$(PWD):/app:ro" -w /app \
		-e PYTHONPATH=/app/src -e PYTHONDONTWRITEBYTECODE=1 \
		$(LIVE_IMAGE) python manual-test/live_test.py

lint:	##@Code-Quality Run pylint, ruff, and isort check in container
	docker compose -f docker-compose.test.yml run --rm lint sh -c "pylint src/clockodo_mcp tests && ruff check --no-cache src tests && isort --check-only src tests"

type:	##@Code-Quality Run mypy type checking in container
	docker compose -f docker-compose.test.yml run --rm type

format:	##@Code-Quality Format code with black and isort in container
	docker compose -f docker-compose.test.yml run --rm -v .:/app -w /app style-check sh -c "black --no-cache /app/src /app/tests && isort /app/src /app/tests"

format-check:	##@Code-Quality Check code formatting with black and isort in container
	docker compose -f docker-compose.test.yml run --rm style-check sh -c "black --check --no-cache /app/src /app/tests && isort --check-only /app/src /app/tests"

manual-test:	##@Manual Start Jupyter notebook for manual testing
	docker compose -f docker-compose.test.yml up jupyter

clean:	##@Cleanup Remove build artifacts and cache
	rm -rf build/ dist/ *.egg-info .pytest_cache .mypy_cache .ruff_cache tests/.coverage.xml tests/.junit.xml
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type f -name "*.pyc" -delete

vulnerability-scan:	##@Security Run Trivy vulnerability scanner on Docker image
	@echo "${BLUE}Running Trivy vulnerability scan...${RESET}"
	@if [ -f .trivyignore ]; then \
		docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
			-v $(PWD)/.trivyignore:/.trivyignore \
			aquasec/trivy:latest image --ignorefile /.trivyignore \
			--severity CRITICAL,HIGH,MEDIUM clockodo-mcp:latest; \
	else \
		docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
			aquasec/trivy:latest image --severity CRITICAL,HIGH,MEDIUM clockodo-mcp:latest; \
	fi

docker-scan:	##@Security Run Dockle security best practices scanner
	@echo "${BLUE}Running Dockle container security scan...${RESET}"
	docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
		goodwithtech/dockle:latest --exit-code 1 --exit-level fatal \
		-af settings.py \
		-i DKL-DI-0005 \
		-i DKL-DI-0004 \
		clockodo-mcp:latest

license-check:	##@Security Check Python dependencies licenses
	@echo "${BLUE}Checking dependency licenses...${RESET}"
	@pip install pip-licenses >/dev/null 2>&1 || true
	@pip-licenses --format=markdown --output-file=licenses.md
	@echo "${GREEN}License report saved to licenses.md${RESET}"
	@echo ""
	@echo "${BLUE}Checking for copyleft licenses...${RESET}"
	@if pip-licenses | grep -iE "(GPL|AGPL)" | grep -v "LGPL"; then \
		echo "${YELLOW}⚠️  Warning: Found copyleft licenses that may require attention${RESET}"; \
		pip-licenses | grep -iE "(GPL|AGPL)" | grep -v "LGPL"; \
	else \
		echo "${GREEN}✅ No problematic licenses found${RESET}"; \
	fi

sbom:	##@Security Generate Software Bill of Materials (SBOM)
	@echo "${BLUE}Generating SBOM...${RESET}"
	docker run --rm -v /var/run/docker.sock:/var/run/docker.sock \
		-v $(PWD):/out \
		anchore/syft:latest clockodo-mcp:latest -o spdx-json=/out/sbom.spdx.json
	@echo "${GREEN}SBOM saved to sbom.spdx.json${RESET}"

security-scan: vulnerability-scan docker-scan	##@Security Run all Docker security scans

all-scans: build-mcp security-scan license-check sbom	##@Security Build image and run all security scans

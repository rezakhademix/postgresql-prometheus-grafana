# Repository Guidelines

## Project Structure & Module Organization

This repository runs PostgreSQL, postgres-exporter, Prometheus, and Grafana through Docker Compose.

- `docker-compose.yml` defines services, networking, ports, and persistent volumes.
- `docker/prometheus/prometheus.yml` defines scrape targets and the default 15-second scrape interval.
- `grafana-dashboard-to-import.json` is the dashboard imported manually into Grafana.
- `.env.example` documents local configuration; `makefile` wraps container commands.
- `README.md` explains setup and dashboard filters; `tests/` contains Python regression tests. There is no application source directory.

## Build, Test, and Development Commands

Docker is required; GNU Make is optional. No compilation step is needed because services use published images.

- `cp .env.example .env`: initialize local settings; replace example passwords before starting. The makefile requires `.env`.
- `docker compose config --quiet`: validate Compose configuration and variable substitution.
- `docker compose up -d` / `make up`: start the stack.
- `docker compose ps`: inspect this stack; `make ps` lists all running Docker containers.
- `docker compose logs postgresql-exporter prometheus`: investigate collection problems.
- `docker compose down` / `make down`: stop the stack while retaining volumes.
- `make down-volumes`: stop services and delete persistent data; use only for intentional resets.

## Coding Style & Naming Conventions

Preserve existing formatting: four-space nesting in Compose, two spaces in Prometheus YAML and dashboard JSON, and tabs for Make recipes. Use descriptive lowercase service names and uppercase environment variables such as `GRAFANA_PORT`. No formatter or linter is configured. Keep dashboard changes focused and preserve panel IDs and `${DS_PROMETHEUS}` references.

## Testing Guidelines

Run `python3 -m unittest discover -s tests -v` for Compose, presentation, and PromQL regression tests using Docker and `promtool`. No coverage threshold is configured. Validate JSON with `python3 -m json.tool grafana-dashboard-to-import.json > /dev/null` and run Compose validation above. For query changes, verify the `postgresql` target is UP, then import the dashboard and check panels and filters. Keep rate windows distinct from the scrape interval.

## Commit & Pull Request Guidelines

History mixes short imperative messages with `feat:` and `fix:` prefixes; prefer concise, scoped messages such as `fix: correct transaction rate units`. PRs should explain the change, list validation performed, link relevant issues, and include screenshots for visible dashboard changes. Update `README.md` when setup or filter behavior changes.

## Security & Configuration Tips

Never commit `.env` or real credentials; `.env` is ignored. Keep container-to-container addresses based on Compose service names, such as `http://prometheus:9090`. Review published ports before exposing this stack beyond local development.

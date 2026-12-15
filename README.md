# Monitor PostgreSQL With Prometheus and Grafana

[If you need a complete guide please head to this medium story!
](https://rezakhademix.medium.com/a-complete-guide-to-monitor-postgresql-with-prometheus-and-grafana-5611af229882)

## Dashboard preview

![PostgreSQL dashboard overview with configuration, exporter resources, and active sessions](docs/images/postgresql-dashboard-overview.png)

![PostgreSQL database statistics with transactions, locks, row rates, cache hits, and checkpoint activity](docs/images/postgresql-dashboard-database-stats.png)

## Requirements
* Install Docker

## Not Essential 
* Install GNU Make (Not essential)

## Use the following command to run

1. Copy the example configuration: `cp .env.example .env`.
2. Edit `.env` and replace `DB_PASSWORD` and `GRAFANA_PASSWORD`. Single-quote passwords containing `$` or `#` so Docker Compose reads them literally, for example `DB_PASSWORD='example/a#b$c'`. Never commit `.env`.
3. Validate configuration: `docker compose config --quiet`. Required settings fail early if missing or empty.
4. Start the stack: `docker compose up -d` (or `make up`).

`DB_HOST=postgresql` addresses the database inside the Compose network. `DB_PORT` controls the published **host** port; use a different value if host port 5432 is occupied. The exporter always uses container port 5432 and receives credentials separately, so reserved characters in passwords do not need URI encoding.

## Import the Grafana dashboard

1. Open Grafana at `http://localhost:${GRAFANA_PORT:-3000}` and sign in with the `admin` user and the value of `GRAFANA_PASSWORD`.
2. Add a Prometheus data source whose URL is `http://prometheus:9090` when Grafana is running in this Compose stack.
3. Import `grafana-dashboard-to-import.json`, then select your Prometheus data source in the dashboard's **datasource** dropdown.

The dashboard variables are filters over Prometheus labels:

- **datasource** selects the Prometheus data source added above.
- **Job** selects the Prometheus scrape job. The default `postgresql` job scrapes `postgresql-exporter:9187`.
- **Instance** selects the exporter endpoint within the selected job. The default is `postgresql-exporter:9187`.
- **Interval** controls the range vector used by rate calculations. Auto is normally appropriate; choose a longer value when viewing a long time range or a shorter value for more responsive detail.
- **Database** filters panels by PostgreSQL database name. `All` includes every database.
- **Lock table** filters lock panels by PostgreSQL lock mode.

Older versions of this dashboard used **Namespace** and **Release**, which are Kubernetes/Helm labels. This repository runs with Docker Compose, so it does not create `kubernetes_namespace` or `release` labels; the dashboard now uses **Job** instead. If a previously imported copy still shows those variables, re-import the current JSON or update its Prometheus queries accordingly.

The Prometheus scrape interval is configured separately in `docker/prometheus/prometheus.yml` and defaults to 15 seconds. The dashboard's `Interval` variable changes query lookback windows; it does not change how often Prometheus scrapes PostgreSQL.

## Reading the measurements

- The dashboard targets PostgreSQL 15 and postgres-exporter **v0.21.1**, pinned in Compose. Check metric compatibility before upgrading either component; PostgreSQL 17 moved checkpoint statistics to a different view.
- **Exporter CPU Usage**, **Exporter Memory Usage**, and **Exporter Open File Descriptors** measure the exporter process. PostgreSQL/host CPU, memory, and load require separate resource collectors. CPU 100% means one core.
- **Cumulative Rows** cards show counters since PostgreSQL statistics were reset, not totals for the selected time range. Row-rate panels count rows per second, not SQL statements; **Rows Fetched via Index Scans** excludes sequential scans.
- **Active sessions** and **Idle sessions** total connections by database and state across users and applications. Idle sessions include aborted transactions; session and lock panels retain zero values.
- **Temp File Write Rate** is average bytes per second over the selected Interval. It uses a neutral stat display because no universal disk-capacity threshold exists.
- **Cache Hit Rate** measures PostgreSQL shared-buffer hits, excludes the operating system cache, and is undefined when no blocks were accessed. **Effective Cache** is a planner setting, not measured memory usage.
- **Checkpoint Processing Time** converts milliseconds per second to a fraction displayed as a percentage. Write time includes checkpoint pacing, so this is not disk saturation.
- Legends show rates or counts without summing samples. To obtain an event total for a period, use `increase(counter[$__range])`, not the sum of sampled rates.

After updating the JSON, re-import it into Grafana; existing imported dashboards do not update automatically.

## Validation

Run `python3 -m unittest discover -s tests -v`. The regression tests use Docker's `promtool` to evaluate the dashboard's actual queries against synthetic metrics, including session aggregation, zero counts, counter resets, and unit conversions. They also validate Compose credentials and dashboard presentation. No running stack is required; the Prometheus image is pulled if absent.

If `promtool` is installed locally, use `PROMTOOL=/path/to/promtool python3 -m unittest discover -s tests -v` to avoid pulling the test container. Docker Compose is still required for configuration tests.

For live validation, start the stack, confirm the `postgresql` target is UP at `http://localhost:9090/targets` (or your configured Prometheus port), then import the JSON into Grafana and exercise the database and lock filters.

## You'll be able to monitor  
* Row fetch/insert/update/delete rates
* Locks & Dead Locks
* Connections
* Exporter CPU, memory, and file descriptors
* Shared Buffers
* Cumulative row counters
* Database Cache
* Configured parallel worker limits
* Transactions
* Sessions
* and so much more...
  

## Ports
The containers and their exposed ports are:

-   **postgresql** - `:5432`
-   **prometheus** - `:9090`
-   **grafana** - `:3000`
-   **postgresql-exporter** - `:9187`



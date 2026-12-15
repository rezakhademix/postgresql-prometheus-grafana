"""Evaluate dashboard PromQL with promtool and validate Compose/presentation.

Run: python3 -m unittest discover -s tests -v
Requires Docker. Set PROMTOOL to a local promtool executable to avoid a container.
"""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
DASHBOARD = json.loads((ROOT / "grafana-dashboard-to-import.json").read_text())
PANELS = {panel["id"]: panel for panel in DASHBOARD["panels"]}
LABELS = {"job": "postgresql", "instance": "postgresql-exporter:9187"}
VARIABLES = {
    "$job": "postgresql",
    "$instance": "postgresql-exporter:9187",
    "$datname": "monitoring|other",
    "$mode": ".*",
    "$interval": "1m",
}


def labels(values):
    return "{" + ",".join(f"{key}={json.dumps(value)}" for key, value in sorted(values.items())) + "}"


def series(metric, values, **extra):
    return {"series": metric + labels({**LABELS, **extra}), "values": values}


def sample(value, **extra):
    return {"labels": labels(extra), "value": value}


def query_test(panel_id, expected, target=0):
    expression = PANELS[panel_id]["targets"][target]["expr"]
    for variable, value in VARIABLES.items():
        expression = expression.replace(variable, value)
    return {"expr": expression, "eval_time": "1m", "exp_samples": expected}


def compose_config(env_file):
    # Ignore ambient application settings so the fixture is reproducible.
    environment = {key: value for key, value in os.environ.items()
                   if key not in {"DB_USERNAME", "DB_PASSWORD", "DB_NAME", "DB_HOST", "DB_PORT",
                                  "GRAFANA_PASSWORD", "GRAFANA_PORT", "PROMETHEUS_PORT"}}
    return subprocess.run(
        ["docker", "compose", "--env-file", str(env_file), "-f", str(ROOT / "docker-compose.yml"),
         "config", "--format", "json"],
        env=environment, capture_output=True, text=True,
    )


class DashboardTests(unittest.TestCase):
    def test_promql_behavior(self):
        active = [
            series("pg_stat_activity_count", "2+0x4", datname="monitoring", state="active", usename="alice", application_name="web"),
            series("pg_stat_activity_count", "3+0x4", datname="monitoring", state="active", usename="bob", application_name="worker"),
            series("pg_stat_activity_count", "0+0x4", datname="other", state="active"),
            series("pg_stat_activity_count", "100+0x4", datname="monitoring", state="active", job="unrelated"),
            series("pg_stat_activity_count", "100+0x4", datname="monitoring", state="active", instance="unrelated:9187"),
        ]
        idle = [
            series("pg_stat_activity_count", "10+0x4", datname="monitoring", state="idle"),
            series("pg_stat_activity_count", "2+0x4", datname="monitoring", state="idle in transaction"),
            series("pg_stat_activity_count", "1+0x4", datname="monitoring", state="idle in transaction (aborted)", usename="alice"),
            series("pg_stat_activity_count", "2+0x4", datname="monitoring", state="idle in transaction (aborted)", usename="bob"),
            series("pg_stat_activity_count", "9+0x4", datname="monitoring", state="idle in transaction aborted"),
        ]
        cases = [{
            "name": "session totals, isolation, literal aborted state, and zero activity",
            "input_series": active + idle,
            "promql_expr_test": [
                query_test(1, [sample(5, datname="monitoring", state="active"), sample(0, datname="other", state="active")]),
                query_test(4, [sample(10, datname="monitoring", state="idle"), sample(2, datname="monitoring", state="idle in transaction"),
                               sample(3, datname="monitoring", state="idle in transaction (aborted)")]),
            ],
        }, {
            "name": "zero locks remain visible",
            "input_series": [series("pg_locks_count", "0+0x4", datname="monitoring", mode="accesssharelock")],
            "promql_expr_test": [query_test(3, [sample(0, __name__="pg_locks_count", **LABELS, datname="monitoring", mode="accesssharelock")])],
        }]
        row_metrics = [
            ("pg_stat_database_tup_fetched", 5, 10),
            ("pg_stat_database_tup_inserted", 6, 11),
            ("pg_stat_database_tup_updated", 8, 12),
            ("pg_stat_database_tup_deleted", 7, None),
            ("pg_stat_database_tup_returned", 14, None),
        ]
        for metric, rate_panel, cumulative_panel in row_metrics:
            assertions = [query_test(rate_panel, [sample(10, **LABELS, datname="monitoring"), sample(20, **LABELS, datname="other")])]
            if cumulative_panel:
                assertions.append(query_test(cumulative_panel, [sample(4800)]))
            cases.append({
                "name": metric + " row rates and cumulative counts",
                "input_series": [series(metric, "1000+150x4", datname="monitoring"),
                                 series(metric, "2000+300x4", datname="other"),
                                 series(metric, "9000+150x4", datname="excluded")],
                "promql_expr_test": assertions,
            })
        cases.extend([{
            "name": "checkpoint milliseconds converted to fraction of elapsed time",
            "input_series": [series("pg_stat_bgwriter_checkpoint_write_time_total", "0+7500x4"),
                             series("pg_stat_bgwriter_checkpoint_sync_time_total", "0+1500x4")],
            "promql_expr_test": [query_test(70, [sample(0.5, **LABELS)]), query_test(70, [sample(0.1, **LABELS)], target=1)],
        }, {
            "name": "buffer rates use current exporter metric names",
            "input_series": [series("pg_stat_bgwriter_" + name + "_total", "0+150x4")
                             for name in ("buffers_backend", "buffers_alloc", "buffers_backend_fsync", "buffers_checkpoint", "buffers_clean")],
            "promql_expr_test": [query_test(64, [sample(10, **LABELS)], target=index) for index in range(5)],
        }, {
            "name": "temporary write rate averages the window rather than its last pair",
            "input_series": [series("pg_stat_database_temp_bytes", "0 150 300 600 600", datname="monitoring")],
            "promql_expr_test": [query_test(68, [sample(10, **LABELS, datname="monitoring")])],
        }, {
            "name": "temporary write rate handles a counter reset",
            "input_series": [series("pg_stat_database_temp_bytes", "1000 1150 150 300 450", datname="monitoring")],
            "promql_expr_test": [query_test(68, [sample(10, **LABELS, datname="monitoring")])],
        }, {
            "name": "cache hit fraction",
            "input_series": [series("pg_stat_database_blks_hit", "0+135x4", datname="monitoring"),
                             series("pg_stat_database_blks_read", "0+15x4", datname="monitoring")],
            "promql_expr_test": [query_test(62, [sample(0.9, **LABELS, datname="monitoring")])],
        }, {
            "name": "exporter CPU uses percent of one core",
            "input_series": [series("process_cpu_seconds_total", "0+7.5x4")],
            "promql_expr_test": [query_test(22, [sample(50)])],
        }])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dashboard.json"
            # JSON is a YAML subset accepted by promtool; no Python YAML dependency.
            path.write_text(json.dumps({"evaluation_interval": "15s", "fuzzy_compare": True,
                                        "tests": [dict(interval="15s", **case) for case in cases]}))
            if os.environ.get("PROMTOOL"):
                command = [os.environ["PROMTOOL"], "test", "rules", str(path)]
            else:
                config = compose_config(ROOT / ".env.example")
                self.assertEqual(config.returncode, 0, config.stderr)
                image = json.loads(config.stdout)["services"]["prometheus"]["image"]
                command = ["docker", "run", "--rm", "--entrypoint", "promtool", "-v", f"{directory}:/tests:ro", image,
                           "test", "rules", "/tests/dashboard.json"]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_measurement_presentation(self):
        for panel in PANELS.values():
            self.assertNotIn("sum", panel.get("options", {}).get("legend", {}).get("calcs", []), panel["title"])
            if any("process_" in target.get("expr", "") for target in panel.get("targets", [])):
                self.assertIn("Exporter", panel["title"])
        for panel_id in (10, 11, 12):
            self.assertIn("Cumulative", PANELS[panel_id]["title"])
            self.assertIn("reset", PANELS[panel_id]["description"])
        self.assertEqual(PANELS[68]["type"], "stat")
        self.assertEqual(PANELS[68]["options"]["colorMode"], "none")
        self.assertEqual(PANELS[68]["fieldConfig"]["defaults"]["unit"], "Bps")
        for panel_id in (62, 70):
            self.assertEqual(PANELS[panel_id]["fieldConfig"]["defaults"]["unit"], "percentunit")
        for panel_id in (5, 6, 7, 8, 14):
            self.assertEqual(PANELS[panel_id]["fieldConfig"]["defaults"]["unit"], "suffix:rows/s")

    def test_compose_preserves_reserved_password_characters(self):
        password = "example/a#b$c@d:e?f%g=h"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text("DB_USERNAME=monitor\nDB_NAME=monitoring\nDB_PORT=55432\n"
                            f"DB_PASSWORD='{password}'\nGRAFANA_PASSWORD=example-only\n")
            result = compose_config(path)
        self.assertEqual(result.returncode, 0, result.stderr)
        services = json.loads(result.stdout)["services"]
        exporter = services["postgresql-exporter"]
        # Compose escapes dollars in serialized configuration for safe re-reading.
        serialized_password = password.replace("$", "$$")
        self.assertEqual(exporter["environment"]["DATA_SOURCE_PASS"], serialized_password)
        self.assertEqual(services["postgresql"]["environment"]["POSTGRES_PASSWORD"], serialized_password)
        self.assertEqual(exporter["environment"]["DATA_SOURCE_USER"], "monitor")
        self.assertNotIn("DATA_SOURCE_NAME", exporter["environment"])
        self.assertEqual(exporter["command"], ["--datasource.uri=postgresql:5432/monitoring?sslmode=disable"])
        self.assertEqual(exporter["image"], "prometheuscommunity/postgres-exporter:v0.21.1")
        self.assertEqual(services["postgresql"]["ports"][0]["published"], "55432")

    def test_missing_credentials_fail_before_startup(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text("")
            result = compose_config(path)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Set ", result.stderr)


if __name__ == "__main__":
    unittest.main()

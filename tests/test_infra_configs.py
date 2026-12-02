"""Static checks on the infrastructure files (no Docker needed).
They catch typos such as a missing mounted file or a Deployment without probes."""
import json
import pathlib

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load_all(path):
    return [d for d in yaml.safe_load_all(path.read_text()) if d]


def test_all_yaml_parses():
    files = [*ROOT.glob("*.yml"), *ROOT.glob("*/*.yml"), *ROOT.glob("kubernetes/*.yaml"),
             *ROOT.glob("grafana/provisioning/*/*.yml"), *ROOT.glob(".github/workflows/*.yml")]
    assert len(files) >= 10
    for f in files:
        load_all(f)


def test_compose_references_exist():
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text())
    declared = set(compose["volumes"])
    for name, svc in compose["services"].items():
        if "build" in svc:
            ctx = ROOT / svc["build"]["context"]
            assert ctx.is_dir(), f"{name}: build context missing"
            if "dockerfile" in svc["build"]:
                assert (ctx / svc["build"]["dockerfile"]).is_file(), f"{name}: Dockerfile missing"
            else:
                assert (ctx / "Dockerfile").is_file()
        for vol in svc.get("volumes", []):
            src = vol.split(":")[0]
            if src.startswith("."):
                assert (ROOT / src).exists(), f"{name}: mounted path {src} missing"
            else:
                assert src in declared, f"{name}: volume {src} not declared"
        for dep in (svc.get("depends_on") or []):
            assert dep in compose["services"]


def test_no_hardcoded_credentials_in_compose():
    text = (ROOT / "docker-compose.yml").read_text()
    for key in ("POSTGRES_PASSWORD", "GF_SECURITY_ADMIN_PASSWORD", "API_KEY"):
        for line in text.splitlines():
            if key in line and ":" in line:
                assert "${" in line, f"hardcoded value on: {line.strip()}"
    assert (ROOT / ".env.example").exists() and (ROOT / ".gitignore").read_text().count(".env") >= 1


def test_kubernetes_deployments_have_limits_and_probes():
    deployments = [d for f in ROOT.glob("kubernetes/*.yaml") for d in load_all(f) if d["kind"] == "Deployment"]
    assert len(deployments) == 11
    for d in deployments:
        for c in d["spec"]["template"]["spec"]["containers"]:
            where = f"{d['metadata']['name']}/{c['name']}"
            assert "limits" in c["resources"] and "requests" in c["resources"], f"{where}: resources"
            assert "readinessProbe" in c and "livenessProbe" in c, f"{where}: probes"


def test_kubernetes_secret_template_has_no_real_values():
    secret = load_all(ROOT / "kubernetes" / "secrets.template.yaml")[0]
    assert secret["kind"] == "Secret" and secret["stringData"]["API_KEY"] == "REPLACE_ME"


def test_grafana_dashboard_is_well_formed():
    dash = json.loads((ROOT / "grafana/dashboards/cloudpulse-overview.json").read_text())
    ids = [p["id"] for p in dash["panels"]]
    assert len(ids) == len(set(ids))
    assert all(p["targets"] and p["targets"][0]["expr"] for p in dash["panels"])


def test_prometheus_uses_file_sd_for_registered_apps():
    cfg = yaml.safe_load((ROOT / "prometheus/prometheus.yml").read_text())
    jobs = {j["job_name"]: j for j in cfg["scrape_configs"]}
    assert "file_sd_configs" in jobs["cloudpulse-apps"]


def test_collector_pipelines_cover_traces_and_logs():
    cfg = yaml.safe_load((ROOT / "otel-collector/otel-collector-config.yml").read_text())
    pipes = cfg["service"]["pipelines"]
    assert pipes["traces"]["exporters"] == ["otlp/jaeger"] and pipes["logs"]["exporters"] == ["otlphttp/loki"]

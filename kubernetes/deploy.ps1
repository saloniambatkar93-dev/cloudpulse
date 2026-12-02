# Deploys CloudPulse to Minikube on Windows.  Run from the repo root:  .\kubernetes\deploy.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

if (-not (Test-Path .env)) { throw "Create .env first (copy .env.example and change the secrets)." }
$cfg = @{}
Get-Content .env | Where-Object { $_ -match '^\s*[^#\s][^=]*=' } | ForEach-Object {
  $k, $v = $_ -split '=', 2; $cfg[$k.Trim()] = $v.Trim()
}

Write-Host "==> Building images inside Minikube"
minikube image build -t cloudpulse/backend:latest -f backend/Dockerfile .
foreach ($s in "user", "order", "payment") {
  minikube image build -t "cloudpulse/$s-service:latest" -f "services/$s-service/Dockerfile" .
}
minikube image build -t cloudpulse/frontend:latest frontend

Write-Host "==> Namespace, secret, config maps"
kubectl apply -f kubernetes/00-namespace.yaml
kubectl -n cloudpulse create secret generic cloudpulse-secrets `
  "--from-literal=API_KEY=$($cfg.API_KEY)" `
  "--from-literal=POSTGRES_USER=$($cfg.POSTGRES_USER)" `
  "--from-literal=POSTGRES_PASSWORD=$($cfg.POSTGRES_PASSWORD)" `
  "--from-literal=POSTGRES_DB=$($cfg.POSTGRES_DB)" `
  "--from-literal=GRAFANA_ADMIN_USER=$($cfg.GRAFANA_ADMIN_USER)" `
  "--from-literal=GRAFANA_ADMIN_PASSWORD=$($cfg.GRAFANA_ADMIN_PASSWORD)" `
  --dry-run=client -o yaml | kubectl apply -f -

function Apply-Cm($name, $source) {
  kubectl -n cloudpulse create configmap $name $source --dry-run=client -o yaml | kubectl apply -f -
}
Apply-Cm loki-config "--from-file=loki-config.yml=loki/loki-config.yml"
Apply-Cm otel-collector-config "--from-file=config.yml=otel-collector/otel-collector-config.yml"
Apply-Cm grafana-datasources "--from-file=datasources.yml=grafana/provisioning/datasources/datasources.yml"
Apply-Cm grafana-dashboard-provider "--from-file=dashboards.yml=grafana/provisioning/dashboards/dashboards.yml"
Apply-Cm grafana-dashboards "--from-file=grafana/dashboards/"

Write-Host "==> Applying manifests"
foreach ($f in "10-postgres", "20-observability", "30-services", "40-platform") { kubectl apply -f "kubernetes/$f.yaml" }
foreach ($d in "postgres","prometheus","loki","jaeger","otel-collector","grafana","user-service","payment-service","order-service","backend","frontend") {
  kubectl -n cloudpulse rollout status "deployment/$d" --timeout=240s
}

Write-Host ""
Write-Host "Done. Open the UIs with:"
Write-Host "  minikube service frontend -n cloudpulse --url"
Write-Host "  minikube service grafana  -n cloudpulse --url"
Write-Host "  minikube service jaeger   -n cloudpulse --url"

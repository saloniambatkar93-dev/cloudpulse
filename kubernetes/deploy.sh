#!/usr/bin/env bash
# Deploys CloudPulse to Minikube. Run from anywhere:  bash kubernetes/deploy.sh
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f .env ] || { echo "Create .env first (copy .env.example and change the secrets)."; exit 1; }
set -a; . ./.env; set +a

echo "==> Building images inside Minikube"
minikube image build -t cloudpulse/backend:latest -f backend/Dockerfile .
for s in user order payment; do
  minikube image build -t cloudpulse/$s-service:latest -f services/$s-service/Dockerfile .
done
minikube image build -t cloudpulse/frontend:latest frontend

echo "==> Namespace, secret, config maps"
kubectl apply -f kubernetes/00-namespace.yaml
kubectl -n cloudpulse create secret generic cloudpulse-secrets \
  --from-literal=API_KEY="$API_KEY" \
  --from-literal=POSTGRES_USER="$POSTGRES_USER" \
  --from-literal=POSTGRES_PASSWORD="$POSTGRES_PASSWORD" \
  --from-literal=POSTGRES_DB="$POSTGRES_DB" \
  --from-literal=GRAFANA_ADMIN_USER="$GRAFANA_ADMIN_USER" \
  --from-literal=GRAFANA_ADMIN_PASSWORD="$GRAFANA_ADMIN_PASSWORD" \
  --dry-run=client -o yaml | kubectl apply -f -
apply_cm() { kubectl -n cloudpulse create configmap "$@" --dry-run=client -o yaml | kubectl apply -f -; }
apply_cm loki-config --from-file=loki-config.yml=loki/loki-config.yml
apply_cm otel-collector-config --from-file=config.yml=otel-collector/otel-collector-config.yml
apply_cm grafana-datasources --from-file=datasources.yml=grafana/provisioning/datasources/datasources.yml
apply_cm grafana-dashboard-provider --from-file=dashboards.yml=grafana/provisioning/dashboards/dashboards.yml
apply_cm grafana-dashboards --from-file=grafana/dashboards/

echo "==> Applying manifests"
for f in 10-postgres 20-observability 30-services 40-platform; do kubectl apply -f kubernetes/$f.yaml; done
for d in postgres prometheus loki jaeger otel-collector grafana user-service payment-service order-service backend frontend; do
  kubectl -n cloudpulse rollout status deployment/$d --timeout=240s
done

echo
echo "Done. Open the UIs with:"
echo "  minikube service frontend -n cloudpulse --url     (CloudPulse dashboard)"
echo "  minikube service grafana  -n cloudpulse --url     (Grafana)"
echo "  minikube service jaeger   -n cloudpulse --url     (Jaeger)"

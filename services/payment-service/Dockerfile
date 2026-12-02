# Build context is the repository root (so the shared telemetry package can be copied in).
FROM python:3.12-slim
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY monitoring /tmp/monitoring
RUN pip install --no-cache-dir /tmp/monitoring
COPY services/payment-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY services/payment-service/app ./app
EXPOSE 8003
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8003"]

import asyncio
import logging
import os
import random
import uuid

from cloudpulse_telemetry import setup_telemetry
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

SERVICE = "payment-service"
ERROR_RATE = float(os.getenv("ERROR_RATE", "0.08"))
SLOW_RATE = float(os.getenv("SLOW_RATE", "0.10"))

app = FastAPI(title="Payment Service")
setup_telemetry(app, SERVICE)
log = logging.getLogger(SERVICE)


class PaymentRequest(BaseModel):
    order_id: str
    user_id: int
    amount: float = Field(gt=0)


@app.post("/payments", status_code=201)
async def create_payment(req: PaymentRequest):
    await asyncio.sleep(random.uniform(0.03, 0.12))
    if random.random() < SLOW_RATE:
        log.warning("payment gateway slow for order %s", req.order_id)
        await asyncio.sleep(random.uniform(1.5, 3.0))
    if req.amount > 10000:
        log.warning("payment declined for order %s: amount %.2f over limit", req.order_id, req.amount)
        raise HTTPException(status_code=402, detail="amount exceeds limit")
    if random.random() < ERROR_RATE:
        log.error("payment gateway timeout for order %s", req.order_id)
        raise HTTPException(status_code=502, detail="payment gateway error")
    payment_id = uuid.uuid4().hex[:12]
    log.info("payment %s accepted for order %s (%.2f)", payment_id, req.order_id, req.amount)
    return {"payment_id": payment_id, "order_id": req.order_id, "status": "paid"}

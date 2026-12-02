import logging
import os
import uuid

import httpx
from cloudpulse_telemetry import setup_telemetry
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

SERVICE = "order-service"
USER_URL = os.getenv("USER_SERVICE_URL", "http://user-service:8001")
PAYMENT_URL = os.getenv("PAYMENT_SERVICE_URL", "http://payment-service:8003")

app = FastAPI(title="Order Service")
setup_telemetry(app, SERVICE)
log = logging.getLogger(SERVICE)

ORDERS: dict[str, dict] = {}


class OrderRequest(BaseModel):
    user_id: int
    item: str = Field(min_length=1)
    amount: float = Field(gt=0)


@app.post("/orders", status_code=201)
async def create_order(req: OrderRequest):
    order_id = uuid.uuid4().hex[:10]
    async with httpx.AsyncClient(timeout=10) as client:
        # Step 1: validate the user (span: order-service -> user-service)
        try:
            user_resp = await client.get(f"{USER_URL}/users/{req.user_id}")
        except httpx.HTTPError as exc:
            log.error("user-service unreachable: %s", exc)
            raise HTTPException(status_code=503, detail="user service unreachable")
        if user_resp.status_code == 404:
            log.warning("order %s rejected: unknown user %s", order_id, req.user_id)
            raise HTTPException(status_code=400, detail="unknown user")
        if user_resp.status_code >= 500:
            log.error("order %s failed: user-service returned %s", order_id, user_resp.status_code)
            raise HTTPException(status_code=502, detail="user service failed")

        # Step 2: charge the payment (span: order-service -> payment-service)
        try:
            pay_resp = await client.post(
                f"{PAYMENT_URL}/payments",
                json={"order_id": order_id, "user_id": req.user_id, "amount": req.amount},
            )
        except httpx.HTTPError as exc:
            log.error("payment-service unreachable: %s", exc)
            raise HTTPException(status_code=503, detail="payment service unreachable")
        if pay_resp.status_code == 402:
            log.warning("order %s declined by payment-service", order_id)
            raise HTTPException(status_code=402, detail="payment declined")
        if pay_resp.status_code >= 500:
            log.error("order %s failed: payment-service returned %s", order_id, pay_resp.status_code)
            raise HTTPException(status_code=502, detail="payment failed")

    order = {"id": order_id, **req.model_dump(), "status": "confirmed",
             "payment_id": pay_resp.json()["payment_id"]}
    ORDERS[order_id] = order
    log.info("order %s confirmed for user %s", order_id, req.user_id)
    return order


@app.get("/orders")
async def list_orders():
    return list(ORDERS.values())[-50:]


@app.get("/orders/{order_id}")
async def get_order(order_id: str):
    order = ORDERS.get(order_id)
    if not order:
        raise HTTPException(status_code=404, detail="order not found")
    return order

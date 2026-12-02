import asyncio
import logging
import os
import random

from cloudpulse_telemetry import setup_telemetry
from fastapi import FastAPI, HTTPException

SERVICE = "user-service"
ERROR_RATE = float(os.getenv("ERROR_RATE", "0.03"))
SLOW_RATE = float(os.getenv("SLOW_RATE", "0.05"))

app = FastAPI(title="User Service")
setup_telemetry(app, SERVICE)
log = logging.getLogger(SERVICE)

USERS = {
    i: {"id": i, "name": f"User {i}", "email": f"user{i}@example.com", "active": i % 10 != 0}
    for i in range(1, 101)
}


@app.get("/users/{user_id}")
async def get_user(user_id: int):
    await asyncio.sleep(random.uniform(0.01, 0.06))
    if random.random() < SLOW_RATE:
        log.warning("slow database lookup for user %s", user_id)
        await asyncio.sleep(random.uniform(0.8, 1.5))
    if random.random() < ERROR_RATE:
        log.error("database connection error while loading user %s", user_id)
        raise HTTPException(status_code=500, detail="user database unavailable")
    user = USERS.get(user_id)
    if user is None:
        log.warning("user %s not found", user_id)
        raise HTTPException(status_code=404, detail="user not found")
    if not user["active"]:
        log.warning("user %s is inactive", user_id)
    log.info("loaded user %s", user_id)
    return user


@app.get("/users")
async def list_users(limit: int = 10):
    return list(USERS.values())[: max(1, min(limit, 100))]

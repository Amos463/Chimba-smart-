"""Isolated scientific engine worker with Redis capability heartbeat."""
import importlib.util
import json
import os
import signal
import subprocess
import sys
import threading
import time
import uuid
import redis
from .engines import ENGINES

QUEUE = "chimbasmart-engines"
KEY = "chimbasmart:engine-worker:" + str(uuid.uuid4())
STOP = threading.Event()
ISOLATED = {"gempy", "loopstructural", "pygimli", "pykrige", "resource_block_model"}

def capabilities():
    libraries, adapters = [], []
    for name in sorted(ISOLATED):
        engine = ENGINES.get(name)
        if engine is None:
            continue
        if engine.adapter_ready:
            adapters.append(name)
        module = engine.requires
        if module:
            try:
                if importlib.util.find_spec(module) is not None:
                    libraries.append(module)
            except (ImportError, ModuleNotFoundError, ValueError):
                pass
    return libraries, adapters

def heartbeat():
    client = redis.Redis.from_url(
        os.environ["REDIS_URL"],
        decode_responses=True,
        socket_connect_timeout=5
    )
    libraries, adapters = capabilities()
    while not STOP.is_set():
        try:
            record = {
                "status": "online",
                "queue": QUEUE,
                "libraries": libraries,
                "adapters": adapters,
                "python": sys.version.split()[0],
                "heartbeat": time.time()
            }
            client.set(KEY, json.dumps(record), ex=75)
        except Exception:
            # Retry on the next heartbeat; never claim availability while disconnected.
            pass
        STOP.wait(20)
    try:
        client.delete(KEY)
    except Exception:
        pass

def main():
    if not os.environ.get("REDIS_URL"):
        raise RuntimeError("REDIS_URL is required by engine-worker")
    thread = threading.Thread(target=heartbeat, daemon=True)
    thread.start()
    process = subprocess.Popen([
        sys.executable, "-m", "rq", "worker", QUEUE,
        "--url", os.environ["REDIS_URL"]
    ])
    def stop(_sig, _frame):
        STOP.set()
        if process.poll() is None:
            process.terminate()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        code = process.wait()
    finally:
        STOP.set()
        thread.join(timeout=5)
        if process.poll() is None:
            process.kill()
    raise SystemExit(code)

if __name__ == "__main__":
    main()

"""Local-only Uvicorn runner with graceful shutdown on the launcher's stop marker."""
import asyncio
import os
from pathlib import Path

import uvicorn


async def main():
    marker = Path(os.environ["CAMPUSCHECK_LOCAL_STOP_FILE"])
    config = uvicorn.Config(
        "backend.app.main:app", host="127.0.0.1",
        port=int(os.environ["CAMPUSCHECK_BACKEND_PORT"]),
        access_log=False, log_level="warning", timeout_graceful_shutdown=60,
        forwarded_allow_ips="127.0.0.1",
    )
    server = uvicorn.Server(config)

    async def watch_stop():
        while not server.should_exit:
            if marker.exists():
                server.should_exit = True
                return
            await asyncio.sleep(0.25)

    watcher = asyncio.create_task(watch_stop())
    try:
        await server.serve()
    finally:
        watcher.cancel()


if __name__ == "__main__":
    asyncio.run(main())

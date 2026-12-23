import uvicorn

from ecom_agent.browser_worker.settings import worker_settings


if __name__ == "__main__":
    uvicorn.run(
        "ecom_agent.browser_worker.app:app",
        host=worker_settings.host,
        port=worker_settings.port,
        reload=False,
    )

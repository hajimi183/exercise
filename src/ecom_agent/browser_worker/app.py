import asyncio
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from playwright.async_api import Error as PlaywrightError
from pydantic import BaseModel, Field

from ecom_agent.browser_worker.actions import ActionError, BrowserActions
from ecom_agent.browser_worker.session import (
    BrowserSession,
    HumanTakeoverRequired,
    LoginRequired,
)
from ecom_agent.browser_worker.settings import worker_settings


class ActionRequest(BaseModel):
    shop_id: str = Field(min_length=1)
    action: str = Field(min_length=1)
    payload: dict[str, Any] = Field(default_factory=dict)


@asynccontextmanager
async def lifespan(app: FastAPI):
    session = BrowserSession(worker_settings)
    app.state.session = session
    app.state.actions = BrowserActions(session, worker_settings)
    app.state.action_lock = asyncio.Lock()
    try:
        yield
    finally:
        await session.close()


app = FastAPI(title="电商浏览器 Worker", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health(request: Request) -> dict[str, Any]:
    return {"ok": True, "browser_started": request.app.state.session.started}


@app.post("/v1/session/open")
async def open_session(request: Request) -> dict[str, Any]:
    async with request.app.state.action_lock:
        page = await request.app.state.session.open()
        snapshot = await request.app.state.session.snapshot()
    return {
        "ok": True,
        "result": {"url": page.url, **snapshot},
    }


@app.get("/v1/session/qr.png")
async def login_qr(request: Request) -> Response:
    async with request.app.state.action_lock:
        image = await request.app.state.session.capture_login_qr()
    return Response(
        content=image,
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/v1/session/login-status")
async def login_status(request: Request) -> dict[str, Any]:
    async with request.app.state.action_lock:
        authenticated = await request.app.state.session.is_authenticated()
    return {"ok": True, "authenticated": authenticated}


@app.post("/v1/actions")
async def run_action(action_request: ActionRequest, request: Request) -> dict[str, Any]:
    async with request.app.state.action_lock:
        try:
            result = await request.app.state.actions.dispatch(
                shop_id=action_request.shop_id,
                action=action_request.action,
                payload=action_request.payload,
            )
        except LoginRequired as exc:
            raise HTTPException(
                status_code=409,
                detail={"message": str(exc), "qr_url": "/v1/session/qr.png"},
            ) from exc
        except HumanTakeoverRequired as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ActionError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except PlaywrightError as exc:
            raise HTTPException(
                status_code=400,
                detail=f"浏览器操作失败，请检查页面状态与选择器：{exc}",
            ) from exc
    return {
        "ok": True,
        "shop_id": action_request.shop_id,
        "action": action_request.action,
        "result": result,
    }

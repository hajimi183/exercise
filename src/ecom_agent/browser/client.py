"""常驻浏览器 Worker 的 HTTP 客户端。

页面操作、登录态、频控与验证码检测都在 Worker 内完成；
Agent 侧只发送语义动作，不直接操作 Playwright 页面。
"""

from typing import Any

import httpx

from ecom_agent.config.browser_settings import browser_settings


class BrowserActionError(RuntimeError):
    """Worker 不可用或动作执行失败。"""


async def run_action(*, shop_id: str, action: str, payload: dict[str, Any]) -> dict[str, Any]:
    async with httpx.AsyncClient(
        base_url=browser_settings.worker_url,
        timeout=browser_settings.request_timeout_seconds,
    ) as client:
        response = await client.post(
            "/v1/actions",
            json={"shop_id": shop_id, "action": action, "payload": payload},
        )

    if response.status_code == 409:
        detail = response.json().get("detail", "浏览器动作未完成，请稍后重试")
        if isinstance(detail, dict) and detail.get("login_required"):
            message = str(detail.get("message", "抖店未登录或登录已过期"))
            return {
                "ok": False,
                "action": action,
                "login_required": True,
                "message": (
                    f"{message}；请调用 shop_login 工具获取登录二维码，"
                    "扫码登录后再重试刚才的动作"
                ),
            }
        raise BrowserActionError(
            f"浏览器动作 {action} 失败：HTTP 409 {response.text}"
        )
    if response.status_code >= 400:
        raise BrowserActionError(
            f"浏览器动作 {action} 失败：HTTP {response.status_code} {response.text}"
        )
    return response.json()

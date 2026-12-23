"""常驻浏览器 Worker 的 HTTP 客户端。

页面操作、登录态、频控与验证码检测都在 Worker 内完成；
Agent 侧只发送语义动作，不直接操作 Playwright 页面。
"""

from typing import Any

import httpx

from ecom_agent.config.browser_settings import browser_settings


class BrowserActionError(RuntimeError):
    """Worker 不可用或动作执行失败。"""


class HumanTakeoverRequired(RuntimeError):
    """登录态失效或触发人工验证，需要人工接管后重试。"""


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
        detail = response.json().get("detail", "需要人工接管浏览器")
        raise HumanTakeoverRequired(detail)
    if response.status_code >= 400:
        raise BrowserActionError(
            f"浏览器动作 {action} 失败：HTTP {response.status_code} {response.text}"
        )
    return response.json()

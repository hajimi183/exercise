import asyncio
import time

import httpx

from ecom_agent.config.nacos_settings import nacos_settings

_access_token: str | None = None
_expires_at = 0.0
_token_lock = asyncio.Lock()


async def get_access_token() -> str:
    """获取 Nacos 登录令牌，进程内复用并在到期前 30 秒刷新。"""
    global _access_token, _expires_at
    if _access_token and time.monotonic() < _expires_at:
        return _access_token

    async with _token_lock:
        if _access_token and time.monotonic() < _expires_at:
            return _access_token

        start_at = time.monotonic()
        async with httpx.AsyncClient(
            base_url=nacos_settings.server_address, timeout=10
        ) as client:
            response = await client.post(
                "/nacos/v3/auth/user/login",
                data={
                    "username": nacos_settings.username,
                    "password": nacos_settings.password,
                },
            )
            response.raise_for_status()
            login_result = response.json()

        _access_token = login_result["accessToken"]
        _expires_at = start_at + float(login_result["tokenTtl"]) - 30
        return _access_token

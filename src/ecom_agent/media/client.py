"""图像、TTS 与视频合成服务的 HTTP 客户端。"""

from typing import Any

import httpx

from ecom_agent.config.media_settings import media_settings


class MediaServiceError(RuntimeError):
    """素材生成或合成失败。"""


async def post(path: str, payload: dict[str, Any]) -> dict[str, Any]:
    if not media_settings.base_url:
        raise MediaServiceError("MEDIA_BASE_URL 未配置，无法调用素材生成服务")

    headers = (
        {"Authorization": f"Bearer {media_settings.api_key}"}
        if media_settings.api_key
        else {}
    )
    async with httpx.AsyncClient(
        base_url=media_settings.base_url,
        headers=headers,
        timeout=media_settings.request_timeout_seconds,
    ) as client:
        response = await client.post(path, json=payload)

    if response.status_code >= 400:
        raise MediaServiceError(
            f"素材服务 {path} 失败：HTTP {response.status_code} {response.text}"
        )
    return response.json()


async def generate_assets(shots: list[dict[str, Any]], voice: str) -> dict[str, str]:
    """按镜头生成图像与配音，返回 {镜头序号: 素材对象键}。"""
    result = await post("/v1/assets", {"shots": shots, "voice": voice})
    return result["assets"]


async def compose_video(
    assets: dict[str, str], *, resolution: str, max_duration_seconds: int
) -> str:
    """合成成片，返回成片对象键。"""
    result = await post(
        "/v1/compose",
        {
            "assets": assets,
            "resolution": resolution,
            "max_duration_seconds": max_duration_seconds,
        },
    )
    return result["final_key"]

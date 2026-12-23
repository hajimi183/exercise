import asyncio

import httpx

from ecom_agent.config.nacos.nacos_access_token import get_access_token
from ecom_agent.config.nacos_settings import nacos_settings
from ecom_agent.utils.func_tools import func_cache


@func_cache(ttl=nacos_settings.ttl, lazy=True)
async def get_prompt(prompt_name: str) -> str:
    access_token = await get_access_token()
    async with httpx.AsyncClient(
        base_url=nacos_settings.server_address, headers={"accessToken": access_token}
    ) as client:
        response = await client.get(
            "/nacos/v3/client/ai/prompt",
            params={
                "namespaceId": nacos_settings.namespace_id,
                "promptKey": prompt_name,
                "label": "production",
            },
        )
        payload = response.json()
        if payload["code"] != 0:
            return ""
    return payload["data"]["template"]


async def get_prompts(prompt_names: list[str]) -> str:
    prompts = await asyncio.gather(*[get_prompt(name) for name in prompt_names])
    return "\n\n".join(prompts)

import asyncio

import httpx

from ecom_agent.config.nacos.nacos_access_token import get_access_token
from ecom_agent.config.nacos.nacos_schemas import MCPServerConfig
from ecom_agent.config.nacos_settings import nacos_settings
from ecom_agent.utils.func_tools import func_cache


@func_cache(ttl=nacos_settings.ttl, lazy=True)
async def get_mcp_config(mcp_name: str) -> MCPServerConfig | None:
    access_token = await get_access_token()
    async with httpx.AsyncClient(
        base_url=nacos_settings.server_address, headers={"accessToken": access_token}
    ) as client:
        response = await client.get(
            "/nacos/v3/admin/ai/mcp",
            params={"namespaceId": nacos_settings.namespace_id, "mcpName": mcp_name},
        )
        payload = response.json()
        if payload["code"] != 0:
            return None

    data = payload["data"]
    endpoints = data.get("backendEndpoints", [])
    if not endpoints:
        return None

    backend = endpoints[0]
    url = f"{backend['protocol']}://{backend['address']}:{backend['port']}{backend['path']}"
    tools_meta = data.get("toolSpec", {}).get("toolsMeta", {})
    disabled_tools = [
        name for name, value in tools_meta.items() if not value.get("enabled", True)
    ]
    return MCPServerConfig(name=mcp_name, url=url, disabled_tools=disabled_tools)


async def get_mcps(mcp_names: list[str]) -> dict[str, MCPServerConfig]:
    configs = await asyncio.gather(*[get_mcp_config(name) for name in mcp_names])
    return {config.name: config for config in configs if config is not None}

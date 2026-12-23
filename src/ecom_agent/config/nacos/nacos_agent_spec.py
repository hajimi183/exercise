import json

import httpx

from ecom_agent.config.nacos.nacos_access_token import get_access_token
from ecom_agent.config.nacos.nacos_mcp import get_mcps
from ecom_agent.config.nacos.nacos_prompt import get_prompts
from ecom_agent.config.nacos.nacos_schemas import AgentSpec
from ecom_agent.config.nacos_settings import nacos_settings
from ecom_agent.utils.func_tools import func_cache


@func_cache(ttl=nacos_settings.ttl, lazy=True)
async def get_agent_spec(agent_name: str) -> AgentSpec:
    """读取 AgentSpec，并拼接系统指令、关联 Prompt 与 MCP 端点。"""
    access_token = await get_access_token()
    async with httpx.AsyncClient(
        base_url=nacos_settings.server_address, headers={"accessToken": access_token}
    ) as client:
        response = await client.get(
            "/nacos/v3/client/ai/agentspecs",
            params={
                "namespaceId": nacos_settings.namespace_id,
                "name": agent_name,
                "label": "production",
            },
        )
        payload = response.json()
    if payload["code"] != 0:
        return AgentSpec(name=agent_name)

    data = payload["data"]
    config = json.loads(data.get("content", {}) or "{}")
    if "mcps" in config:
        config["mcps"] = await get_mcps(config["mcps"])

    system_prompt = (
        data.get("resource", {})
        .get(f"instruction_{agent_name}/AGENTS__MD", {})
        .get("content", "")
    )
    prompt = await get_prompts(config.get("link_prompts", []))

    config["name"] = agent_name
    config["system_prompt"] = system_prompt + "\n\n" + prompt
    return AgentSpec.model_validate(config)

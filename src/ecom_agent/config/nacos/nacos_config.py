from typing import Literal

import httpx
import yaml
from pydantic import BaseModel

from ecom_agent.config.nacos.nacos_access_token import get_access_token
from ecom_agent.config.nacos_settings import nacos_settings
from ecom_agent.utils.func_tools import func_cache

type ConfigName = Literal["ecom_config"]
_GROUP_NAME = "ecom_agent"


@func_cache(ttl=nacos_settings.ttl, lazy=True)
async def _get_config_content(config_name: ConfigName) -> str | None:
    access_token = await get_access_token()
    async with httpx.AsyncClient(
        base_url=nacos_settings.server_address, headers={"accessToken": access_token}
    ) as client:
        response = await client.get(
            "/nacos/v3/client/cs/config",
            params={
                "namespaceId": nacos_settings.namespace_id,
                "groupName": _GROUP_NAME,
                "dataId": config_name,
            },
        )
        response.raise_for_status()
        payload = response.json()
    if payload["code"] != 0:
        return None
    return payload["data"]["content"]


async def get_config[T: BaseModel](config_name: ConfigName, schema: type[T]) -> T:
    """读取通用 YAML 配置；远程缺失时返回 schema 默认值。"""
    content = await _get_config_content(config_name)
    if content is None:
        return schema()
    return schema.model_validate(yaml.safe_load(content))

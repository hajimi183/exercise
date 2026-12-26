from langchain_core.tools import BaseTool

from ecom_agent.tools.media import video_pipeline_run
from ecom_agent.tools.shop import (
    listing_create,
    listing_off_shelf,
    listing_on_shelf,
    listing_publish,
    listing_status,
    listing_update,
    shop_login,
    shop_snapshot,
)

_AVAILABLE_TOOLS: dict[str, BaseTool] = {
    "shop_snapshot": shop_snapshot,
    "shop_login": shop_login,
    "listing_status": listing_status,
    "listing_create": listing_create,
    "listing_update": listing_update,
    "listing_publish": listing_publish,
    "listing_off_shelf": listing_off_shelf,
    "listing_on_shelf": listing_on_shelf,
    "video_pipeline_run": video_pipeline_run,
}


def get_tools(names: list[str]) -> list[BaseTool]:
    """根据工具名称列表返回对应工具，未知名称会被忽略。"""
    return [_AVAILABLE_TOOLS[name] for name in names if name in _AVAILABLE_TOOLS]

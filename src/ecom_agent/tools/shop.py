from typing import Any

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from ecom_agent.browser.client import run_action


class ListingDraft(BaseModel):
    """提交给抖音商城的商品草稿。"""

    external_sku: str = Field(description="本地商品编号，用于幂等判断与状态查询")
    title: str = Field(description="商品标题")
    price: float = Field(description="售价，单位元")
    stock: int = Field(description="库存数量")
    category_id: str = Field(description="平台类目 ID")
    images: list[str] = Field(
        default_factory=list, description="主图对象键或 URL，按展示顺序"
    )
    attributes: dict[str, str] = Field(
        default_factory=dict, description="类目属性键值，缺省时不填写"
    )


class ShopSnapshotInput(BaseModel):
    shop_id: str = Field(description="店铺 ID")


class ShopLoginInput(BaseModel):
    shop_id: str = Field(description="店铺 ID")


class ListingStatusInput(BaseModel):
    shop_id: str = Field(description="店铺 ID")
    external_sku: str = Field(description="本地商品编号")


class ListingCreateInput(BaseModel):
    shop_id: str = Field(description="店铺 ID")
    draft: ListingDraft = Field(description="待创建的商品草稿")


class ListingUpdateInput(BaseModel):
    shop_id: str = Field(description="店铺 ID")
    platform_item_id: str = Field(description="平台商品 ID")
    draft: ListingDraft = Field(description="更新后的商品字段")


class ListingPublishInput(BaseModel):
    shop_id: str = Field(description="店铺 ID")
    platform_item_id: str = Field(description="平台商品 ID")
    confirm: bool = Field(default=False, description="明确确认提交审核时必须为 true")


class ListingBatchInput(BaseModel):
    shop_id: str = Field(description="店铺 ID")
    platform_item_ids: list[str] = Field(description="平台商品 ID 列表")
    confirm: bool = Field(default=False, description="明确确认批量上下架时必须为 true")


@tool("shop_snapshot", args_schema=ShopSnapshotInput)
async def shop_snapshot(shop_id: str) -> dict[str, Any]:
    """读取店铺在售、待审、驳回数量，以及登录态是否有效。"""
    return await run_action(shop_id=shop_id, action="shop.snapshot", payload={})


@tool("shop_login", args_schema=ShopLoginInput)
async def shop_login(shop_id: str) -> dict[str, Any]:
    """获取抖店登录二维码地址；未登录或登录过期时用它扫码登录。"""
    return await run_action(shop_id=shop_id, action="shop.login", payload={})


@tool("listing_status", args_schema=ListingStatusInput)
async def listing_status(shop_id: str, external_sku: str) -> dict[str, Any]:
    """按本地商品编号查询平台商品状态与驳回原因。"""
    return await run_action(
        shop_id=shop_id,
        action="listing.status",
        payload={"external_sku": external_sku},
    )


@tool("listing_create", args_schema=ListingCreateInput)
async def listing_create(shop_id: str, draft: ListingDraft) -> dict[str, Any]:
    """在抖音商城创建商品草稿，只保存不提交审核。"""
    return await run_action(
        shop_id=shop_id,
        action="listing.create",
        payload={"draft": draft.model_dump()},
    )


@tool("listing_update", args_schema=ListingUpdateInput)
async def listing_update(
    shop_id: str, platform_item_id: str, draft: ListingDraft
) -> dict[str, Any]:
    """更新已存在商品的标题、价格、库存与图片等字段。"""
    return await run_action(
        shop_id=shop_id,
        action="listing.update",
        payload={"platform_item_id": platform_item_id, "draft": draft.model_dump()},
    )


@tool("listing_publish", args_schema=ListingPublishInput)
async def listing_publish(
    shop_id: str, platform_item_id: str, confirm: bool = False
) -> dict[str, Any]:
    """把商品草稿提交平台审核；仅在 confirm=true 时执行。"""
    return await run_action(
        shop_id=shop_id,
        action="listing.publish",
        payload={"platform_item_id": platform_item_id, "confirm": confirm},
    )


@tool("listing_off_shelf", args_schema=ListingBatchInput)
async def listing_off_shelf(
    shop_id: str, platform_item_ids: list[str], confirm: bool = False
) -> dict[str, Any]:
    """批量下架商品，仅在 confirm=true 时执行，返回逐条结果与失败原因。"""
    return await run_action(
        shop_id=shop_id,
        action="listing.off_shelf",
        payload={"platform_item_ids": platform_item_ids, "confirm": confirm},
    )


@tool("listing_on_shelf", args_schema=ListingBatchInput)
async def listing_on_shelf(
    shop_id: str, platform_item_ids: list[str], confirm: bool = False
) -> dict[str, Any]:
    """批量重新上架商品，仅在 confirm=true 时执行，返回逐条结果与失败原因。"""
    return await run_action(
        shop_id=shop_id,
        action="listing.on_shelf",
        payload={"platform_item_ids": platform_item_ids, "confirm": confirm},
    )

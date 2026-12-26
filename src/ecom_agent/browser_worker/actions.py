import re
from typing import Any
from urllib.parse import urlparse

from playwright.async_api import Locator, Page, TimeoutError as PlaywrightTimeoutError
from pydantic import BaseModel, Field, ValidationError

from ecom_agent.browser_worker.session import BrowserSession, HumanTakeoverRequired
from ecom_agent.browser_worker.settings import WorkerSettings


class ActionError(RuntimeError):
    """可返回给调用方的浏览器动作错误。"""


class ListingDraftData(BaseModel):
    external_sku: str = Field(min_length=1)
    title: str = Field(min_length=1)
    price: float = Field(gt=0)
    stock: int = Field(ge=0)
    category_id: str = Field(min_length=1)
    images: list[str] = Field(default_factory=list)
    attributes: dict[str, str] = Field(default_factory=dict)


class BrowserActions:
    def __init__(self, session: BrowserSession, settings: WorkerSettings) -> None:
        self.session = session
        self.settings = settings

    async def dispatch(
        self, shop_id: str, action: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        handlers = {
            "browser.open": self.browser_open,
            "browser.snapshot": self.browser_snapshot,
            "browser.click": self.browser_click,
            "browser.fill": self.browser_fill,
            "shop.snapshot": self.shop_snapshot,
            "listing.status": self.listing_status,
            "listing.create": self.listing_create,
            "listing.update": self.listing_update,
            "listing.publish": self.listing_publish,
            "listing.off_shelf": self.listing_off_shelf,
            "listing.on_shelf": self.listing_on_shelf,
        }
        handler = handlers.get(action)
        if handler is None:
            raise ActionError(f"不支持的浏览器动作：{action}")
        if action == "shop.snapshot":
            return await handler(shop_id, payload)
        return await handler(payload)

    async def browser_open(self, payload: dict[str, Any]) -> dict[str, Any]:
        url = payload.get("url")
        if url is not None:
            if not isinstance(url, str) or urlparse(url).scheme not in {"http", "https"}:
                raise ActionError("browser.open 的 url 必须是 http 或 https 地址")
            await self.session.open(url)
        else:
            await self.session.open()
        return await self.session.snapshot()

    async def browser_snapshot(self, payload: dict[str, Any]) -> dict[str, Any]:
        return await self.session.snapshot()

    async def browser_click(self, payload: dict[str, Any]) -> dict[str, Any]:
        selector = self._required_string(payload, "selector")
        self._require_confirm(payload)
        page = await self.session.get_page()
        locator = await self._visible_single(page.locator(selector), "点击元素")
        await locator.click()
        return await self.session.snapshot()

    async def browser_fill(self, payload: dict[str, Any]) -> dict[str, Any]:
        selector = self._required_string(payload, "selector")
        value = payload.get("value")
        if not isinstance(value, str):
            raise ActionError("browser.fill 的 value 必须是字符串")
        page = await self.session.get_page()
        locator = await self._visible_single(page.locator(selector), "输入元素")
        await locator.fill(value)
        if await locator.input_value() != value:
            raise ActionError("输入后回读值不一致，请检查页面控件")
        return {"url": page.url, "selector": selector, "filled": True}

    async def shop_snapshot(
        self, shop_id: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        await self.session.open(self.settings.product_list_url)
        await self.session.ensure_authenticated()
        snapshot = await self.session.snapshot()
        labels = {"on_shelf": "在售", "pending_review": "待审核", "rejected": "驳回"}
        counts = {key: self._extract_count(snapshot["text"], label) for key, label in labels.items()}
        return {
            "shop_id": shop_id,
            "authenticated": True,
            "url": snapshot["url"],
            "title": snapshot["title"],
            "counts": counts,
            "counts_complete": all(value is not None for value in counts.values()),
            "text": snapshot["text"],
        }

    async def listing_status(self, payload: dict[str, Any]) -> dict[str, Any]:
        external_sku = self._required_string(payload, "external_sku")
        rows = await self._open_and_search(external_sku)
        matches = [await self._read_listing_row(row) for row in rows]
        return {
            "external_sku": external_sku,
            "found": bool(matches),
            "match_count": len(matches),
            "matches": matches,
        }

    async def listing_create(self, payload: dict[str, Any]) -> dict[str, Any]:
        self._validate_draft(payload)
        await self.session.open(self.settings.create_url)
        await self.session.ensure_authenticated()
        raise HumanTakeoverRequired(
            "已打开抖店商品创建页。当前店铺的动态类目、图片和 SKU 表单尚未完成页面校准，"
            "请在此窗口人工创建草稿；Worker 未点击保存，也不会伪造创建结果"
        )

    async def listing_update(self, payload: dict[str, Any]) -> dict[str, Any]:
        platform_item_id = self._required_string(payload, "platform_item_id")
        self._validate_draft(payload)
        rows = await self._open_and_search(platform_item_id)
        if len(rows) != 1:
            raise ActionError(
                f"商品 {platform_item_id} 的搜索结果为 {len(rows)} 条，未进入编辑页"
            )
        edit = await self._row_action(rows[0], ("编辑",))
        await edit.click()
        raise HumanTakeoverRequired(
            "已打开商品编辑页。动态表单尚未完成页面校准，请在窗口中核对并人工保存；"
            "Worker 未提交任何字段修改"
        )

    async def listing_publish(self, payload: dict[str, Any]) -> dict[str, Any]:
        self._require_confirm(payload)
        platform_item_id = self._required_string(payload, "platform_item_id")
        return await self._change_listing_state(
            platform_item_id,
            action_names=("提交审核", "发布"),
            success_markers=("审核中", "待审核"),
        )

    async def listing_off_shelf(self, payload: dict[str, Any]) -> dict[str, Any]:
        self._require_confirm(payload)
        return await self._change_batch(
            payload, action_names=("下架",), success_markers=("已下架",)
        )

    async def listing_on_shelf(self, payload: dict[str, Any]) -> dict[str, Any]:
        self._require_confirm(payload)
        return await self._change_batch(
            payload,
            action_names=("上架",),
            success_markers=("出售中", "在售"),
        )

    async def _change_batch(
        self,
        payload: dict[str, Any],
        *,
        action_names: tuple[str, ...],
        success_markers: tuple[str, ...],
    ) -> dict[str, Any]:
        raw_ids = payload.get("platform_item_ids")
        if not isinstance(raw_ids, list) or not raw_ids or not all(
            isinstance(item_id, str) and item_id.strip() for item_id in raw_ids
        ):
            raise ActionError("platform_item_ids 必须是非空字符串数组")
        item_ids = [item_id.strip() for item_id in raw_ids]
        if len(item_ids) != len(set(item_ids)):
            raise ActionError("platform_item_ids 不能包含重复商品，已停止批量操作")
        action_label = "/".join(action_names)

        # 阶段 1：全量只读预检，任一商品不通过则整批不执行
        precheck_failures = []
        for item_id in item_ids:
            reason = await self._precheck_listing_action(item_id, action_names)
            if reason is not None:
                precheck_failures.append(
                    {"platform_item_id": item_id, "status": "failed", "error": reason}
                )
        if precheck_failures:
            failed_ids = "、".join(item["platform_item_id"] for item in precheck_failures)
            return {
                "status": "precheck_failed",
                "executed": False,
                "retry_safe": True,
                "results": precheck_failures,
                "message": f"预检未通过，整批未执行：{failed_ids} 存在问题",
            }

        # 阶段 2：逐个执行，单条失败不中断，全部跑完再汇总
        results = []
        for item_id in item_ids:
            try:
                result = await self._change_listing_state(
                    item_id,
                    action_names=action_names,
                    success_markers=success_markers,
                )
            except ActionError as exc:
                results.append(
                    {"platform_item_id": item_id, "status": "failed", "error": str(exc)}
                )
                continue
            results.append(result)

        success_ids = [
            item["platform_item_id"] for item in results if item["status"] == "completed"
        ]
        failed_items = [item for item in results if item["status"] != "completed"]
        if not failed_items:
            return {
                "status": "completed",
                "results": results,
                "message": f"{'、'.join(success_ids)} {action_label}成功",
            }

        failed_ids = "、".join(item["platform_item_id"] for item in failed_items)
        parts = []
        if success_ids:
            parts.append(f"{'、'.join(success_ids)} {action_label}成功")
        parts.append(f"{failed_ids} {action_label}失败")
        return {
            "status": "partial_failed",
            "retry_safe": False,
            "results": results,
            "message": "；".join(parts),
        }

    async def _precheck_listing_action(
        self, item_id: str, action_names: tuple[str, ...]
    ) -> str | None:
        """只读预检：能唯一定位商品且操作按钮唯一可见时返回 None，否则返回原因。"""
        try:
            rows = await self._open_and_search(item_id)
            if len(rows) != 1:
                return f"搜索结果为 {len(rows)} 条"
            await self._row_action(rows[0], action_names)
        except ActionError as exc:
            return str(exc)
        return None

    async def _change_listing_state(
        self,
        platform_item_id: str,
        *,
        action_names: tuple[str, ...],
        success_markers: tuple[str, ...],
    ) -> dict[str, Any]:
        rows = await self._open_and_search(platform_item_id)
        if len(rows) != 1:
            raise ActionError(
                f"商品 {platform_item_id} 的搜索结果为 {len(rows)} 条，未执行页面操作"
            )
        row = rows[0]
        action = await self._row_action(row, action_names)
        await action.click()
        await self._confirm_dialog(page=row.page)
        verified = await self._wait_for_row_markers(
            row.page, platform_item_id, success_markers
        )
        return {
            "platform_item_id": platform_item_id,
            "status": "completed" if verified else "unverified",
            "verified": verified,
            "retry_safe": False,
            "message": (
                "页面状态已确认"
                if verified
                else "已执行点击，但未观察到目标状态；请先人工核对，勿直接重试"
            ),
        }

    async def _open_and_search(self, query: str) -> list[Locator]:
        page = await self.session.open(self.settings.product_list_url)
        await self.session.ensure_authenticated()
        search = await self._visible_single(
            page.locator(
                'input[placeholder*="商品名称"]:visible, '
                'input[placeholder*="商品ID"]:visible, '
                'input[placeholder*="商家编码"]:visible'
            ),
            "商品搜索框",
        )
        await search.fill(query)
        await search.press("Enter")
        rows = page.locator(".ecom-g-table-row, tbody tr").filter(has_text=query)
        try:
            await rows.first.wait_for(state="visible", timeout=self.settings.timeout_ms)
        except PlaywrightTimeoutError:
            empty = page.get_by_text(re.compile("暂无数据|没有找到|无相关商品|共\\s*0\\s*条"))
            if await empty.count() and await empty.first.is_visible():
                return []
            raise ActionError(
                "搜索后未观察到商品行或空结果提示，无法判断查询是否完成；未执行后续操作"
            ) from None
        return [rows.nth(index) for index in range(await rows.count())]

    async def _read_listing_row(self, row: Locator) -> dict[str, Any]:
        text = (await row.inner_text()).strip()
        item_match = re.search(r"(?:商品\s*ID|商品ID)\s*[:：]?\s*(\d{5,})", text)
        statuses = (
            "出售中",
            "在售",
            "已下架",
            "审核中",
            "待审核",
            "审核驳回",
            "已驳回",
            "草稿",
        )
        status = next((value for value in statuses if value in text), None)
        rejection = None
        rejection_match = re.search(r"(?:驳回原因|失败原因)\s*[:：]\s*([^\n]+)", text)
        if rejection_match:
            rejection = rejection_match.group(1).strip()
        return {
            "platform_item_id": item_match.group(1) if item_match else None,
            "status": status,
            "rejection_reason": rejection,
            "text": text[:2000],
        }

    async def _confirm_dialog(self, page: Page) -> None:
        dialogs = page.get_by_role("dialog")
        visible = [
            dialogs.nth(index)
            for index in range(await dialogs.count())
            if await dialogs.nth(index).is_visible()
        ]
        if not visible:
            return
        if len(visible) != 1:
            raise ActionError("操作后出现多个确认弹窗，未继续点击")
        confirm = await self._visible_single(
            visible[0]
            .locator("button, a, [role=button]")
            .filter(has_text=re.compile(r"^\s*(确定|确认|确认提交|提交审核)\s*$")),
            "弹窗确认按钮",
        )
        await confirm.click()

    async def _wait_for_row_markers(
        self, page: Page, platform_item_id: str, markers: tuple[str, ...]
    ) -> bool:
        try:
            await page.wait_for_function(
                """
                ({ itemId, markers }) => Array.from(
                    document.querySelectorAll('.ecom-g-table-row, tbody tr')
                ).some(row => (row.textContent || '').includes(itemId)
                    && markers.some(marker => (row.textContent || '').includes(marker)))
                """,
                arg={"itemId": platform_item_id, "markers": list(markers)},
                timeout=self.settings.timeout_ms,
            )
        except PlaywrightTimeoutError:
            return False
        return True

    async def _row_action(
        self, row: Locator, action_names: tuple[str, ...]
    ) -> Locator:
        names = "|".join(re.escape(name) for name in action_names)
        return await self._visible_single(
            row.locator("button, a, [role=button]").filter(
                has_text=re.compile(rf"^\s*(?:{names})\s*$")
            ),
            f"商品行操作（{'/'.join(action_names)}）",
        )

    async def _visible_single(self, locator: Locator, description: str) -> Locator:
        visible = [
            locator.nth(index)
            for index in range(await locator.count())
            if await locator.nth(index).is_visible()
        ]
        if len(visible) != 1:
            raise ActionError(
                f"{description}需要恰好一个可见元素，实际找到 {len(visible)} 个；未执行操作"
            )
        return visible[0]

    def _validate_draft(self, payload: dict[str, Any]) -> None:
        try:
            ListingDraftData.model_validate(payload.get("draft"))
        except ValidationError as exc:
            raise ActionError(f"商品草稿参数无效：{exc}") from exc

    def _require_confirm(self, payload: dict[str, Any]) -> None:
        if payload.get("confirm") is not True:
            raise ActionError(
                "该动作可能修改页面或商品状态，必须在 payload 中显式设置 confirm=true"
            )

    def _required_string(self, payload: dict[str, Any], key: str) -> str:
        value = payload.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ActionError(f"{key} 必须是非空字符串")
        return value.strip()

    def _extract_count(self, text: str, label: str) -> int | None:
        match = re.search(rf"{re.escape(label)}\s*[（(]?\s*(\d+)", text)
        return int(match.group(1)) if match else None

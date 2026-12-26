import time
from urllib.parse import urlencode, urlparse

from playwright.async_api import (
    BrowserContext,
    Page,
    Playwright,
    TimeoutError as PlaywrightTimeoutError,
    async_playwright,
)

from ecom_agent.browser_worker.settings import WorkerSettings


class HumanTakeoverRequired(RuntimeError):
    """需要用户在 Worker 打开的浏览器中完成登录或页面处理。"""


class LoginRequired(HumanTakeoverRequired):
    """登录态缺失或失效，需要用户完成扫码登录。"""


class BrowserSession:
    def __init__(self, settings: WorkerSettings) -> None:
        self.settings = settings
        self._playwright: Playwright | None = None
        self._context: BrowserContext | None = None

    @property
    def started(self) -> bool:
        return self._context is not None

    async def start(self) -> None:
        if self._context is not None:
            return
        self.settings.profile_dir.mkdir(parents=True, exist_ok=True)
        self._playwright = await async_playwright().start()
        try:
            self._context = await self._playwright.chromium.launch_persistent_context(
                user_data_dir=str(self.settings.profile_dir),
                channel=self.settings.channel,
                headless=self.settings.headless,
                slow_mo=self.settings.slow_mo_ms,
                viewport={"width": 1440, "height": 960},
                accept_downloads=True,
            )
        except Exception:
            await self._playwright.stop()
            self._playwright = None
            raise
        self._context.set_default_timeout(self.settings.timeout_ms)
        self._context.set_default_navigation_timeout(self.settings.timeout_ms)

    async def get_page(self) -> Page:
        await self.start()
        if self._context is None:
            raise RuntimeError("浏览器上下文未初始化")
        pages = [page for page in self._context.pages if not page.is_closed()]
        if pages:
            return pages[-1]
        try:
            return await self._context.new_page()
        except Exception:
            # 浏览器窗口被关闭后旧上下文失效：清理并重新启动一次
            await self._reset()
            await self.start()
            if self._context is None:
                raise RuntimeError("浏览器上下文未初始化")
            pages = [page for page in self._context.pages if not page.is_closed()]
            if pages:
                return pages[-1]
            return await self._context.new_page()

    async def _reset(self) -> None:
        """丢弃已失效的上下文和 Playwright 实例。"""
        context, self._context = self._context, None
        playwright, self._playwright = self._playwright, None
        if context is not None:
            try:
                await context.close()
            except Exception:
                pass
        if playwright is not None:
            try:
                await playwright.stop()
            except Exception:
                pass

    async def open(self, url: str | None = None) -> Page:
        page = await self.get_page()
        await page.goto(url or self.settings.home_url, wait_until="domcontentloaded")
        return page

    async def snapshot(self) -> dict:
        page = await self.get_page()
        body = page.locator("body")
        text = await body.inner_text() if await body.count() else ""
        return {
            "url": page.url,
            "title": await page.title(),
            "text": text[:5000],
        }

    async def ensure_authenticated(self) -> None:
        page = await self.get_page()
        parsed = urlparse(page.url)
        hostname = parsed.hostname or ""
        if "passport" in hostname or "login" in parsed.path.lower():
            raise LoginRequired("请在 Worker 浏览器中完成抖店登录，然后重试")
        password = page.locator('input[type="password"]:visible')
        if await password.count():
            raise LoginRequired("请在 Worker 浏览器中完成抖店登录，然后重试")
        body = page.locator("body")
        text = await body.inner_text() if await body.count() else ""
        if any(marker in text for marker in ("扫码登录", "验证码登录", "账号密码登录")):
            raise LoginRequired("请在 Worker 浏览器中完成登录或验证码，然后重试")

    async def capture_login_qr(self) -> bytes:
        """打开抖音扫码授权页，返回当前视图 PNG。"""
        redirect_uri = (
            "https://fxg.jinritemai.com/login/common"
            f"?channel=zhaoshang&fxg_login_time_start={int(time.time() * 1000)}"
        )
        query = urlencode(
            {
                "client_key": "aw7tduvjdk1a0x3r",
                "state": "douyin",
                "response_type": "code",
                "scope": "mobile,user_info",
                "redirect_uri": redirect_uri,
            }
        )
        page = await self.open(f"https://open.douyin.com/platform/oauth/pc/auth?{query}")
        try:
            await page.wait_for_load_state("networkidle", timeout=5_000)
        except PlaywrightTimeoutError:
            pass
        return await page.screenshot(type="png")

    async def is_authenticated(self) -> bool:
        """不抛异常地判断当前页是否已登录；未启动或空白页返回 False。"""
        if self._context is None:
            return False
        page = await self.get_page()
        if not page.url or page.url == "about:blank":
            return False
        try:
            await self.ensure_authenticated()
        except HumanTakeoverRequired:
            return False
        return True

    async def close(self) -> None:
        if self._context is not None:
            await self._context.close()
            self._context = None
        if self._playwright is not None:
            await self._playwright.stop()
            self._playwright = None

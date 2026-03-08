"""通过 Playwright 获取 reCAPTCHA Enterprise token"""

import asyncio
import logging
import time
from typing import Optional

from playwright.async_api import async_playwright, Browser, Page

logger = logging.getLogger(__name__)

RECAPTCHA_SITE_KEY = "6LfR4RwqAAAAAEvptRw9zohw7HeDU6NCqtAnJk1i"
# token 有效期约 2 分钟，提前 30 秒刷新
TOKEN_TTL = 90.0


class ReCaptchaProvider:
    """使用无头浏览器加载 reCAPTCHA Enterprise 并获取 token"""

    def __init__(self) -> None:
        self._playwright = None
        self._browser: Optional[Browser] = None
        self._page: Optional[Page] = None
        self._cached_token: Optional[str] = None
        self._token_time: float = 0
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        """启动无头浏览器并加载 reCAPTCHA 脚本"""
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(headless=True)
        self._page = await self._browser.new_page()

        # 加载一个极简页面，注入 reCAPTCHA Enterprise 脚本
        html = f"""
        <html><head>
        <script src="https://www.google.com/recaptcha/enterprise.js?render={RECAPTCHA_SITE_KEY}"></script>
        </head><body></body></html>
        """
        await self._page.set_content(html)
        # 等待 grecaptcha 就绪
        await self._page.wait_for_function(
            "() => window.grecaptcha && window.grecaptcha.enterprise && window.grecaptcha.enterprise.execute",
            timeout=15000,
        )
        logger.info("reCAPTCHA Enterprise 脚本已加载")

    async def stop(self) -> None:
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()

    async def get_token(self, action: str = "playground") -> str:
        """获取 reCAPTCHA token，带缓存"""
        async with self._lock:
            now = time.monotonic()
            if self._cached_token and (now - self._token_time) < TOKEN_TTL:
                return self._cached_token

            if not self._page:
                raise RuntimeError("ReCaptchaProvider 未启动")

            token = await self._page.evaluate(
                f'() => grecaptcha.enterprise.execute("{RECAPTCHA_SITE_KEY}", {{action: "{action}"}})'
            )
            self._cached_token = token
            self._token_time = now
            logger.info("已获取新 reCAPTCHA token (action=%s)", action)
            return token

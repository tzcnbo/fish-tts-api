"""多账号管理：加载配置、轮询选择、余额刷新"""

import asyncio
import logging
from pathlib import Path
from typing import Any, Optional

import yaml

from client import FishAudioClient
from models import AccountStatus

logger = logging.getLogger(__name__)

# 余额低于此值视为不可用
MIN_BALANCE = 10
# 自动刷新余额间隔（秒）
REFRESH_INTERVAL = 300.0


class _Account:
    """内部账号实例"""

    def __init__(self, name: str, token: str, user_id: str) -> None:
        self.name = name
        self.token = token
        self.user_id = user_id
        self.balance: Optional[int] = None
        self.available = True
        self.error: Optional[str] = None

    def to_status(self) -> AccountStatus:
        return AccountStatus(
            name=self.name,
            user_id=self.user_id,
            balance=self.balance,
            available=self.available,
            error=self.error,
        )


class AccountManager:
    """管理多个 Fish Audio 账号，按余额优先选择可用账号"""

    def __init__(self, client: FishAudioClient) -> None:
        self._client = client
        self._accounts: list[_Account] = []
        self._refresh_task: Optional[asyncio.Task[None]] = None
        self.defaults: dict[str, Any] = {}

    # ── 初始化 ────────────────────────────────────────────────
    def load_config(self, config_path: str = "config.yaml") -> None:
        path = Path(config_path)
        if not path.exists():
            raise FileNotFoundError(f"配置文件不存在: {config_path}")

        with open(path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f)

        for item in cfg.get("accounts", []):
            self._accounts.append(
                _Account(
                    name=item["name"],
                    token=item["token"],
                    user_id=item["user_id"],
                )
            )
        self.defaults = cfg.get("defaults", {})
        self.server_config = cfg.get("server", {"host": "0.0.0.0", "port": 8000})
        logger.info("已加载 %d 个账号", len(self._accounts))

    # ── 余额刷新 ──────────────────────────────────────────────
    async def refresh_all_balances(self) -> None:
        """并发刷新所有账号余额"""
        tasks = [self._refresh_one(acc) for acc in self._accounts]
        await asyncio.gather(*tasks)

    async def _refresh_one(self, acc: _Account) -> None:
        balance = await self._client.get_balance(acc.token, acc.user_id)
        if balance is not None:
            acc.balance = balance
            acc.available = balance >= MIN_BALANCE
            acc.error = None
            if not acc.available:
                logger.warning("账号 [%s] 余额不足: %d", acc.name, balance)
        else:
            acc.error = "余额查询失败"
            # 查询失败时不改变 available 状态，允许继续尝试使用

    async def start_auto_refresh(self) -> None:
        """启动后台定时刷新"""
        self._refresh_task = asyncio.create_task(self._auto_refresh_loop())

    async def _auto_refresh_loop(self) -> None:
        while True:
            try:
                await self.refresh_all_balances()
            except Exception:
                logger.error("自动刷新余额异常", exc_info=True)
            await asyncio.sleep(REFRESH_INTERVAL)

    async def stop_auto_refresh(self) -> None:
        if self._refresh_task:
            self._refresh_task.cancel()
            try:
                await self._refresh_task
            except asyncio.CancelledError:
                pass

    # ── 账号选择 ──────────────────────────────────────────────
    def pick_account(self) -> _Account:
        """选择余额最高的可用账号，无可用账号时抛出异常"""
        candidates = [a for a in self._accounts if a.available]
        if not candidates:
            raise RuntimeError("无可用账号（所有账号余额不足或不可用）")
        # 余额未知时排最后，余额高的优先
        candidates.sort(key=lambda a: a.balance if a.balance is not None else -1, reverse=True)
        return candidates[0]

    # ── 状态查询 ──────────────────────────────────────────────
    def list_accounts(self) -> list[AccountStatus]:
        return [a.to_status() for a in self._accounts]

    @property
    def account_count(self) -> int:
        return len(self._accounts)

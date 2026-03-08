"""Fish Audio HTTP 客户端，封装 TTS 合成和余额查询"""

import logging
from typing import Any, Optional

import httpx

from recaptcha import ReCaptchaProvider

logger = logging.getLogger(__name__)

API_BASE = "https://api.fish.audio"


class FishAudioClient:
    """异步 HTTP 客户端，负责与 Fish Audio 内部接口交互"""

    def __init__(self, recaptcha_provider: ReCaptchaProvider) -> None:
        # TTS 流式响应可能较大，超时适当放宽
        self._http = httpx.AsyncClient(timeout=60.0)
        self._recaptcha = recaptcha_provider

    async def close(self) -> None:
        await self._http.aclose()

    def _auth_headers(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    # ── TTS 合成（流式，直接返回音频） ────────────────────────
    async def synthesize(
        self,
        token: str,
        model_id: str,
        text: str,
        *,
        speed: float = 1.0,
        volume: int = 0,
        temperature: float = 0.9,
        top_p: float = 0.9,
        fmt: str = "mp3",
        backend: str = "s1",
    ) -> bytes:
        """提交 TTS 任务并直接返回音频二进制数据（stream=true 模式）"""
        recaptcha_token = await self._recaptcha.get_token(action="playground")

        payload: dict[str, Any] = {
            "type": "tts",
            "stream": True,
            "model": model_id,
            "latency": "normal",
            "parameters": {
                "text": text,
                "temperature": temperature,
                "top_p": top_p,
                "prosody": {"speed": speed, "volume": volume},
            },
            "recaptcha": recaptcha_token,
            "format": fmt,
            "backend": backend,
        }

        resp = await self._http.post(
            f"{API_BASE}/task",
            json=payload,
            headers=self._auth_headers(token),
        )
        if resp.status_code != 200:
            logger.error(
                "TTS 合成失败: status=%d body=%s",
                resp.status_code,
                resp.text,
            )
            resp.raise_for_status()

        logger.info("TTS 合成完成，音频大小: %d bytes", len(resp.content))
        return resp.content

    # ── 查询余额 ──────────────────────────────────────────────
    async def get_balance(self, token: str, user_id: str) -> Optional[int]:
        """查询账号剩余积分，失败返回 None"""
        try:
            resp = await self._http.get(
                f"{API_BASE}/wallet/{user_id}/package",
                headers=self._auth_headers(token),
            )
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, dict):
                return data.get("balance") or data.get("credit")
            if isinstance(data, list) and data:
                total = sum(pkg.get("balance", 0) for pkg in data)
                return total
            return None
        except Exception:
            logger.warning("查询余额失败: user_id=%s", user_id, exc_info=True)
            return None

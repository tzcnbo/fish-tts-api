"""FastAPI 入口 + 路由"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response

from account_manager import AccountManager
from client import FishAudioClient
from models import AccountStatus, TTSRequest
from recaptcha import ReCaptchaProvider

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

recaptcha_provider = ReCaptchaProvider()
fish_client = FishAudioClient(recaptcha_provider)
manager = AccountManager(fish_client)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await recaptcha_provider.start()
    manager.load_config()
    await manager.refresh_all_balances()
    await manager.start_auto_refresh()
    logger.info("服务已启动，共 %d 个账号", manager.account_count)
    yield
    await manager.stop_auto_refresh()
    await fish_client.close()
    await recaptcha_provider.stop()
    logger.info("服务已关闭")


app = FastAPI(title="Fish Audio TTS API", lifespan=lifespan)


# ── POST /api/tts ─────────────────────────────────────────────
@app.post("/api/tts")
async def tts(req: TTSRequest):
    """将文本转为语音，返回音频文件流"""
    defaults = manager.defaults

    try:
        account = manager.pick_account()
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))

    model_id = req.model_id or defaults.get("model_id", "")
    if not model_id:
        raise HTTPException(status_code=400, detail="未指定 model_id 且无默认值")

    fmt = req.format or defaults.get("format", "mp3")

    try:
        audio_data = await fish_client.synthesize(
            token=account.token,
            model_id=model_id,
            text=req.text,
            speed=req.speed if req.speed is not None else defaults.get("speed", 1.0),
            volume=req.volume if req.volume is not None else defaults.get("volume", 0),
            temperature=req.temperature if req.temperature is not None else defaults.get("temperature", 0.9),
            top_p=req.top_p if req.top_p is not None else defaults.get("top_p", 0.9),
            fmt=fmt,
            backend=defaults.get("backend", "s1"),
        )
    except Exception as e:
        logger.error("TTS 合成失败: %s", e, exc_info=True)
        raise HTTPException(status_code=502, detail=f"TTS 合成失败: {e}")

    content_type = {
        "mp3": "audio/mpeg",
        "wav": "audio/wav",
        "flac": "audio/flac",
    }.get(fmt, "audio/mpeg")

    return Response(content=audio_data, media_type=content_type)


# ── GET /api/accounts ─────────────────────────────────────────
@app.get("/api/accounts", response_model=list[AccountStatus])
async def list_accounts():
    """查询所有账号的名称、余额、状态"""
    return manager.list_accounts()


# ── GET /api/health ───────────────────────────────────────────
@app.get("/api/health")
async def health():
    """服务健康检查"""
    accounts = manager.list_accounts()
    available = sum(1 for a in accounts if a.available)
    return {
        "status": "ok" if available > 0 else "degraded",
        "total_accounts": len(accounts),
        "available_accounts": available,
    }


# ── 启动入口 ──────────────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn

    manager.load_config()
    srv = manager.server_config
    uvicorn.run("main:app", host=srv.get("host", "0.0.0.0"), port=srv.get("port", 8000), reload=False)

"""请求/响应数据模型"""

from typing import Optional

from pydantic import BaseModel, Field


class TTSRequest(BaseModel):
    """TTS 合成请求参数"""

    text: str = Field(..., min_length=1, max_length=5000, description="要转换的文本")
    model_id: Optional[str] = Field(None, description="音色模型 ID，为空时使用配置默认值")
    speed: Optional[float] = Field(None, ge=0.5, le=2.0, description="语速")
    volume: Optional[int] = Field(None, ge=-10, le=10, description="音量调节")
    temperature: Optional[float] = Field(None, ge=0.0, le=1.0)
    top_p: Optional[float] = Field(None, ge=0.0, le=1.0)
    format: Optional[str] = Field(None, pattern=r"^(mp3|wav|flac)$")


class AccountStatus(BaseModel):
    """账号状态信息"""

    name: str
    user_id: str
    balance: Optional[int] = None
    available: bool = True
    error: Optional[str] = None

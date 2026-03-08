# Fish Audio TTS API

封装 Fish Audio 网页端 TTS 内部接口的 REST API 服务。通过网页登录的 session token 调用 `api.fish.audio`，支持多账号轮询、自动获取 reCAPTCHA token。

## 部署步骤（Linux 服务器 + Docker）

### 1. 克隆仓库

```bash
git clone https://github.com/tzcnbo/fish-tts-api.git
cd fish-tts-api
```

### 2. 创建配置文件

```bash
cp config.yaml.example config.yaml
```

编辑 `config.yaml`，填入真实的 `token` 和 `user_id`：

```yaml
accounts:
  - name: "账号1"
    token: "你的token"        # 从 fish.audio 网页端 F12 → Application → Local Storage → token
    user_id: "你的user_id"    # 从 F12 → Network → 找 /wallet/xxx/package 请求，xxx 即 user_id
```

`defaults.model_id` 是默认音色模型 ID，可在 fish.audio 网页选择模型后从 URL 中获取。

### 3. 构建并启动

```bash
docker compose up -d --build
```

首次构建需要下载 Playwright Chromium，耐心等待。

### 4. 验证服务

```bash
# 健康检查
curl http://localhost:8900/api/health

# 查看账号余额
curl http://localhost:8900/api/accounts

# 测试 TTS（返回 MP3 音频）
curl -X POST http://localhost:8900/api/tts \
  -H "Content-Type: application/json" \
  -d '{"text": "你好世界"}' \
  -o test.mp3
```

## API 接口

### POST /api/tts

文本转语音，返回音频二进制流。

**请求体：**

```json
{
  "text": "要转换的文本（必填，最长5000字）",
  "model_id": "音色模型ID（可选，不填用默认）",
  "speed": 1.0,
  "volume": 0,
  "temperature": 0.9,
  "top_p": 0.9,
  "format": "mp3"
}
```

**响应：** `audio/mpeg` 二进制流

### GET /api/accounts

返回所有账号的名称、余额、可用状态。

### GET /api/health

返回服务健康状态和可用账号数。

## OpenClaw Skill 接入

将 `openclaw-skill` 目录复制到 OpenClaw 的 skills 目录：

```bash
cp -r openclaw-skill ~/.openclaw/skills/fish-tts
```

设置 API 地址环境变量（指向部署服务的地址）：

```bash
export FISH_TTS_API_URL="http://你的服务器IP:8900"
```

之后在 OpenClaw 对话中说"把这段话转成语音"即可触发。

## 项目结构

```
├── main.py              # FastAPI 入口 + 路由
├── client.py            # Fish Audio HTTP 客户端（TTS 合成 + 余额查询）
├── account_manager.py   # 多账号管理、余额优先选择
├── recaptcha.py         # Playwright 自动获取 reCAPTCHA Enterprise token
├── models.py            # Pydantic 数据模型
├── config.yaml.example  # 配置文件模板
├── Dockerfile           # Docker 构建（含 Playwright + Chromium）
├── docker-compose.yml   # 一键部署
├── requirements.txt     # Python 依赖
└── openclaw-skill/      # OpenClaw Skill
    └── SKILL.md
```

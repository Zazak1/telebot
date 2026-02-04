# Canada-28 Telegram Pusher

接收 Canada-28 开奖预测 webhook，通过 Telethon (MTProto) 推送消息到 Telegram 群组/频道。

## 功能特点

- ✅ FastAPI 高性能 webhook 接收
- ✅ Telethon MTProto 用户号推送（不依赖 Bot API）
- ✅ StringSession 无状态部署
- ✅ 基于 SHA256 的幂等去重
- ✅ FloodWait 等异常处理
- ✅ 结构化 JSON 日志
- ✅ Docker 容器化部署

## 项目结构

```
canada28-telegram-pusher/
├── app/
│   ├── __init__.py
│   ├── main.py           # FastAPI 入口
│   ├── config.py         # 环境变量配置
│   ├── schemas.py        # Pydantic 数据模型
│   ├── telegram_client.py # Telethon 客户端
│   ├── state.py          # 去重状态管理
│   └── formatter.py      # 消息格式化
├── scripts/
│   ├── gen_string_session.py  # 生成 StringSession
│   └── list_chats.py          # 列出群组 ID
├── tests/
│   ├── test_formatter.py
│   ├── test_state.py
│   └── test_webhook.py
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml        # ruff 配置
├── .env.example
├── nginx.conf.example
└── canada28-pusher.service
```

## 环境变量

| 变量名 | 必填 | 说明 | 示例 |
|--------|------|------|------|
| `TG_API_ID` | ✅ | Telegram API ID | `12345678` |
| `TG_API_HASH` | ✅ | Telegram API Hash | `abcdef123456...` |
| `TG_STRING_SESSION` | ✅ | Telethon StringSession | `1BVtsOH...` |
| `TG_TARGET` | ✅ | 目标群组/频道 | `-100123456789` 或 `@channel` |
| `WEBHOOK_TOKEN` | ✅ | Webhook 验证 token | `my_secret_token` |
| `STATE_PATH` | ❌ | 去重状态文件路径 | `./state.json` |
| `LOG_LEVEL` | ❌ | 日志级别 | `INFO` |
| `MAX_BODY_BYTES` | ❌ | 请求体大小限制 | `200000` |

## 快速开始

### 1. 获取 Telegram API 凭证

1. 访问 https://my.telegram.org
2. 登录后进入 "API development tools"
3. 创建应用，获取 `api_id` 和 `api_hash`

### 2. 生成 StringSession

```bash
# 安装依赖
pip install telethon

# 运行生成脚本
python scripts/gen_string_session.py
```

按提示输入：
- API ID
- API Hash
- 手机号（国际格式，如 +8613800138000）
- 验证码
- 二步验证密码（如有）

生成的 StringSession 将打印到终端，请妥善保存。

### 3. 获取目标群组 ID

```bash
# 设置环境变量
export TG_API_ID=12345678
export TG_API_HASH=your_api_hash
export TG_STRING_SESSION=your_string_session

# 列出所有群组
python scripts/list_chats.py
```

复制目标群组的 ID（频道/超级群组格式为 `-100XXXXXXXXXX`）。

### 4. 本地运行

```bash
# 克隆项目
git clone <repo-url>
cd canada28-telegram-pusher

# 安装依赖
pip install -r requirements.txt

# 复制并编辑环境变量
cp .env.example .env
# 编辑 .env 填入真实值

# 加载环境变量
source .env  # 或使用 dotenv

# 启动服务
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### 5. 配置上游 PUSH_WEBHOOK_URL

在 Canada-28 项目中配置：

```
PUSH_WEBHOOK_URL=https://your-domain.com/webhook/your_secret_token
```

## API 接口

### POST /webhook/{token}

接收 Canada-28 预测推送。

**请求体：**
```json
{
  "issue": "12345",
  "predictions": [
    {
      "issue": "12345",
      "algorithm_id": "algo1",
      "algorithm_name": "算法一",
      "prediction": {
        "big_small": "Big",
        "odd_even": "Odd",
        "big_small_cn": "大",
        "odd_even_cn": "单"
      },
      "updated_at": "2024-01-15T10:30:00Z"
    }
  ]
}
```

**响应：**
- `200 OK` - `{"ok": true, "skipped": false, "message": "Message sent"}`
- `200 OK` - `{"ok": true, "skipped": true, "message": "Duplicate payload"}` (重复)
- `404 Not Found` - token 不匹配
- `413 Payload Too Large` - 请求体过大
- `422 Unprocessable Entity` - 无效 JSON 结构
- `429 Too Many Requests` - Telegram FloodWait
- `503 Service Unavailable` - 发送失败

### GET /healthz

健康检查。

**响应：** `{"ok": true}`

## 测试 Webhook

```bash
# 发送测试请求
curl -X POST "http://localhost:8000/webhook/your_secret_token" \
  -H "Content-Type: application/json" \
  -d '{
    "issue": "12345",
    "predictions": [
      {
        "issue": "12345",
        "algorithm_id": "algo1",
        "algorithm_name": "算法一",
        "prediction": {
          "big_small": "Big",
          "odd_even": "Odd",
          "big_small_cn": "大",
          "odd_even_cn": "单"
        },
        "updated_at": "2024-01-15T10:30:00Z"
      },
      {
        "issue": "12345",
        "algorithm_id": "algo2",
        "algorithm_name": "算法二",
        "prediction": {
          "big_small": "Small",
          "odd_even": "Even",
          "big_small_cn": "小",
          "odd_even_cn": "双"
        },
        "updated_at": "2024-01-15T10:35:00Z"
      }
    ]
  }'

# 健康检查
curl http://localhost:8000/healthz
```

## Docker 部署

```bash
# 构建镜像
docker build -t canada28-telegram-pusher .

# 使用 docker-compose 运行
docker-compose up -d

# 查看日志
docker-compose logs -f
```

## Systemd 部署

```bash
# 复制服务文件
sudo cp canada28-pusher.service /etc/systemd/system/

# 编辑服务文件，修改路径
sudo systemctl edit --full canada28-pusher.service

# 启动服务
sudo systemctl daemon-reload
sudo systemctl enable canada28-pusher
sudo systemctl start canada28-pusher

# 查看状态
sudo systemctl status canada28-pusher
```

## Nginx 反向代理

```bash
# 复制配置
sudo cp nginx.conf.example /etc/nginx/sites-available/canada28-pusher

# 修改域名和 SSL 证书路径
sudo nano /etc/nginx/sites-available/canada28-pusher

# 启用站点
sudo ln -s /etc/nginx/sites-available/canada28-pusher /etc/nginx/sites-enabled/

# 测试并重载
sudo nginx -t
sudo systemctl reload nginx
```

## 开发

```bash
# 安装开发依赖
pip install -r requirements.txt

# 代码检查
ruff check app/ tests/

# 代码格式化
ruff format app/ tests/

# 运行测试
pytest -v
```

## Telegram 消息格式

```
🎲 **Canada-28 预测更新**
📌 期号：**12345**

• 算法一：大/单（Big/Odd）
• 算法二：小/双（Small/Even）

⏰ 更新时间：2024-01-15 10:35:00
```

## 安全注意事项

⚠️ **重要：**

1. **永远不要提交 `.env` 文件**到版本控制
2. **StringSession 等同于登录凭证**，泄露会导致账号被盗
3. 使用强随机 `WEBHOOK_TOKEN` 防止未授权请求
4. 生产环境使用 HTTPS
5. 配置 Nginx 限流防止 DDoS

## License

MIT

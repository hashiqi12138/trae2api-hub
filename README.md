# Trae2API-Hub — 国际版、国内版双区多账号网关中枢

<p align="center">
  <img src="https://img.shields.io/badge/Release-v1.1.5-2496ED?style=flat-square" alt="Version 1.0.0">
  <img src="https://img.shields.io/badge/Python-3.11+-blue.svg?style=flat-square" alt="Python">
  <img src="https://img.shields.io/badge/API-OpenAI_Compatible-412991?style=flat-square" alt="OpenAI API">
  <img src="https://img.shields.io/badge/Dual_Realm-CN_%26_Intl-0DBD8B?style=flat-square" alt="Dual Realm">
  <img src="https://img.shields.io/badge/Docker-amd64_%7C_arm64-2496ED?style=flat-square" alt="Docker">
  <img src="https://img.shields.io/badge/License-MIT-green.svg?style=flat-square" alt="License">
  <img src="https://img.shields.io/badge/Zero-Dependency-ff69b4?style=flat-square" alt="Zero Dependency">
</p>

**Trae2API-Hub** 把 Trae **国际版**与**国内版**的原生模型服务封装成标准 **OpenAI 兼容 API**，支持 Chat Completions、Responses（Codex / Claude Code）与 Anthropic Messages。项目提供双区账号池、自动换区、模型目录、流式推理、工具调用，以及一套完整的 Web 监控看板。

> **1.1.5 的核心变化：模型状态更准确。** 官方客户端可用、但网关 raw_chat 未接入的模型标为「仅 App」，不再误显示为「不可用」；同 Key 模型行自动去重。 看板现在直接读取 Trae v2 entitlement 的 usage_summary，并同时展示国内版与国际版账号。 看板检测到新版本后会显示顶部徽标与「一键更新」按钮，点击即可下载、备份、替换并自动重启。
>
> **1.0.0 的基础：国际版不再需要 Trae 桌面版。**  
> 修复了旧版本头导致的 `4015` 和错误鉴权方案导致的 `4023`，国际版现在使用当前客户端版本头 + `Authorization: Bearer <access_token>` 直接调用官方 `llm_raw_chat`。**Docker / Linux 无桌面环境可以直接运行**，不需要启动 Trae、调试端口或 `websocket-client`。

---

## 🖼️ 看板预览

**网关总览** — 双区状态、账号池、调度器与实时请求：

![网关总览](docs/img/dashboard.png)

**模型库** — 双区模型、上下文/最大输出/思考档位、Free / 升级标记：

![模型库](docs/img/models.png)

**API Key 用量** — 按 Key 的 Token 趋势、模型分布、延迟、日配额与最近请求：

![Key 用量](docs/img/key-usage.png)

**设置** — API Key、模型白名单、日配额、自动降级、配置备份：

![设置](docs/img/settings.png)

---

## ✨ 功能矩阵

### 双区与直连

- 🌐 **国际版**：`core-normal.traeapi.us`，直接 HTTP，不依赖桌面版
- 🇨🇳 **国内版**：`api.trae.com.cn`，沿用成熟链路
- 🔁 **自动换区**：按模型归属自动路由，显式 `?realm=` / `X-Realm` 永远优先
- 🧠 **模型目录**：`/v1/models` 使用同区快照和本网关可用性，保持客户端模型 ID 稳定。国内版 32 个模型全部走 v5/generate 推理通道，清单见 [模型清单与推理通道](#-模型清单与推理通道)；国际版目录 10 个、6 个可直接调用。面板会话可通过 `/models/available` 查看账号实时目录；异常时回落同区快照，目录独有模型仅供诊断。
- 🔒 **升级模型标记**：Claude Opus/Sonnet、GPT-6/GPT-5.5 等返回 `upgrade_required=true`，不会伪装成“风控”

### 账号与稳定性

**支持范围：国内版/国际版个人账号。Trae Enterprise/SaaS 尚未接入**，不是选择 `intl` 即可使用的同一协议；显式企业登录态会在导入、刷新和请求前报 `unsupported_enterprise_account`，不回退个人版主机。详见 [企业版支持说明](docs/ENTERPRISE.md)。

- **浏览器 OAuth 登录**：在「添加账号」选择国内版/国际版，打开官方授权页；支持本机自动回调、远程浏览器粘贴回调、取消与超时处理，详见 [OAuth 登录说明](docs/OAUTH.md)。
- 多账号池、权重、启停、冷却、失败重试与自动轮换
- 双区独立选号，Key 可绑定固定出口
- 会话亲和：同一对话优先固定账号，提升上游 prompt cache 命中
- 额度快照：解析 `notify_usage`，提供 `/quota`、`/v1/quota`
- **额度预警 + 自动降级**：额度耗尽或模型需升级时，自动切到备用模型/出口，响应头 `X-Trae-Degraded`

### API Key 治理

- 多 Key、独立出口、启停、随机生成、掩码展示
- **模型白名单**：`Gemini-*`、`Kimi-*` 等 fnmatch 通配
- **Key 级日配额**：`daily_requests` / `daily_tokens`，0 = 不限制
- 超限 429，模型不匹配 400，均带中文可执行说明
- 按 Key 的用量透视：请求、Token、缓存、平均延迟、模型分布、最近请求

### 协议与客户端

- OpenAI **Chat Completions**：`/v1/chat/completions`
- OpenAI **Responses**：`/v1/responses`（Codex / Claude Code）
- **Anthropic Messages**：`/v1/messages`
- 流式 SSE、`reasoning_content`、工具调用、DSML 回退解析
- 兼容 Cursor、Continue、Cline、Codex、Claude Code、OpenAI SDK 等

### 运维与部署

- 7×24 定时任务：Token 保活、用量刷新、签到、模型探测
- 配置备份 / 恢复：`GET /config/export`、`POST /config/restore`
- 单进程、标准库实现，CN/INTL 推理链路零 pip 依赖
- Docker Compose / GHCR 多架构镜像（amd64 + arm64）
- 玻璃拟态看板：桌面 / 移动端自适应，8 个页签

---

## 🚀 快速开始

### 方式一：本机直接运行（推荐先试）

Windows：

```bat
start-trae2api-hub.bat
```

Linux / macOS：

```bash
chmod +x start-trae2api-hub.sh
./start-trae2api-hub.sh
```

- API Base：`http://127.0.0.1:8791/v1`
- 看板：`http://127.0.0.1:8791/`
- 面板默认密码：`admin`（登录后请立即修改）

### 方式二：Docker Compose

```bash
git clone https://github.com/shuishuipingan/trae2api-hub.git
cd trae2api-hub
docker compose up -d --build
docker compose logs -f
```

- 端口：`8791`
- 持久化：`./accounts`（凭证 / 设置）、`./usage`（用量流水）
- 首次以 LAN 模式启动会生成随机 API Key，打印在日志：

```bash
docker compose logs trae2api-hub | grep -i "api key"
```

### 方式三：GHCR 预构建镜像

```bash
docker pull ghcr.io/shuishuipingan/trae2api-hub:latest

docker run -d --name trae2api-hub --restart unless-stopped \
  -p 8791:8791 \
  -v $(pwd)/accounts:/app/accounts \
  -v $(pwd)/usage:/app/usage \
  -e TZ=Asia/Shanghai \
  ghcr.io/shuishuipingan/trae2api-hub:latest
```

- 包页面：[GHCR Packages](https://github.com/shuishuipingan/trae2api-hub/pkgs/container/trae2api-hub)
- 版本记录：[Releases](https://github.com/shuishuipingan/trae2api-hub/releases)

---

## 📡 调用示例

### Chat Completions

```bash
curl http://127.0.0.1:8791/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer YOUR_API_KEY" \
  -d '{
    "model": "Gemini-3.1-Pro-Preview",
    "messages": [{"role": "user", "content": "用三句话介绍 Trae"}],
    "stream": true
  }'
```

### OpenAI Python SDK

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://127.0.0.1:8791/v1",
    api_key="YOUR_API_KEY",
)

resp = client.chat.completions.create(
    model="Doubao-1.5-pro",
    messages=[{"role": "user", "content": "你好"}],
)
print(resp.choices[0].message.content)
```

### 模型列表

```bash
curl "http://127.0.0.1:8791/v1/models?realm=intl"
curl "http://127.0.0.1:8791/v1/models?realm=cn"
```

- `realm=cn`：**32 个**国内版模型，全部走 v5/generate，完整清单见 [模型清单与推理通道](#-模型清单与推理通道)
- `realm=intl`：**6 个**可直接调用的国际版模型（目录快照共 10 个，其余 4 个需要升级，调用返回 `upgrade_required`）

### Claude Desktop 第三方推理（Gateway 别名视图）

Claude Desktop 对 `custom-3p`（`providerId=gateway`）发现的模型会跑本地白名单：放行含 `claude`/`sonnet`/`opus`/`haiku`/`anthropic` 等词或 `sonnet-4` 形态的 id，拒绝含 `deepseek`/`glm`/`kimi`/`qwen`/`minimax`/`doubao`/`seed-` 等竞品词的 id——网关真实 cn 模型名会全部被过滤（按客户端源码规则离线核对通过数为 0/32）。

网关内置了 **Claude 兼容别名视图**，无需外挂代理：

- **配置项**：提供商类型选 `gateway`（自定义第三方网关）；**Base URL 填根地址 `http://127.0.0.1:8791`（不带 `/v1`）**——Claude Desktop 会自行拼接 `/v1/models` 和 `/v1/messages`；API Key 填网关 Key（支持 `Authorization: Bearer` 与 `x-api-key`）。
- **触发条件**：请求 `/v1/models` 带 `anthropic-version` 头时返回别名视图（Claude Desktop 发现固定带 `anthropic-version: 2023-06-01` 请求 `/v1/models?limit=1000`）。也可手动用 `?claude_alias=1` 或 `?view=claude` 预览。**不带该头的普通 OpenAI 客户端 `/v1/models` 完全不变。**
- **默认别名**（离线确定性生成，覆盖全部 cn 独占 chat 模型）：
  - `sonnet-cn01` … `sonnet-cnNN`：逐个映射合法 cn 模型；
  - `haiku-cn01`：默认指向 `DeepSeek-V4-Flash-Official`；
  - `opus-cn01`：默认指向 `DeepSeek-V4-Pro-Official`。
- **客户端显示与默认档位**：每行 `display_name` 为 `真实显示名 (别名)`（如 `DeepSeek-V4-Flash (sonnet-cn01)`），避免客户端 `Jli` 分组折叠；同时带 `anthropic_family_tier` 与每档首条 `is_family_default`，使客户端 `ANTHROPIC_DEFAULT_{SONNET,HAIKU,OPUS}_MODEL` 默认指向 `sonnet-cn01` / `haiku-cn01` / `opus-cn01` 等别名，后台小模型调用也不会回退成 `claude-*` 真名。
- **热更新自定义映射**：面板设置接口 `POST /settings/save` 支持 `claude_aliases` 字段（落盘到 `settings.json`，**每次请求现读、无需重启网关**）：
  - 传 `{"sonnet-fast": "DeepSeek-V4.1-Flash", "opus-main": "DeepSeek-V4-Pro-Official"}` 覆盖映射；
  - 传 `{}` 表示不暴露任何别名；传 `null` 或 `"default"` 删除配置、恢复默认映射；
  - 别名仅允许 `sonnet-`/`opus-`/`haiku-` 前缀 + 小写字母/数字/连字符（自动过客户端白名单、不含竞品词、不以 `claude` 开头）；目标必须是当前 **cn 独占** chat 模型（`key_realm_span == ("cn",)` 且 `exclusive_realm == "cn"`）；非法映射整体返回 400，不部分落盘。
- **防误落 intl 保护**：`/v1/messages` 收到未注册别名或任何 `claude*` 名称时本地直接返回 400，**绝不转发上游**（`claude` 在网关 `INTL_EXCLUSIVE_PREFIXES` 中，原样直发会被判到 intl）。命中别名后先改写为真实 cn 模型再走路由；同时仍受显式 `?realm=`/`X-Realm`、Key 绑定出口、全局封禁和 Key 模型白名单约束（白名单填别名、显示名或真实 cn 模型名任一命中即放行）。
- **升级生效**：别名视图属于网关进程内代码；若你的网关进程是在加入该功能之前启动的，需在方便时重启网关进程后才会出现别名（面板/账号配置热生效，进程代码不热加载）。

---

## 🔀 Qoder CN 中转（可选）

除 Trae 双区外，网关还可以把 **Qoder CN** 当作第三个上游，与 Trae 并列共用
`/v1/chat/completions`。配置完整凭据后才可用；未配置时不读取桌面登录态、不访问 Qoder 上游。当前仅支持 Chat Completions，不支持 Qoder 的 Responses / Anthropic Messages。

### 模型命名

Qoder 的模型 id 一律带 `qoder/` 前缀。两家都有 GLM-5.3 / Kimi-K3，裸名会选到错的那一家：

| id | 模型 | id | 模型 |
|---|---|---|---|
| `qoder/auto` | Auto | `qoder/gmodel` | GLM-5.3 |
| `qoder/qmodel_latest` | Qwen4-Max-Preview | `qoder/gfmodel` | GLM-5.3-Flash |
| `qoder/qmodel_38max` | Qwen3.8-Max | `qoder/kmodel_latest` | Kimi-K3.1-Pro |
| `qoder/qfmodel` | Qwen3.8-Flash | `qoder/kmodel` | Kimi-K2.8-Preview |
| `qoder/dmodel` | DeepSeek-V4-Pro | `qoder/jmodel` | Step-5-Preview |
| `qoder/dfmodel` | DeepSeek-Flash | `qoder/mmodel` | MiniMax-M3.1-Flash |

**仅接受 `qoder/<key>`**。裸 key / 显示名不选择 Qoder，避免抢占 Trae 路由；以上为示例，实际可用模型以配置账号的 `/v1/models` 目录为准。Qoder 归属 CN：绑定国际出口的 Key 不可调用；既有模型白名单、封禁、日配额与本地上下文预算同样生效。`tool_choice` 仅支持省略或 `auto`，其他取值明确报错。

```bash
curl http://127.0.0.1:8791/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"qoder/gmodel","messages":[{"role":"user","content":"hi"}],"stream":false}'
```

### 凭据

推荐通过以下三个**必填**环境变量配置；任一认证变量存在即使用 env 模式，缺项明确失败，不从个人文件补齐。核心网络协议只用标准库。Windows 桌面导入默认关闭，须显式设置 `QODER_DESKTOP_IMPORT=1`；此可选路径使用 DPAPI，并额外需要 `pycryptodome`（`python -m pip install pycryptodome`），不包含在默认镜像中。

| 变量 | 用途 |
|---|---|
| `QODER_CN_TOKEN` | `dt-` 开头的访问令牌（给了就不读桌面端） |
| `QODER_CN_UID` | 账号 uid |
| `QODER_CN_MACHINE_ID` | 必填机器标识；env 模式不回退个人缓存 |
| `QODER_DESKTOP_IMPORT` | `1` 显式开启 Windows 桌面只读导入；默认关闭 |
| `QODER_CN_DATA_DIR` | 覆盖桌面端数据目录 |
| `QODER_DISABLE` | 设为 `1` 整体关闭 Qoder 通道 |

自检：`python trae_qoder.py`（打印凭据、模型列表，并跑一次对话）。

> 思考型模型（如 `qoder/kmodel_latest`）会先吐大量 `reasoning_content`，
> `max_tokens` 给小了会只拿到思考、`content` 为空。正文在 `message.content`，
> 思考过程在 `message.reasoning_content`。

---

## 🧭 国际版模型与额度

国际版目录快照共 10 个模型：`/v1/models?realm=intl` 只列出其中 6 个可直接调用的，另外 4 个需要升级：

| 模型 | 状态 |
|---|---|
| Gemini-3.1-Pro-Preview | ✅ Free |
| Gemini-3-Flash-Preview | ✅ Free |
| Gemini-2.5-Pro | ✅ Free |
| Gemini-2.5-Flash | ✅ Free |
| Kimi-K2-0905 | ✅ Free |
| Grok-4 | ✅ Free |
| Claude-Opus-4.7 | ⬆️ 需升级 |
| Claude-Sonnet-4.6 | ⬆️ 需升级 |
| GPT-5.5 | ⬆️ 需升级 |
| GPT-6-Astra | ⬆️ 需升级 |

官方免费额度用尽时返回 `4008 quota exceeded`，网关统一转成 **HTTP 429** + `Retry-After: 60`，不会冷却账号，也不会伪装成 4015 风控。

```http
HTTP/1.1 429 Too Many Requests
Retry-After: 60

{
  "error": {
    "type": "quota_exceeded",
    "message": "Trae 免费额度已用尽（4008 quota exceeded）..."
  }
}
```

查看剩余额度：

```bash
curl -H "X-Panel-Token: $PANEL_TOKEN" http://127.0.0.1:8791/quota
```

---

## 🛡️ API Key 配额与模型白名单

设置页「API Key 与出口绑定」每个 Key 支持：

```json
{
  "name": "Cursor",
  "realm": "intl",
  "models": ["Gemini-*", "Kimi-*"],
  "daily_requests": 200,
  "daily_tokens": 2000000
}
```

- `models`：大小写不敏感，支持 `*` 通配；空 = 不限制
- `daily_requests`：当日成功请求数；0 = 不限制
- `daily_tokens`：当日成功请求 token；0 = 不限制
- 计数来源：`usage.jsonl`，10 秒缓存，不增加上游调用

---

## 🪂 额度预警与自动降级

设置页可配置：

```json
{
  "enabled": true,
  "fallback_model": "Doubao-1.5-pro",
  "fallback_realm": "cn",
  "on_quota": true,
  "on_upgrade": true,
  "warn_below": 10
}
```

触发后自动换模型/出口：

```http
X-Trae-Degraded: Gemini-3.1-Pro-Preview -> Doubao-1.5-pro (quota)
```

- 面板顶部显示国际版额度告警
- 账号行显示 `INTL 额度已用尽`
- 自动降级默认关闭，可在设置页显式开启

---

## 💾 配置备份 / 恢复

设置页「配置备份 / 恢复」：

- 一键导出 `settings`（面板密码、API Key、limits、auto_degrade）+ 双区账号凭证
- 恢复前自动写 `accounts/config-backup-<时间>.json`
- 恢复后面板可能需要重新登录

接口：

```http
GET  /config/export?download=1
POST /config/restore
```

两者都需要 **面板 token**，不接受普通 API Key。

---

## 🔄 版本检测与一键更新

- 看板加载时强制检查 GitHub 最新 Release；有更新时顶部出现「有新版本 → 一键更新」。
- 设置 → 运行信息也会显示当前版本、最新版本与「一键更新」按钮。
- 点击后自动：下载 release tarball → 安全解压 → 备份到 `update-backups/` → 替换代码 → 重启网关。
- 页面轮询 `/health`，检测到新版本后自动刷新；进度与错误写入 `update.log`。
- 更新过程不会覆盖 `accounts/`、`usage/`、`.git/`、`update-backups/`。

回滚：停止网关，解压最近的 `update-backups/update-*.tar.gz` 覆盖项目目录，再重新启动。

> Docker 部署不支持容器内自更新（重建后文件会丢失）。请使用 `docker compose pull && docker compose up -d`。

## 🐳 Docker 说明

- 镜像内监听 `0.0.0.0:8791`
- 必须挂载 `/app/accounts` 和 `/app/usage`
- `HOST` / `PORT` / `API_KEY` / `TZ` 环境变量可覆盖
- 健康检查：`GET /ping`
- 数据目录 **不要提交到 Git**；`.gitignore` 已排除

---

## 🧱 项目结构

```text
trae2api-hub/
├── trae_account_types.py  # 账号协议分类（个人版 / Enterprise SaaS 识别）
├── trae_accounts.py  # 账号池：凭证生命周期、冷却与轮换、分组、导出
├── trae_activity.py  # 签到 / 领取活动流水
├── trae_admin.py  # 面板管理辅助（批量任务、分组汇总）
├── trae_agent_v3.py  # agent-v3 通道协议（国际版 / 兜底保留）
├── trae_agents.py  # 智能体一键配置
├── trae_anthropic.py  # Anthropic Messages ↔ Chat Completions 转换
├── trae_cache.py  # 带 TTL / 单飞限制的 JSON 结果缓存
├── trae_catalog.py  # 双区模型目录运行时入口（含 v5-only 静态元数据）
├── trae_client.py  # 上游协议层：IDE raw 通道、会话流式解析与错误码处理
├── trae_fingerprint.py  # 设备指纹稳定派生
├── trae_oauth.py  # IDE OAuth（授权码 + PKCE）登录与刷新
├── trae_pricing.py  # 等价 token 费用估算
├── trae_probe.py  # 模型可用性最小请求探测
├── trae_proxy.py  # HTTP 网关主入口：路由、SSE、看板 API、OpenAI/Anthropic 端点
├── trae_qoder.py  # Qoder CN 第三上游通道适配
├── trae_routing.py  # 本地路由编排与模型映射
├── trae_scheduler.py  # 维护巡检定时调度器
├── trae_settings.py  # 运行时设置（面板密码、API Key 配额与白名单等）
├── trae_sign.py  # 请求签名兼容垫片
├── trae_stats.py  # 用量统计与汇总报表
├── trae_tasks.py  # 维护任务引擎（Token 保活 / 权益用量 / 目录刷新 / 到期提醒）
├── trae_usage.py  # 用量字段解析（含缓存命中计费）
├── trae_v5.py  # v5/generate 协议客户端（CN 主力通道）+ chat_v3 文本工具协议解析
├── trae_catalog_cn.json  # 国内版模型目录快照
├── trae_catalog_intl.json  # 国际版模型目录快照
├── dashboard.html  # 看板页面（内嵌模板与样式）
├── dashboard-v3.js  # 看板交互逻辑
├── dashboard-v3.css  # 看板玻璃拟态主题样式
├── dashboard-charts.js  # 零依赖 Canvas 图表
├── tests/  # 回归测试目录（30 个 test_*.py + 2 个 _test_*.py + 2 个 JS 回归 + __init__.py）
│   ├── __init__.py  # 测试包入口：把仓库根注入 sys.path，支持 discover -t .
│   ├── _test_issue_usage.py  # 用量计费自检脚本（脚本式，CI 显式运行）
│   ├── _test_trae.py  # 主自检脚本（PASS=253 基线；脚本式，CI 显式运行）
│   ├── test_account_probe.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_agent_opencode.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_agent_v3.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_agent_v3_gateway.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_cache_accounting.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_emu_parser.py  # chat_v3 文本工具调用解析（JSON / XML / DSML）回归
│   ├── test_issue_context.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_issue_dashboard.js  # 看板前端回归（node 执行）
│   ├── test_issue_desktop.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_issue_enterprise.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_issue_fixes.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_issue_http.py  # HTTP 网关回归（脚本式，CI 显式运行）
│   ├── test_issue_import_credits.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_issue_packaging.py  # 打包回归（脚本式，CI 显式运行）
│   ├── test_issue_risk.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_issue_scheduling.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_issue_solo.py  # SOLO 回归（脚本式，CI 显式运行）
│   ├── test_issue_solo_groups.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_issue_solo_images.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_issue_stream_usage.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_issue_v115.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_live_catalog.py  # 模型目录在线获取与快照回落回归
│   ├── test_oauth_core.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_oauth_dashboard.js  # OAuth 看板前端回归（node 执行）
│   ├── test_oauth_http.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_qoder_adapter.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_qoder_http.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_session_affinity.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_solo_chat_streaming.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_startup_probe.py  # unittest 回归套件（由 discover 自动收集）
│   ├── test_v5_only_models.py  # v5-only 模型目录与元数据回归
│   └── test_v5_routing.py  # 旧 21 模型 v5 化与表外模型路由回归
├── scripts/  # 运维与仓库维护脚本（非测试）
│   ├── _diag_gateway.py  # 网关连通性与链路诊断
│   ├── _refresh_catalog.py  # 从上游刷新模型目录快照
│   ├── _refresh_pricing.py  # 刷新价格参考数据
│   └── check_clean_checkout.py  # 检查测试运行后仓库无新增未跟踪文件
├── docs/  # 项目文档与 README 截图
│   ├── ENTERPRISE.md  # 企业版协议边界说明
│   ├── OAUTH.md  # OAuth 接入说明
│   └── img/
│       ├── dashboard.png  # 看板总览截图
│       ├── key-usage.png  # 按 Key 用量页截图
│       ├── models.png  # 模型页截图
│       └── settings.png  # 设置页截图
├── i18n/  # 看板多语言资源
│   ├── README.md  # 英文说明
│   └── en.json  # 看板英文语言包
├── pricing/  # 模型价格参考数据
│   └── trae_pricing.json  # 模型价格参考表
├── tools/  # 本地调试 / 抓包辅助（.dockerignore 排除，不进镜像）
│   ├── aha_packet.json  # 本地抓包样本
│   ├── start_trae_cn_debug.ps1  # Windows 调试启动脚本
│   └── trae_ui_agent.mjs  # UI 自动化辅助脚本
├── .github/  # GitHub Actions 工作流
│   └── workflows/
│       ├── docker-publish.yml  # CI：GHCR 多架构镜像构建与发布
│       └── tests.yml  # CI：自检脚本 + unittest discover + 看板 node 回归
├── Dockerfile  # 网关镜像（COPY . /app/，由 .dockerignore 排除非运行时文件）
├── docker-compose.yml  # Compose 编排（挂载 accounts / usage）
├── .dockerignore  # 镜像构建排除规则
├── start-trae2api-hub.sh  # 一键启动脚本（本机 127.0.0.1，shell）
├── start-trae2api-hub.bat  # 一键启动脚本（本机 127.0.0.1，Windows bat）
├── start-trae2api-hub-lan.sh  # 一键启动脚本（局域网 0.0.0.0、强制 API Key，shell）
├── start-trae2api-hub-lan.bat  # 一键启动脚本（局域网 0.0.0.0、强制 API Key，Windows bat）
├── start-trae-proxy.sh  # 旧名兼容转发脚本 → start-trae2api-hub.sh
├── start-trae-proxy.bat  # 旧名兼容转发脚本 → start-trae2api-hub.bat
├── start-trae-proxy-lan.sh  # 旧名兼容转发脚本 → start-trae2api-hub-lan.sh
├── start-trae-proxy-lan.bat  # 旧名兼容转发脚本 → start-trae2api-hub-lan.bat
├── allow-firewall.sh  # 防火墙放行辅助（shell）
├── allow-firewall.bat  # 防火墙放行辅助（Windows bat）
├── README.md  # 项目说明（本文件）
├── CHANGELOG.md  # 版本变更记录
├── ISSUE_FIXES.md  # 历史问题修复记录
├── LICENSE  # 开源许可证
├── .gitignore  # Git 忽略规则（排除 accounts/、usage/、__pycache__ 等）
├── .gitattributes  # Git 属性配置
├── accounts/  # 【运行时自动创建，.gitignore/.dockerignore 排除】账号凭证、settings.json、区域状态
└── usage/  # 【运行时自动创建，.gitignore/.dockerignore 排除】usage.jsonl 请求流水、用量汇总与调度状态
```

目录约定：

- **生产代码与看板平铺在仓库根**：`Dockerfile` 使用 `COPY . /app/`，由 `.dockerignore` 排除 `tests/`、`docs/`、`tools/`、`.github/`、`accounts/`、`usage/` 等非运行时文件。
- **`tests/` 只放测试**：标准 `unittest` 用例命名为 `test_*.py` + `unittest.TestCase`，会被 CI 的 `python -m unittest discover -s tests -t .` 自动收集；5 个脚本式套件（`_test_trae.py`、`_test_issue_usage.py`、`test_issue_http.py`、`test_issue_solo.py`、`test_issue_packaging.py`）不被 discover 收集，在 `tests.yml` 中显式逐行执行；新增测试默认写成 `test_*.py` 即可自动进入 CI。
- **`scripts/` 放维护脚本**：在仓库根目录以 `python scripts/<name>.py` 调用，不被测试收集，也不参与网关运行。
- **`accounts/` 与 `usage/` 是运行时数据目录**：首次启动自动创建，包含明文凭证与用量流水，绝不提交 Git、不进镜像。

---

## 🧪 自检

```bash
python tests/_test_trae.py
```

当前基线：

```text
PASS=253  FAIL=0  SKIP=0
```

全量回归（需要 Python 3.11+，`unittest.enterContext` 自 3.11 起提供）：

```bash
python -m unittest discover -s tests -t .
```

诊断：

```bash
python scripts/_diag_gateway.py --chat
```

---

## 🔐 数据与安全

- `accounts/` 内含 token、refresh token、面板密码哈希、API Key；**绝不要提交**
- `usage/` 含请求流水；同样不要提交
- 配置导出文件包含密钥，妥善保管
- 建议生产环境修改默认面板密码、启用 API Key、限制网络入口

---

## 🗺️ Roadmap

- [x] 国际版直连（无桌面 / Docker）
- [x] 双区账号池 / 自动换区
- [x] 模型目录与升级标记
- [x] 额度预警与自动降级
- [x] API Key 日配额 / 模型白名单
- [x] 按 Key 图形化用量页
- [x] 配置一键备份 / 恢复
- [x] 版本检测与一键自动更新
- [ ] 定时配置备份与保留策略
- [ ] Webhook / 飞书 / Telegram 告警
- [ ] 智能成本-延迟路由
- [ ] 多租户账单与预算


---

## 🧬 模型清单与推理通道

网关把 **国内版 32 个**模型挂在 `/v1/models?realm=cn`，**全部走 v5/generate**：

    POST https://trae-api-cn.mchost.guru/api/agent/v5/generate
    X-Harness: true + X-Trae-Request-ID
    agent_type = solo_agent_lite | solo_agent_remote | chat_v3

### 旧通道现状（2026-12-28 对本仓两个国内版账号实测）

| 通道 | 结果 |
|---|---|
| legacy SOLO `POST /api/agent/v3/llm_utils_chat` | 一律 HTTP 403 `4011 access_rejected [U002]`（国际版账号 1001）→ 通道已废 |
| agent-v3 `POST /api/agent/v3/create_agent_task` | 同上 403 `4011` → 不再作为主通道，`AGENT_V3_MODELS` 置空 |
| IDE raw `POST /api/ide/v1/llm_raw_chat` | HTTP 200 但 SSE 内 `error 4001` → 不可用 |
| **v5 `POST /api/agent/v5/generate`** | **32/32 可用** |

因此原 21 个 SOLO 模型整体改走 v5/generate；legacy SOLO 与 agent-v3 的代码保留为国际版路径与兜底（`TRAE_V5_DISABLE=1` 可强制关闭 v5 通道并回落到 legacy SOLO）。

### 工具调用的三种形态

| 形态 | 模型数 | 机制 |
|---|---|---|
| 原生 MCP | 22 | 客户端工具转成上游 `mcp_tool_list`，`allowed_tool_names` 含 `mcp_codex_*`，模型直接产出原生 `tool_calls` |
| chat_v3 文本协议 | 5 | 上游不挂载客户端 MCP（`allowed_tool_names` 恒为 `["ToolSearch"]`），改走 v5 的 `chat_v3` agent：它不挂任何工具，模型不会改用原生函数调用被上游执行掉；工具契约与 system prompt 放进 user_message（上游会静默丢弃超大的 `raw_rules`），模型按契约吐 `<tool_call>` 文本块 |
| 账号未开通 | 5 | 上游 `error 1005 provider_failure`，需要账号套餐开通，网关侧无法修复（工具能力也无法验证） |

文本协议解析器兼容三种厂商写法：JSON `<tool_call>{...}</tool_call>`、qwen 的 `<function=NAME><parameter=KEY>…</parameter></function>`、DeepSeek 的 `<｜｜DSML｜｜ invoke name="…">`；工具结果以 `<tool_result tool="…">` 用户轮次回传，**客户端侧拿到的仍是标准原生 `tool_calls`**。

### 完整模型表（32 个）

| 模型 | 网关 model id | 推理通道 | 上下文（常规/最大） | 最大输出 | 图片 | 工具调用实测 | 备注 |
|---|---|---|---|---|---|---|---|
| Seed-Code | `Seed-Code` | v5 · solo_agent_remote | 256000 | 32000 | ✅ | ✅ 原生 `tool_calls` |  |
| DeepSeek-V4-Flash | `DeepSeek-V4-Flash` | v5 · solo_agent_lite | 116000 / 1000000 | 64000 | — | ✅ 原生 `tool_calls` |  |
| DeepSeek-V4-Pro | `DeepSeek-V4-Pro` | v5 · solo_agent_lite | 116000 / 1000000 | 64000 | — | ✅ 原生 `tool_calls` |  |
| DeepSeek-V4.1-Flash | `DeepSeek-V4.1-Flash` | v5 · solo_agent_lite | 116000 / 1000000 | 64000 | ✅ | ✅ 原生 `tool_calls` |  |
| DeepSeek-V4.1-Flash-1214 | `DeepSeek-V4.1-Flash-1214` | v5 · chat_v3 文本协议 | 1000000 / 1000000 | 128000 | ✅ | ✅ 原生 `tool_calls` |  |
| GLM-5.2 | `GLM-5.2` | v5 · solo_agent_lite | 116000 / 1000000 | 64000 | — | ✅ 原生 `tool_calls` |  |
| GLM-5.3 | `GLM-5.3` | v5 · solo_agent_lite | 116000 / 1000000 | 64000 | — | ✅ 原生 `tool_calls` |  |
| GLM-5.3-Flash | `GLM-5.3-Flash` | v5 · solo_agent_lite | 116000 / 1000000 | 64000 | ✅ | ✅ 原生 `tool_calls` |  |
| GLM-5.3-FlashX | `GLM-5.3-FlashX` | v5 · solo_agent_lite | 116000 / 1000000 | 64000 | ✅ | ✅ 原生 `tool_calls` |  |
| Kimi-K2.8-Preview | `Kimi-K2.8-Preview` | v5 · chat_v3 文本协议 | 200000 / 1000000 | 64000 | ✅ | ✅ 原生 `tool_calls` |  |
| Kimi-K3 | `Kimi-K3` | v5 · solo_agent_lite | 200000 / 1000000 | 64000 | ✅ | ✅ 原生 `tool_calls` |  |
| MiMo-V2.6-Flash | `MiMo-V2.6-Flash` | v5 · solo_agent_lite | 200000 / 981504 | 64000 | ✅ | ✅ 原生 `tool_calls` |  |
| MiMo-V2.6-Pro | `MiMo-V2.6-Pro` | v5 · solo_agent_lite | 200000 / 981504 | 64000 | ✅ | ✅ 原生 `tool_calls` |  |
| MiniMax-M3 | `MiniMax-M3` | v5 · solo_agent_lite | 116000 / 1000000 | 64000 | ✅ | ✅ 原生 `tool_calls` |  |
| Qwen3.7-Plus | `Qwen3.7-Plus` | v5 · solo_agent_lite | 200000 / 1000000 | 64000 | ✅ | ✅ 原生 `tool_calls` |  |
| Qwen3.8-Flash | `Qwen3.8-Flash` | v5 · chat_v3 文本协议 | 200000 / 1000000 | 64000 | ✅ | ✅ 原生 `tool_calls` |  |
| Qwen3.8-Max | `Qwen3.8-Max` | v5 · solo_agent_lite | 200000 / 1000000 | 64000 | ✅ | ✅ 原生 `tool_calls` |  |
| Seed-2.1-Pro-0915 | `Seed-2.1-Pro-0915` | v5 · solo_agent_lite | 256000 / 1000000 | 64000 | ✅ | ✅ 原生 `tool_calls` |  |
| Seed-2.1-Turbo | `Seed-2.1-Turbo` | v5 · solo_agent_lite | 256000 | 32000 | ✅ | ✅ 原生 `tool_calls` |  |
| Seed-Evolving | `Seed-Evolving` | v5 · solo_agent_lite | 256000 / 1000000 | 64000 | ✅ | ✅ 原生 `tool_calls` |  |
| Step-5-Preview | `Step-5-Preview` | v5 · solo_agent_lite | 116000 / 1000000 | 64000 | ✅ | ✅ 原生 `tool_calls` |  |
| Seed-2.2-Turbo | `Seed-2.2-Turbo` | v5 · solo_agent_remote | 256000 | 64000 | ✅ | ✅ 原生 `tool_calls` | 上游新出、快照无 |
| GLM-5.4 | `GLM-5.4` | v5 · solo_agent_lite | 116000 / 1000000 | 64000 | ✅ | ❌ 上游 1005 | 账号套餐未开通；上游新出、快照无 |
| Kimi-K3.1-Pro | `Kimi-K3.1-Pro` | v5 · solo_agent_lite | 200000 / 1000000 | 64000 | ✅ | ❌ 上游 1005 | 账号套餐未开通；上游新出、快照无 |
| Kimi-K3.1-Pro-Highspeed | `Kimi-K3.1-Pro-Highspeed` | v5 · solo_agent_lite | 200000 / 1000000 | 64000 | ✅ | ❌ 上游 1005 | 账号套餐未开通；上游新出、快照无 |
| Kimi-K3.2-Flash | `Kimi-K3.2-Flash` | v5 · solo_agent_lite | 200000 / 1000000 | 64000 | ✅ | ✅ 原生 `tool_calls` | 上游新出、快照无 |
| MiniMax-M2.7 | `MiniMax-M2.7` | v5 · chat_v3 文本协议 | 116000 | 16000 | — | ✅ 原生 `tool_calls` | 快照里只在 builder 组，已提升进 chat 面 |
| MiniMax-M3.1-Flash | `MiniMax-M3.1-Flash` | v5 · solo_agent_lite | 116000 / 1000000 | 64000 | ✅ | ✅ 原生 `tool_calls` | 上游新出、快照无 |
| MiniMax-M4 | `MiniMax-M4` | v5 · solo_agent_lite | 116000 / 1000000 | 64000 | ✅ | ✅ 原生 `tool_calls` | 上游新出、快照无 |
| MiniMax-M4-Highspeed | `MiniMax-M4-Highspeed` | v5 · solo_agent_lite | 116000 / 1000000 | 64000 | ✅ | ❌ 上游 1005 | 账号套餐未开通；上游新出、快照无 |
| Qwen3.6-Plus | `Qwen3.6-Plus` | v5 · chat_v3 文本协议 | 116000 | 16000 | ✅ | ✅ 原生 `tool_calls` | 快照里只在 builder 组，已提升进 chat 面 |
| Qwen4-Max | `Qwen4-Max` | v5 · solo_agent_lite | 200000 / 1000000 | 64000 | ✅ | ❌ 上游 1005 | 账号套餐未开通；上游新出、快照无 |
说明：

- 上下文按上游目录声明，`116000 / 1000000` 表示常规窗口 116K、Max 模式 1M；最大输出取自上游 `max_output_tokens` / `max_tokens`。
- 11 个模型的字段由代码内静态表补齐（`trae_catalog.V5_ONLY_MODELS`），取自上游实时目录，不写入本地快照：其中 9 个是「上游新出、快照无」，`Qwen3.6-Plus` 与 `MiniMax-M2.7` 原本只在 builder 组，已提升进 chat 面。
- 图片能力按上游目录声明；v5 模型支持 OpenAI / Anthropic 格式的内联 `data:image/…;base64,…`，网关用执行账号走官方三步上传换取 `image_id`；整次请求另受 `TRAE_MAX_PAYLOAD_BYTES` 限制（默认 50 MiB）。
- 「工具调用实测」一列是 2026-12-28 用单个 `get_weather` 工具逐个实测的结果；`❌ 上游 1005` 表示账号套餐未开通，网关本身正常。

### 环境变量

```dotenv
TRAE_V5_DISABLE=0                 # 设为 1 禁用 v5 通道
TRAE_NO_COOLDOWN=0                # 设为 1 时限流/4xx 只记错误不冻结账号（排查用，默认关闭）
TRAE_LOW_CREDIT_FLOOR=0           # 剩余积分 <= 该值时跳过选号
TRAE_CREDITS_AUTO_REFRESH=1       # 推理成功后自动防抖刷新官方余额
TRAE_CREDITS_REFRESH_DELAY=1.2    # 推理完成后延迟多少秒触发刷新
TRAE_CREDITS_REFRESH_MIN_INTERVAL=8 # 单账号最小自动刷新间隔（秒）
```

### 会话与缓存

- **会话键**：v5 请求带稳定 `session_id`（按 API Key + 显式会话 ID，缺省用首条 user 消息派生）和每请求唯一的 `request_id`；Trae 按 `session_id` 归组多轮用量，不带它时每轮都被当成新对话，prompt cache 无法连续命中、用量明细也会碎成多条。
- **账号粘性**：Chat Completions / Agent 在没有显式 session id 时用前两条消息前缀做账号亲和（`QD_AFFINITY_BY_PREFIX=1`），避免同一对话在多账号间轮转导致缓存失效；显式 session id 仍按 API Key 隔离。
- **工具续轮**：严格匹配的工具续轮只发新增工具结果并复用上游 `history_id_list`（进程内最多缓存 256 条，有效期 30 分钟）；不匹配时回退完整对话，不改变模型正文。
- **命中口径**：只读 prompt 侧字段（`prompt_cache_hit_tokens` / `cache_read_input_tokens` / `cached_tokens` / `prompt_tokens_details.cached_tokens`），不把 `completion_tokens_details` 当命中；上游未报缓存字段时保持「未知」，不伪造 0% 命中。

### 稳定性与自愈

- **4008 换号与余额隔离**：未输出任何字节前遇 `4008` 自动解绑会话粘性、标记账号 `exhausted` 并同请求换号；冷却到期但未拿到新鲜正余额快照前不会重新选中。
- **4011 治理**：首字节前 4011 轮换会话 id，二次 4011 进入账号冷却（60s 起指数递增至 900s）；agent-v3 通道还会通过 `/api/agent/v3/interrupt` 取消未完成任务。
- **会话卡死自愈**：`conversation_id` 一旦在上游被卡住，后续同 id 请求会持续返回 4011；网关在首帧前遇到 4011 会自动轮换会话盐、换用新的 `conversation_id` 对同一账号重试一次。
- **本地上下文预算**：`estimate_context_tokens()` 对内联 base64 图片按固定 1200 tokens 估算，非 CJK 字符按 0.25 token/char 估算；v5 原生通道在 prompt 未超窗时自动夹紧客户端输出预留，避免误报 400。
- **CN 设备绑定换票**：刷新 CN token 时优先走 `/trae/api/v3/oauth/ExchangeToken` + ECDSA P-256 `DeviceProof`，请求头统一为 15 位数字 `device_id` + 64 位 hex `machine_id`。

---

### 跨设备 / 跨账号

每个账号需要自己有效的 accessToken，以及该账号登录设备的：

    machine_id
    device_id

网关优先从账号 extra 的 machine_id/device_id 读取，其次读环境变量：

    TRAE_DEVICE_ID
    TRAE_MACHINE_ID

因此换设备时把该设备的 device_id/machine_id 写进账号或环境变量即可；换账号时导入该账号自己的 accessToken。不会再依赖本机 App 或 SQLCipher。

### 兼容层

旧的 UI/AHA 桥还保留在 tools/trae_ui_agent.mjs，只有在设置：

    TRAE_AGENT_UI_FALLBACK=1

且本机 Trae CN 以 CDP 9335 启动时才作为 fallback 使用。

### 边界

没有有效 CN accessToken，或 device_id/machine_id 与该账号设备不匹配时，v5 通道会被上游拒绝。这不是无账号方案。

---

## 📄 License

[MIT](LICENSE)

> Trae 是其所属公司的商标。本项目为个人学习与自托管网关实践，与官方无隶属关系；请遵守你所在地法律及官方服务条款，仅使用你拥有合法访问权的账号。

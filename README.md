# shared-memory

一份自己掌控的记忆，让 Claude、ChatGPT、Gemini 和 Grok 共用。

它是一个 MCP 服务器，数据存在你自己的 Postgres 里，只有你的 GitHub 账号能登录。

```
Claude ─┐
ChatGPT ┤                        ┌─ 登录：只认你的 GitHub 账号
Gemini ─┼─ HTTPS /mcp ─ 服务器 ──┤
Grok ───┘                        └─ Postgres：记忆和加密后的登录令牌
```

## 工具

| 工具 | 作用 |
|---|---|
| `get_profile` | 对话开始时读取你的基本信息和偏好，并列出还有哪些主题 |
| `search_memory` | 关键词搜索，支持中英文；留空则返回最新的 |
| `save_memory` | 保存一条事实。已有相似内容时不保存，先把旧的返回给模型 |
| `update_memory` | 用新版本替换旧记忆，旧版本留档 |
| `delete_memory` | 彻底删除一条记忆和它的所有旧版本 |

每条记忆的来源平台由服务器根据登录信息判断，不靠模型自己填。

## 部署

想最省事，照着 [docs/railway.md](docs/railway.md) 做。下面是适用于任何平台的通用步骤。

**1. 准备数据库和服务器。** 任何能运行 Dockerfile、提供 HTTPS 地址的平台都行，再加一个 Postgres。
服务器最好常驻：会休眠的方案第一次调用可能超时。先拿到公网地址，例如 `https://memory.example.com`。

**2. 创建 GitHub OAuth App。** 打开 GitHub → Settings → Developer settings → OAuth Apps → New OAuth App：

- Homepage URL：`https://memory.example.com`
- Authorization callback URL：`https://memory.example.com/auth/callback`

记下 Client ID，再生成一个 Client Secret。要选 OAuth App，不是 GitHub App。

**3. 设置环境变量。**

| 变量 | 内容 |
|---|---|
| `DATABASE_URL` | Postgres 连接串；如果有“直连”和“连接池”两种，用直连 |
| `BASE_URL` | 公网地址，末尾不带 `/mcp` |
| `GITHUB_CLIENT_ID` / `GITHUB_CLIENT_SECRET` | 上一步得到的 |
| `OWNER_GITHUB_LOGIN` | 你的 GitHub 用户名，只有它能登录 |
| `SIGNING_KEY` | 用 `openssl rand -hex 32` 生成；以后更换会让所有平台重新登录 |

少填任何一项，服务器都会拒绝启动。数据表会自动创建。

**4. 检查。** 打开 `https://memory.example.com/health`，应看到 `{"ok":true}`。

**5. 接入各平台。** 见 [docs/platforms.md](docs/platforms.md)。

## 本机试跑

```bash
docker run -d --name memory-db -e POSTGRES_PASSWORD=dev -e POSTGRES_DB=memory -p 5432:5432 postgres:16
export DATABASE_URL=postgresql://postgres:dev@127.0.0.1:5432/memory
LOCAL_NO_AUTH=1 uv run shared-memory
```

`LOCAL_NO_AUTH=1` 会关掉登录，所以这时只监听本机。网页版的 AI 连不到它，可以用 MCP Inspector 或 Claude Code 试。

## 查看和备份

```bash
export DATABASE_URL=...
uv run shared-memory-admin list            # 全部
uv run shared-memory-admin list 象棋        # 搜索
uv run shared-memory-admin export memories.json
uv run shared-memory-admin import memories.json
uv run shared-memory-admin delete m_1a2b3c4d5e
```

导出文件包含你的个人信息，已在 `.gitignore` 里，不要提交。

## 安全

- **授权页面：** 只在你自己刚点了“连接”时才批准。陌生链接打开的授权页一律关掉。
- **被污染的记忆：** 网页里的恶意文字可能诱导模型保存或删除记忆。服务器会提醒模型只保存你说的话，但拦不住所有情况，所以写入和删除最好保留平台的确认弹窗，并定期 `list` 看一眼、`export` 备份。
- **密钥和卡号：** 明显的 API key、银行卡号、社保号会被拒绝保存。这只是一道粗筛。
- **读到的内容会发给对应的 AI 公司。** 不要存雇主或客户的信息。
- **改 GitHub 用户名时**，要同时更新 `OWNER_GITHUB_LOGIN`，因为旧用户名可能被别人注册。

## 测试

测试会清空所连的数据库，所以库名必须包含 `test`。

```bash
docker exec memory-db createdb -U postgres shared_memory_test
export TEST_DATABASE_URL=postgresql://postgres:dev@127.0.0.1:5432/shared_memory_test
uv run pytest
```

## 已知限制

- 按词匹配，不理解同义词，也不会用中文查到英文记忆。工具说明里已要求模型同时用两种语言搜。
- 搜索时会读取全部有效记忆，几千条以内没问题，再多就该加向量检索。
- 模型不一定每次都会主动调用。`docs/platforms.md` 里的指令就是为此准备的。

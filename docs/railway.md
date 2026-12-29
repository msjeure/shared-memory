# 部署到 Railway

服务器和 Postgres 都放在 Railway，不用再开别的账号。菜单名称以 2026 年 12 月的文档为准。

**1. 建项目。** 用 GitHub 登录 [railway.com](https://railway.com)，新建项目，选择从 GitHub 仓库部署，选 `shared-memory`。
第一次部署会失败，因为还没填变量，这是正常的。

**2. 加数据库。** 在项目画布上点 Create → Database → Add PostgreSQL。名称保持默认的 `Postgres`。

**3. 生成网址。** 打开 `shared-memory` 服务 → Settings → Networking → Generate Domain，端口填 `8000`。
得到类似 `shared-memory-production.up.railway.app` 的地址。

**4. 创建 GitHub 登录。** 打开 [github.com/settings/applications/new](https://github.com/settings/applications/new)：

- Application name：`Shared Memory`
- Homepage URL：`https://第3步的地址`
- Authorization callback URL：`https://第3步的地址/auth/callback`

创建后复制 Client ID，再点 Generate a new client secret。

**5. 填变量。** 打开 `shared-memory` 服务 → Variables → Raw Editor，粘贴下面这段，再补上后四个值：

```
PORT=8000
DATABASE_URL=${{Postgres.DATABASE_URL}}
BASE_URL=https://${{RAILWAY_PUBLIC_DOMAIN}}
GITHUB_CLIENT_ID=
GITHUB_CLIENT_SECRET=
OWNER_GITHUB_LOGIN=
SIGNING_KEY=
```

`SIGNING_KEY` 在自己电脑的终端里运行 `openssl rand -hex 32` 得到。前三行照抄，Railway 会自动填入真实的值。

**6. 检查。** 部署完成后打开 `https://你的地址/health`，看到 `{"ok":true}` 就成功了。接着看 [platforms.md](platforms.md)。

以后每次推送到 `main`，Railway 都会自动重新部署，登录和记忆不受影响。

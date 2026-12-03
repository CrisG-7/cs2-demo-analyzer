# cs2-demo-analyzer

上传对手的 CS2 demo，赛前看清他们的经济决策、站位和选手习惯。0.1.0 是项目骨架：产品介绍首页、中英文切换、健康检查接口和第一版的数据库表，还不能上传 demo。

## 需要先安装

支持 macOS。只需要装两样，其余依赖由启动脚本安装：

- [uv](https://docs.astral.sh/uv/)：`curl -LsSf https://astral.sh/uv/install.sh | sh`，它会自动下载 Python 3.12
- [Node.js](https://nodejs.org/) 22.12 或更新的版本

装好后重新打开终端。第一次启动需要联网。

## 启动和停止

在仓库根目录运行：

```bash
./start.sh
```

看到“网站已启动”后，用浏览器打开终端里显示的网址（<http://127.0.0.1:5173>）。按一次 Ctrl+C，前后端都会停止。

前端用 5173 端口，后端用 8000 端口。端口被占用时脚本会说明是哪一个。健康检查：<http://127.0.0.1:8000/api/health>。

## 数据库

数据库文件是 `data/app.db`，不进 Git。每次启动会自动升级到最新，不会清空已有数据。

重建数据库（会删除本地的全部数据）：先停止网站，再运行

```bash
rm -f data/app.db data/app.db-wal data/app.db-shm
./start.sh
```

完整回退到空库（同样会删除全部数据），再次启动时会重新建表：

```bash
(cd backend && uv run alembic downgrade base)
```

## 运行测试

```bash
(cd backend && uv run pytest)
(cd frontend && npm ci && npm test)
```

## 目录

| 路径 | 内容 |
|---|---|
| `backend/app/` | Web 服务 |
| `backend/db/` | 数据库连接和迁移 |
| `backend/worker/`、`analysis/`、`ai/`、`knowledge/` | 后续版本实现，目前只有说明 |
| `backend/tests/` | 后端测试 |
| `frontend/` | React 页面；翻译文件在 `frontend/src/i18n/` |
| `deploy/` | 部署文件，SPEC-012 完成 |

锁文件是 `backend/uv.lock` 和 `frontend/package-lock.json`，改依赖时一起提交。

# cs2-demo-analyzer

上传对手的 CS2 demo，赛前看清他们的经济决策、站位和选手习惯。0.1.0 是项目骨架：产品介绍首页、中英文切换、健康检查接口和第一版的数据库表。0.2.0 加了三条命令，用真实 demo 验证解析、判断标准和 AI 摘要；网站还不能上传 demo。

## 需要先安装

支持 macOS。只需要装两样，其余依赖由启动脚本安装：

- [uv](https://docs.astral.sh/uv/)：`curl -LsSf https://astral.sh/uv/install.sh | sh`，它会自动下载 Python 3.12
- [Node.js](https://nodejs.org/) 26 或更新的版本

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

## 解析验证（0.2.0）

三条命令都在 `backend/` 目录里用 uv 运行。demo、结果和 key 都放在项目根目录（和 `src/`、`docs/` 同一层），不在代码仓库里。先在终端里设好项目根目录，这样从 `src/` 或任何工作树运行，结果都落在同一个位置：

```bash
cd backend
ROOT="$(git rev-parse --path-format=absolute --git-common-dir)/../.."
```

| 位置 | 内容 |
|---|---|
| `$ROOT/demo/` | 测试 demo，只读，命令不会修改、移动或删除它们 |
| `$ROOT/results/0.2.0/` | 所有输出 |
| `$ROOT/.env` | 一行 `DEEPSEEK_API_KEY=` 加上 key，等号两边不加空格；只有命令 3 需要 |

**命令 1：解析一场。** 写出 rounds、team_rounds、kills、grenades、positions 五个 Parquet 文件和 meta.json，终端显示地图、回合数、比分、耗时和输出位置。失败时显示一句原因，不留下写了一半的输出。

```bash
uv run python -m analysis.parse "$ROOT/demo/12.10_nuke.dem" "$ROOT/results/0.2.0/matches/12.10_nuke"
```

**命令 2：批量测量。** 逐个解析文件夹里的 `.dem` 文件，每场在单独的进程里运行，解析器和表格计算都限制为 2 个线程。

```bash
uv run python -m analysis.measure "$ROOT/demo" "$ROOT/results/0.2.0"
```

输出：`测量报告.md`（每场的耗时、内存峰值、明细大小、是否达标，以及汇总和建议）、`核对表/<文件名>.md`（逐回合的购买类型和 T 方节奏）、`matches/<文件名>/`（比赛明细）。购买类型和节奏的阈值只在 `backend/analysis/rules.py` 里，改了以后重新运行命令 2 就会重新生成核对表。

**命令 3：DeepSeek 摘要试跑。** 先运行命令 2。每场研究队伍 A，分别请 deepseek-flash 和 deepseek-v4-pro 用中文和英文各写一次，3 场共 12 次调用；累计费用到 5 元就停止。模型名、接口地址、价格表和费用上限在 `backend/ai/trial/config.toml`。

```bash
uv run python -m ai.trial "$ROOT/results/0.2.0" --match 11.28_cache --match 12.10_dust2 --match 12.5_mirage --env-file "$ROOT/.env"
```

输出：`摘要试跑报告.md`（每次的原文、引用检查、token、耗时和费用，以及总费用）。不写 `--env-file` 时从环境变量 `DEEPSEEK_API_KEY` 读取。key 不会打印，也不会写进报告。

## 运行测试

```bash
(cd backend && uv run pytest)
(cd frontend && npm ci && npm test)
```

需要真实 demo 的解析测试默认跳过。用环境变量指定 demo 文件夹来跑（10 场约 1 分钟）：

```bash
(cd backend && CS2_DEMO_DIR="$(git rev-parse --path-format=absolute --git-common-dir)/../../demo" uv run pytest)
```

命令 3 的自动测试只用假的模型回复，不联网、不花钱。

## 目录

| 路径 | 内容 |
|---|---|
| `backend/app/` | Web 服务 |
| `backend/db/` | 数据库连接和迁移 |
| `backend/analysis/` | 数据工具层：解析 demo、位置抽样、购买类型和 T 方节奏的判断（阈值在 `rules.py`）、批量测量 |
| `backend/ai/trial/` | DeepSeek 摘要试跑（0.2.0 的试跑代码，正式流程在 SPEC-007 实现） |
| `backend/worker/`、`knowledge/` | 后续版本实现，目前只有说明 |
| `backend/tests/` | 后端测试 |
| `frontend/` | React 页面；翻译文件在 `frontend/src/i18n/` |
| `deploy/` | 部署文件，SPEC-012 完成 |

锁文件是 `backend/uv.lock` 和 `frontend/package-lock.json`，改依赖时一起提交。

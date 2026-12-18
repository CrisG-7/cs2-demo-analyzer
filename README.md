# cs2-demo-analyzer

上传对手的 CS2 demo，赛前看清他们的经济决策、站位和选手习惯。0.5.0 的报告包含概览、经济、站位与路线、选手和道具五个标签。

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

它同时启动三个程序：Web 服务、解析进程和前端。看到“网站已启动”后，用浏览器打开终端里显示的网址（<http://127.0.0.1:5173>）。按一次 Ctrl+C，三个都会停止；正在分析的比赛放回队列，下次启动后继续。

前端用 5173 端口，后端用 8000 端口。端口被占用时脚本会说明是哪一个。健康检查：<http://127.0.0.1:8000/api/health>。

**用手机或另一台电脑打开：** 加上 `--lan`，终端会另外显示一个局域网网址，连着同一个 Wi-Fi 的设备都能打开：

```bash
./start.sh --lan
```

这一版没有登录：开着 `--lan` 时，同一网络里的人都能看到全部分析，也能上传。只在自己信任的网络里用，用完按 Ctrl+C。如果 Mac 开着防火墙，会询问是否允许 node 接受传入连接，要点“允许”。不加 `--lan` 时只有本机能打开。

## 上传 demo 和看报告

首页的“查看示例报告”打开随站点提供的脱敏 Mirage 样例，默认打开队伍 B 概览。点时间线上的任一局可直接看 2D 回放。换队和查看单局详情只读取静态文件，不创建分析任务，也不进入最近记录。样例品牌链接返回首页。

1. 在首页点“上传 demo”，选择或拖入一个 `.dem` 文件：一次一张地图，最大 600MB。压缩包要先解压。
2. 几秒后显示双方队伍和选手，选好研究哪一方，点“开始分析”。
3. 分析完成后点“查看报告”。也可以离开页面，之后从上传页的“最近的分析”里打开报告。

报告页上可以换成研究另一方，不用重新上传。在“站位与路线”中选阵营、按对方经济筛选，点路线看回合列表，再点一行看详情。点地图上的选手可以查看整场记录。

- 概览的速览卡可跳到对应依据。经济页的关键局行打开双方经济，右侧播放键直接回看该局。输后转 eco 时定位到失利局。
- 回合数据与回放可以互切。点击杀行从交火前 5 秒开始看，最早从冻结结束开始。回放选人后可查看个人热力图，选中投掷可查单颗轨迹。
- 选手页可查个人到访、停留、击杀和阵亡。道具页可筛选投掷点或落点，圈选附近投掷并逐颗查看。用返回操作逐层回到原来的选择和时刻。

旧报告沿用已保存的明细。没有买前现金时不筛选现金区间，没有击杀者坐标时不借用受害者位置，没有飞行采样时不补画弹道。如需补采，主动重新上传原 demo 会新建报告，已有报告保留。

旧缓存（含 0.3.0 和改版前的 0.4.0）首次打开时会从本地明细补算。未采集助攻时显示“—”，未采集的事件标志不显示。旧明细缺少第 10 秒装备和精确阵亡坐标时，报告会注明缺失，不会把未记录算作零或推测阵亡点。旧明细里仅凭轨迹无法区分主动投出和阵亡掉落时，仅该类道具的该局标为未记录。若同局有其他已确认的同类投出，仍计一个使用回合，详情显示可确认的最低次数。

**解析进程** 从数据库的任务表领任务，一次处理一个：先读名单，选好队伍后再完整解析并算出报告。demo 在单独的子进程里解析，限 2 个线程。解析进程意外停掉时，任务在 30 秒后重新排队，一个任务最多运行 3 次。`start.sh` 会启动它，也可以单独运行：

```bash
(cd backend && uv run python -m worker)
```

**文件放在哪里**（都在 `data/` 下，不进 Git）：

| 位置 | 内容 |
|---|---|
| `data/uploads/` | 上传的原始 demo。分析成功后自动删除，失败的保留 |
| `data/matches/` | 每场比赛一个目录，放解析出来的比赛明细，报告和回合详情从这里读 |
| `data/app.db` | 数据库：比赛、名单、任务和算好的报告 |

## 数据库

数据库文件是 `data/app.db`，不进 Git。每次启动会自动升级到最新，不会清空已有数据。

重建数据库（会删除本地的全部数据，包括上传的 demo 和报告）：先停止网站，再运行

```bash
rm -rf data/app.db data/app.db-wal data/app.db-shm data/uploads data/matches
./start.sh
```

回退到 0.2.0 的表结构，数据保留：

```bash
(cd backend && uv run alembic downgrade 0001)
```

完整回退到空库（会删除数据库里的全部数据），再次启动时会重新建表：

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

**命令 1：解析一场。** 写出 rounds、team_rounds、kills、grenades、positions、equipment、utility、replay_frames、replay_events、throws、flights 十一个 Parquet 文件和 meta.json，终端显示地图、回合数、比分、耗时和输出位置。失败时显示一句原因，不留下写了一半的输出。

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

## 复核站位与路线（0.4.0）

在 `backend/` 目录设置上文的 `ROOT` 后运行。已有这一版解析的比赛子目录时，可直接把它们的父目录作为第二条命令的输入。

```bash
uv run python -m analysis.measure "$ROOT/demo" ../data/measure
uv run python -m analysis.position_audit ../data/measure/matches ../data/review
```

打开 `data/review/索引.md` 查看逐场、逐回合依据，在 `逐局前压对照.md` 比较前压分类，用浏览器打开同目录的 `地图校准.html` 核对触发帧、相邻帧和分区边界。生成文件含真实比赛数据，仅供本地使用。底图来源、版本限制和重算步骤见[雷达校准说明](backend/analysis/RADAR.md)。

## 运行测试

```bash
(cd backend && uv run pytest)
(cd frontend && npm ci && npm test)
```

需要真实 demo 的测试（解析，以及从上传到报告的完整流程）默认跳过。用环境变量指定 demo 文件夹来跑（耗时取决于比赛长度与机器配置）：

```bash
(cd backend && CS2_DEMO_DIR="$(git rev-parse --path-format=absolute --git-common-dir)/../../demo" uv run pytest)
```

命令 3 的自动测试只用假的模型回复，不联网、不花钱。

## 目录

| 路径 | 内容 |
|---|---|
| `backend/app/` | Web 服务：上传（`uploads.py`）、名单、进度、报告和回合详情（`matches.py`） |
| `backend/worker/` | 解析进程：任务循环、领取和重试（`jobs.py`）、读名单和分析（`tasks.py`） |
| `backend/db/` | 数据库连接和迁移 |
| `backend/analysis/` | 数据工具层：解析 demo、位置抽样、购买类型和 T 方节奏的判断（阈值在 `rules.py`）、报告页的数据（`report.py`）、批量测量 |
| `backend/ai/trial/` | DeepSeek 摘要试跑（0.2.0 的试跑代码，正式流程在 SPEC-007 实现） |
| `backend/knowledge/` | 后续版本实现，目前只有说明 |
| `backend/tests/` | 后端测试 |
| `frontend/` | React 页面；翻译文件在 `frontend/src/i18n/` |
| `deploy/` | 部署文件，SPEC-012 完成 |

锁文件是 `backend/uv.lock` 和 `frontend/package-lock.json`，改依赖时一起提交。

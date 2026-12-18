# analysis

数据工具层：调用 awpy 解析、位置抽样、计算指标、查询回合详情。

| 文件 | 内容 |
|---|---|
| `rules.py` | 购买类型、手枪局和 T 方节奏的判断标准，阈值只写在这里 |
| `demo_parser.py` | 解析一场 demo，写出比赛明细（Parquet 和 meta.json） |
| `report.py` | 概览、每种买法、兼容旧版的关键局、回合详情及击杀定位 |
| `research.py` | 研究名单、关键经济段及买前现金缺失局 |
| `replay_capture.py`、`replay.py` | 采集回放帧和事件，按局读取时钟、状态、累计统计和单颗投掷 |
| `heat.py` | 按实际身份核对到访、有效样本、停留时间和交火位置 |
| `throws_capture.py`、`throws.py` | 关联主动投掷、飞行和生效事件，按投掷标识读取详情，兼容旧明细 |
| `export_example.py` | 用本地身份代号表生成只读示例，禁止输出原始身份和路径 |
| `advanced.py` | 构造报告的选手卡和逐回合索引，检查旧明细与雷达是否匹配 |
| `utility.py` | 在 `utility.parquet` 按回合、选手和类别保存主动投出的 tick 列表与记录完整性，保留 `grenades.parquet` 的原始轨迹供独立核对 |
| `observations.py` | 取同一时刻的站位，汇集装备、道具、阵亡、前压和进点依据 |
| `radar.py`、`places.py` | 地图分层、分区、入口与双语地名，见[雷达校准说明](RADAR.md) |
| `position_audit.py`、`calibration.py` | 导出本地逐回合抽查表与离线地图对照页 |
| `weapons.py` | 武器的通用写法 |
| `checklist.py` | 从比赛明细算出 T 方进点用时和节奏，生成逐回合核对表 |
| `parse.py` | 命令 1：解析一场 |
| `measure.py` | 命令 2：批量测量 |
| `measure_worker.py`、`threads.py` | 解析用的子进程和线程限制，命令 2 和网站的解析进程共用 |

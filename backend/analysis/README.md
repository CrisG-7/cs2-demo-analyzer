# analysis

数据工具层：调用 awpy 解析、位置抽样、计算指标、查询回合详情。

| 文件 | 内容 |
|---|---|
| `rules.py` | 购买类型、手枪局和 T 方节奏的判断标准，阈值只写在这里 |
| `demo_parser.py` | 解析一场 demo，写出比赛明细（Parquet 和 meta.json） |
| `report.py` | 报告页的数据：概览、每种买法、关键经济局和原因、回合详情 |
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

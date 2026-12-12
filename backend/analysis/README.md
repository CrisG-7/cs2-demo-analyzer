# analysis

数据工具层：调用 awpy 解析、位置抽样、计算指标、查询回合详情。

| 文件 | 内容 |
|---|---|
| `rules.py` | 购买类型、手枪局和 T 方节奏的判断标准，阈值只写在这里 |
| `demo_parser.py` | 解析一场 demo，写出比赛明细（Parquet 和 meta.json） |
| `report.py` | 报告页的数据：概览、每种买法、关键经济局和原因、回合详情 |
| `weapons.py` | 武器的通用写法 |
| `checklist.py` | 从比赛明细算出 T 方进点用时和节奏，生成逐回合核对表 |
| `parse.py` | 命令 1：解析一场 |
| `measure.py` | 命令 2：批量测量 |
| `measure_worker.py`、`threads.py` | 解析用的子进程和线程限制，命令 2 和网站的解析进程共用 |

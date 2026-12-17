# 雷达底图与校准

## 来源和坐标

`frontend/public/radar/` 使用 [CS2 Map Icons 的雷达图](https://github.com/MurkyYT/cs2-map-icons/tree/main/images/radars)，保留原 PNG 内容，将 `<地图>_radar_psd.png` 简写为 `<地图>.png`。Nuke 的下层另存为 `de_nuke_lower.png`。对照[同一仓库中的地图参数](https://github.com/MurkyYT/cs2-map-icons/tree/main/data/radar_info)核对原点、比例与楼层。素材权属和商业发布授权需在对外发布前另行核实。

底图保持原方向，左上为原点，使用 1024 × 1024 坐标系。横轴向右，纵轴向下。世界坐标按 `u = (x - pos_x) / scale` 和 `v = (pos_y - y) / scale` 投影。地图缩放时底图和标记使用同一坐标系，分区判断使用未舍入值。

| 地图 | pos_x | pos_y | scale | 楼层 |
|---|---:|---:|---:|---|
| Mirage | -3230 | 1713 | 5 | 单层 |
| Dust2 | -2476 | 3239 | 4.4 | 单层 |
| Cache | -2000 | 3250 | 5.5 | 单层 |
| Nuke | -3453 | 2887 | 7 | z 小于 -495 为下层，其余为上层 |
| Inferno | -2087 | 3870 | 4.9 | 单层 |
| Anubis | -2796 | 3328 | 5.22 | 单层 |

当前校准样本为上述六图、demo 头部 `build_num = 10955`。缺少版本号时，只有同一回合冻结结束帧中 CT 和 T 各有至少一人在本方出生点 110 个雷达单位内，才启用对应底图。其他版本、未知图名或校验不符时不套用分区。缺少准确坐标时不从地名反推位置。

## 核对方法

1. 按[运行说明](../../README.md#复核站位与路线040)生成抽查材料。打开 `地图校准.html`，先核对两队出生点、A/B 点、方向和楼层，再看当局首次触发前后相邻两帧。对照该场 Markdown 中的 tick、姓名、世界坐标和雷达落点。
2. [radar.py](radar.py) 的 `partitions` 按顺序取第一个命中区域，`pushes` 单独定义前压区。矩形包含左、上边，不包含右、下边。游戏地名和前压区分别记录，同一矩形内还要按 [passages.py](passages.py) 核对通道和世界 Z。已确认的相邻通道排除，通道或高度不足以区分时保留未知。这里的区域边界是依据样本和底图作出的工程标定，仍需用户抽查。
3. 进点时间先按比赛明细确定。沿触发者记录回查最后一个符合包点、地点、楼层和坐标的入口。对照 `gates` 的范围和回合表中的入口证据。折线只示意通路，不能当作个人轨迹。
4. 标定变更后，更新 [report.py](report.py) 中的 `REPORT_VERSION`，运行 `uv run pytest tests/test_positions.py`，再向新目录导出材料。按场次、回合对比前压、站位、路线和未识别项，保留原抽查版本。

## 报点和复算

[callouts.json](callouts.json) 保留六张已校准地图的稳定 ID、原始轮廓和双语名称。[display_names.json](display_names.json) 收录 12 图不同版本的点位对照和六图游戏大区。两份文件一起由项目的 `docs/facts/callout/callout.json` 和同目录的 `display.json` 生成。点位按地图和原始 ID 查找，译名不参与判定。

在 backend 目录运行 `uv run python -m analysis.compile_callouts "$ROOT/docs/facts/callout/callout.json"` 可重新提取。新增或改变的轮廓还需逐项复核 [channels.json](channels.json) 中的原始游戏地点、层高和两队出生点。这里的 min 和 max 都包含端点，空 areas 不纳入到访。用于常去点的范围和用于前压的范围独立。

以 1024 像素雷达投影匹配原始多边形。按 32 像素网格查找候选，只用未取整的坐标做水平射线判定，纵向包含上端、排除下端。排除本方出生区，核实当时楼层、通道和高度后，取面积最小的命中轮廓。面积相同时按来源先后。逐人按阵营和原始回合号去重。

## 主路线和展示

[observations.py](observations.py) 在首次触发时逐人跳过本次连续的点内帧，再按最后入口向前回溯。遇到此前入点、死亡、时间缺口或缺失记录就停止。[route_paths.py](route_paths.py) 按通道的先后、同层投影及高度核实来路。Nuke 下 K1 要看到上层外场进入楼梯、相邻帧向东下跨分层线、下层进入地下通道以及最终出口。回到上层后须再次证实下行。多人以全部触发者为分母，先核对整条走法，再核对最后入口。

`entry.route` 是最后入口。`entry.path.group` 和 `entry.path.steps` 用 `via:` 独立标识通道及具体走法，目标仍取 `entry.site`。[route_lines.py](route_lines.py) 按雷达坐标标定一级线与扩展段，一级不展示分支。跨层只在匹配楼层画相应段。示意线只用于展示，不参与推断。旧缓存无可用轨迹时只能保留可核实的入口，明细恢复后再重算。

## 只读示例

[export_example.py](export_example.py) 仅供本地维护已获准分发的示例。依次传入已解析的示例目录、本地代号对照 JSON 和 `../frontend/public/example`。对照表键为稳定身份，值为 1 到 10 的代号编号，仅保存在被忽略的本地数据目录。重新生成后检查首页、双方报告和每局详情的匿名性、一致性。不要提交对照表、用户比赛或审核记录。

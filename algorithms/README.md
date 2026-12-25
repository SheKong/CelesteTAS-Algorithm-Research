# 源码地图

目录按实验冻结版本保存。相同模块可能重复出现，以保留当轮的调度和参数，不能把共享的命中算成独立贡献。每份程序的入口是 `main.py`，不是把目录当作包导入。主机计时与重新判卷见 [replay.py](../replay.py)。

| 方向 | 入口或核心文件 | 看点 |
|---|---|---|
| 极简基线 | [delete](delete/main.py) | 单拍删除及完整后缀 |
| 过门计时 | [gate](gate/main.py) | 按实际换房事件决定补丁长度 |
| 反向接续 | [Mosaic](Mosaic/main.py) | 将后段可接续信息传回更早的门 |
| 通用局部搜索 | [R2.1](R2.1/main.py)、[S3](S3/search.py) | 变长重排、移动时刻、分段与接回 |
| 配对 | [P2](P2/wave.py)、[在线响应](../taslab/search/response.py) | 一组提速编辑搭配等时修正 |
| 权重排序 | [W1](W1/rank.py) | 固定特征的候选次序；不是大模型参数 |
| 生成模型 | [W4](W4/weft.py)、[循环指针](W4/shuttle.py) | 生成核、按键解码器和反馈；冻结参数在同目录 |
| 退火与事件联动 | [E25](E25/optimize.py)、[tandem](E25/tandem.py) | 保留过门速度历史并重新安排后续抓墙 |
| 综合调度 | [G9](G9/cuprelay.py) | 事件优先，交给按键生成器、反馈和通用策略 |
| 触发时刻 | [A4](A4/echo.py) | 出发时机改变追逐者触发，独立搜索后段 |
| 等时准备 | [A6](A6/reserve.py)、[A8](A8/reserve.py) | 保留小数位置分支，提高完整后文测试的优先级 |
| 合并程序 | [A9](A9/cuprelay.py) | 给专项分配时限，失败后用剩余时间跑 G9 |
| 连续改进 | [A10](A10/cuprelay.py) | 快速下落方案先交稿后，保留得分，用剩余预算另从母稿追求更快的解 |
| 迟到再追 | [A11](A11/ricochet.py)、[A12](A12/ricochet.py) | 以不同入射时刻弹起，测下一段真实抓墙而非只比较横速；early 版本不保留晚到 |
| 连续借速 | [A13](A13/wallchain.py)、[检查点](A13/rebase.py) | 从长授权段定位两次竖直借速，分阶段重排抓墙与落点，完整提案仍由原入口复验 |
| 暂停时钟 | [pulses](../taslab/bench/pulses.py) | 固定运动条件下预测可用时间窗，不能代替回放 |
| 实体相位 | [phase](phase/README.md) | 可直接运行的独立教学实验和 8A 单变量对照 |
| 梦境方块出口 | [Drift-solo](Drift-solo/dream.py)、[Drift-pair](Drift-pair/dream.py) | 比较单段改写和两处协同修正，实测未拉开覆盖率 |
| 收心 | [Compass](Compass/compass.py) | 保存接近目标的不同轨迹，以真实触心事件决定接尾，保留全部结算输入 |

W1 是线性排序实验的名称，和 W4 的生成模型不是同一条版本线。G9 使用早于 E25 的接续分支。A6plain 是在 A6 调度中将 `reserve.run(w,s.limit)` 设为 `reserve.run(w,s.limit,neutral=False)` 的对照，别的文件不变。

`data/results.csv` 中的每个程序都可按 `program` 列找到同名目录。没有重新分发第三方 Finder 或游戏引擎。`phase/` 是从原实验抽出的独立筛选策略，不是完整 8A 模拟器。5A 等涉及剧情的实战探索不在通用程序准入范围内。

Compass 需要将授权段的右端设在真正触心时刻，留完整后缀，不能直接使用多数历史题面。发布的是修订版，支持触心后的额外冲刺冻结，不能假设所有结算恰好 135 拍。Drift 只搜索有适用物理事件的区间；`eligible=0` 的运行没有发起实质搜索，计入全组分母。

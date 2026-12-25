# 数据与运行协议

## 数据文件

| 文件 | 用途 |
|---|---|
| [tasks.csv](tasks.csv) | 168 行题目索引：章节、位置、历史分组、母稿计时、区间、参考收益与输入摘要 |
| [recipes.jsonl](recipes.jsonl) | 逐题独立、可审计的母稿重建配方；没有完整来源脚本、获胜补丁或参考解 |
| [results.csv](results.csv) | 每一行是一个面板、一题、一个程序在一个预算截点上的累计最佳有效收益 |
| [candidates.csv](candidates.csv) | [独立排序任务](RERANK.md)的 14,880 行特征与回放标签，不含可直接提交的动作序列 |
| [checksums.json](checksums.json) | 原始 CSV、JSONL、算法和支持代码的 SHA-256，可用 `bench.py check` 查验 |

分组沿用发布时的实验角色：D001–103 中 `other` 46 张、`review` 20 张、`legacy` 37 张；N001–041 为 `open`；X001–003 为 `transfer`。此外有 `natural` 六处历史自然更新，`prospective` 三次后续更新。`fold` 不是绝对独立性承诺。相同父提交、房间、输入摘要或短段的题可能相关；`H02` 与早期 1B 题有同房重叠。并非所有题都进入每轮比赛。

Z001–012 为 A13 封版后从 5 章历史直接修订中按日期抽出的 `late` 组。要求两稿通过原计时和完整结算，排除已知来源父稿和重复身份、已研究的本轮自然位置，限制每章 3 题且组内不共房。12 题中有 10 题仍与 D/N 在同房，且技术人员可能看过历史。Z 不是随机或完全盲测样本，见[排名](../RANKINGS.md)。

## 重建

Git 题 159 道。完整历史库需包含对应的 `source.blob`，不一定存在于浅克隆。`source.commit`、`path` 是来源索引。只读 `git cat-file`，禁用网络协议和替换对象，不切换分支。

```sh
python -B bench.py verify git --git /path/to/CelesteTAS
```

Atelier 题 9 道。请从有权使用的历史归档中取出相同版本的完整主稿，按 `source.sha256` 命名为 `<sha256>.tas`，置于同一目录。`original_url` 仅记录出处，早期域名可能停用。没有档案时请记为缺源，不能用最新稿代替。

```sh
python -B bench.py verify H01 H02 --archive /path/to/archive
python -B bench.py materialize 3A-roof03 --archive /path/to/archive
```

这些配方限定为无房内命令的数字键历史子集。跳过首个 `#lvl_` 前的开场，将 `Repeat` 展开并规范化按键，按 `skip` 和 `trim` 去除两端非题面输入。依原坐标**逆序**应用 `edits`，每项 `[起始, 终止, [[长度, 按键], ...]]`。它们是给母稿制造挑战的变化，不是获胜操作。生成后严格核对 `length` 和规范化 `base` SHA-256。

母稿编辑区间 `[begin,end)` 从可控起点按零基逐拍计数，允许改变长度，外部输入保持不动。`frames` 为母稿章时，`target` 是公开分数参照，不是理论上限。**不要向选手提供配方、标签、历史目录、同题其他版本、获胜记录或整个数据目录。** 选手只接收 `case.json`、`base.tas` 和匹配的运行库。新比赛应冻结新折，出题和判卷与开发分离。

## 本地模拟

`replay.py` 使用 Linux 的 `taskset`、`/proc` 和 Python，部分程序需要 `memfd_create`。除这些系统设施外还需要与题面一致的本地运行库，下列文件不是本仓库自带：

```text
<workspace>/.local/fieldkit/runs/<desk>/
    desk/start.state
    desk/maps/...
    desk/tape.py
    desk/task.json
    sim/sim.py
    sim/celeste-sim
    sim/...                     # 同一版本的其余依赖
```

`<desk>` 是记录的历史环境标识，可用 `--desk` 指定本地等价目录。`desk/tape.py` 使用本项目的[按键编码](../taslab/fieldkit/desk/tape.py)。`sim.Sim` 须支持 `run`、`run_many`、按真实前缀建立的检查点、事件、帧、实际消耗和时间序列等接口。E25 直接调用同一引擎的 `serve` 协议。不能用只有位置的近似模拟器代替终判。

本地重跑不会自动认证运行库的等同性。`seal` 仅为原环境标识，修改目录名不会得到原环境认证。`replay.py` 比对原稿完整结算后复验每条准时输入，报告标成 `local unsealed simulation`。它不是隔离裁判，不验证实机或提交网站。新环境需另做校准，报告平台、代码版本、输入摘要及偏差。

## 选手接口

从工作区启动 `python3 -B <入口>/main.py --case <临时题目录> --seconds 30 --seed 0`，标准输出每行一个 JSON 对象，`patch` 是数字键替换段，`queries` 是可选累计查询数。每次刷新，最多 64 行，诊断写 stderr。例子是虚构输入：

```json
{"patch":"1,R\n2,R,J\n","queries":123}
```

`patch=""` 表示删掉整个授权段。合法输出需要真实输入、同一终点、无死亡、无警告、无重置、无隐式补尾；`consume_all` 为真时输入须全部消耗。按章时差计算，170000 刻度为一帧，不能把冻帧或输入长度当章时。更快的局部片段不能替代完整结算。

# CelesteTAS Algorithm Research

蔚蓝官图 TAS 优化算法的开放实验台。给定一份能跑完的母稿和一段可改输入，程序能否用更短的**整章计时**到达同一结局？欢迎提交新算法、困难样本、复跑和反例。

**168 道题的可校验配方** · [按题查数据](data/tasks.csv) · [按预算复算排名](RANKINGS.md) · [算法目录](algorithms/README.md) · [如何参与](CONTRIBUTING.md)

**无需安装游戏也能参赛：** [14,880 条实测候选](data/candidates.csv)来自 155 道题。用 `python -B rerank.py` 复现按章留出实验，或改写 `fitted()`，挑战每题前 8 个候选命中 **52 题** 的基线。[排序任务、结果与限制](data/RERANK.md)

这里研究的是按键搜索，不是游戏复刻。仓库不含地图、游戏文件、模拟器、第三方完整稿或答案库。可直接用 Python 3.10+ 查题、复算成绩并运行单元测试。要生成母稿，需要相应历史输入；要重跑物理模拟，需要另备兼容的本地环境。详见 [数据与运行协议](data/README.md)。

## 五分钟上手

```sh
python -B bench.py check
python -B bench.py list --chapter 8B
python -B bench.py rank --panel C3-natural --seconds 30
python -B rerank.py
python -B -m unittest discover -s tests -v
python -B -m unittest discover -s algorithms/phase -v
```

用已有的 [CelesteTAS 历史仓库](https://github.com/VampireFlower/CelesteTAS) 还原一道题。读取的是指定 Git 对象，不是当前 HEAD，不执行历史稿里的命令。

```sh
python -B bench.py verify D001 N018 X003 --git /path/to/CelesteTAS
python -B bench.py materialize N018 --git /path/to/CelesteTAS
```

生成 `.local/cases/N018/{case.json,base.tas}`，不会覆盖既有题目。下面一条在配置好对应 Fieldkit 运行库的 Linux 或 WSL 上使用：

```sh
python -B replay.py N018 G9 --git /path/to/CelesteTAS --workspace /path/to/workspace --cpu 0 --seconds 30
```

本地计时工具仅适用于已审查且可信的程序，不是隔离不可信代码的沙箱。`--workspace` 指向含 `.local/fieldkit/runs/` 的目录。若没有该环境，可以先从[纯 Python 的状态去重实验](algorithms/phase/README.md)或[误差配对器](taslab/search/response.py)入手。

## 研究进展

- **开卷与迁移分开看。** G9 曾在 41 道开发题全部达到参考；在隔离旧题上，S3 反而多解一道。资格和预算不同不排总榜。
- **等时准备可能决定后段生死。** 8A 的同一短尾，在原准备下死亡，在重新安排机关触发时机后整章快 1 帧。见[成对复验](algorithms/phase/pilot.json)。这是历史复现，并非超越现行稿。
- **专项解法要有通用回退。** A10 在开发集 41/41 达标。A13 能复现三次看过的上游更新，但封版后追加的 12 道自然改稿，A13、G9 都只赢了一道。这里没有开放域最优或现行纪录的主张。

所有已公开的题、标签和战绩都应当作**已知开发材料**。不要把已看过的题包装成盲测，不要把输入少一拍、局部早到或多个程序成绩取并集当成整章纪录。现行优化请重新核对 [CelesteTAS Atelier](https://celestetas-atelier.vercel.app/) 所选整稿及依赖。

## 授权与致谢

本项目自有代码、文档与原创数据整理部分采用 [MIT](LICENSE)。许可不扩展至第三方 TAS 稿件、游戏、引擎、素材或其他项目。感谢官图 TAS 社区、Atelier 维护者及 [Celeste-TAS-Finder](https://github.com/fluency753/Celeste-TAS-Finder) 的思路及对照。这里没有重新分发 Finder、个人计算账本或原始附件。

研究程序和整理工具由人类主持、AI 编程协作开发。请在复用时保留来源，并向原始 TAS 作者单独署名。

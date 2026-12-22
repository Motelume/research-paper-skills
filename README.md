# Research Paper Skills

[English guide](README.en.md) · [离线测试](tests/README.md) · [MIT 许可证](LICENSE)

Four Codex skills for scientific writing, citation checks, reproducible figures and LaTeX review. Start with `$assignment-paper-workflow`.

面向机器人、控制工程和人工智能等领域的会议与期刊论文。用一个入口串起写作、实验复核、文献、绘图和投稿前检查。每条关键结论都要能追溯到对应版本的代码、数据、运行记录、推导或文献原文。

## 先试一次

1. [下载源码](https://github.com/Motelume/research-paper-skills/archive/refs/heads/main.zip) 并解压，或运行下面的命令。

   ```sh
   git clone https://github.com/Motelume/research-paper-skills.git
   cd research-paper-skills
   ```

2. 将 [skills](skills/) **里面的四个目录**复制到同一个 [Codex 技能目录](https://learn.chatgpt.com/docs/build-skills)。用户级用 `~/.agents/skills/`，项目级用项目根目录下的 `.agents/skills/`，选一处即可。Windows 的 `~` 指用户主目录。最终路径示例为 `~/.agents/skills/assignment-paper-workflow/SKILL.md`。如果已有同名 Skill，先备份并检查版本，避免重复安装。
3. 在仓库根目录打开 Codex 新会话，输入下面的请求。示例只读，使用仓库内的合成数据。

```text
$assignment-paper-workflow
只读检查 tests/cases/flawed/。用 trials.csv 复算两种方法的平均误差，
按场景找出反例。用 tests/cases/live.json 离线核对引文年份。
指出正文有哪些结论缺乏支持，给出可以直接替换的英文结果段。
不要联网、编译或修改文件。
```

### 一句话能写到什么程度？

<img src="docs/synthetic-pairs.png" alt="合成数据，四对场景中有三对误差降低，第三对从 12 增至 13 毫米" width="475">

[四组合成数据](tests/cases/flawed/trials.csv) 中，基线与变体的平均误差分别为 12 mm 和 10 mm。第 3 组从 12 mm **升至 13 mm**。因此可以报告均值下降和这个反例，不能宣称所有场景均有改善或已在实机上验证。

> Across four synthetic scenarios, the mean terminal error was 12 mm for the baseline and 10 mm for the variant. The variant reduced the error in three scenarios but increased it from 12 to 13 mm in scenario 3.

## 日常使用

通常只需点名 `$assignment-paper-workflow`。它按任务读取配套 Skill 的说明并使用相应工具。具体调度由宿主和模型执行，四项可以各自独立使用。核心说明为中文，论文可按要求使用英文撰写。

| 入口 | 适合交给它的任务 |
| --- | --- |
| [assignment-paper-workflow](skills/assignment-paper-workflow/SKILL.md) | 整理论证与证据，复算结果，起草、改稿和跨会话恢复 |
| [assignment-paper-literature](skills/assignment-paper-literature/SKILL.md) | 检索与筛选文献，辨别版本，分别核查书目信息和原文支持度 |
| [assignment-paper-figure-generation](skills/assignment-paper-figure-generation/SKILL.md) | 从源数据绘图，核验单位、极值、灰度和实际栏宽，保留重绘脚本 |
| [assignment-paper-quality](skills/assignment-paper-quality/SKILL.md) | 模拟评审、修回核查、LaTeX 预检、页面检查和投稿要求比对 |

实际项目中，说明目标会刊、可读材料、可写文件和已确认内容即可。

```text
$assignment-paper-workflow
目标是机器人会议双盲初稿。可读 src/、logs/、data/ 和 manuscript/，
只可改 manuscript/results.tex、manuscript/discussion.tex 和本地工作记录。
方法部分已锁定。按种子复核指标，分开报告仿真和实机结果，
完成两节英文初稿后做模拟评审。遇到缺失实验，列出最小补充项，继续处理其余内容。
```

- **连续工作**。范围和证据明确时可连续完成多个章节和复核。研究方向不清、关键事实冲突、证据缺失、触及锁或需要扩大权限时，暂停受影响部分并合并提问。
- **恢复进度**。允许写入时，多阶段任务可用 [本地记录](skills/assignment-paper-workflow/references/state.md) 追踪来源、变更和下一步。续写时指定原项目并要求先恢复。用户确认、锁定与解锁均需明确指令。
- **保留判断边界**。元数据吻合不代表原文支持论点。编译成功后仍要查看成品。模拟评审要标明身份，作者负责最终的科学判断、声明和投稿。

## 独立运行脚本

在仓库根目录使用 Python 3.10+。下面的两条命令只需要标准库。同一个 CSV 传两次，因为两列数据来自同一张表。

```sh
python -I -B skills/assignment-paper-workflow/scripts/paired.py tests/cases/flawed/trials.csv tests/cases/flawed/trials.csv --key pair --x base_mm --y variant_mm --kind synthetic --unit mm
python -I -B skills/assignment-paper-literature/scripts/refs.py check tests/cases/flawed/refs.bib --cache tests/cases/live.json
```

第一条返回配对差值均值 −2 mm。第二条会发现样例中的年份错误（1990 与 1960 冲突），预期退出码为 `1`。其余工具与参数见 [paper.py 的状态示例](skills/assignment-paper-workflow/references/state.md)、[plot.py 的绘图示例](skills/assignment-paper-figure-generation/references/figures.md) 和 [texcheck.py 的编译说明](skills/assignment-paper-quality/references/preflight.md)。

**隐私与安全**。`refs.py` 默认离线。传入 `--online` 才会向 Crossref 发送查询词或 DOI，请仅使用可公开的标识和词语。模型服务的数据处理取决于使用环境。只对已审阅的可信 TeX 工程启用 `--trusted` 编译，这个参数不提供隔离。工作记录、运行日志、未公开稿件和审稿意见请留在本地。

[测试说明与复现步骤](tests/README.md) · [MIT License](LICENSE)

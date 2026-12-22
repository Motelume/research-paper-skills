# 检索、核验与比较

## 找到接近的研究

把拟论证的主张拆成对象、约束、干预、对照与结果。例如“有输入延迟的机械臂跟踪”可拆为 manipulator / robot arm、tracking、input delay / latency。先宽搜概念组合，再补别名、奠基工作、最近几年和目标会刊；记录日期、数据库、检索式、命中与实际读过的范围。零命中时去限定词、查别名或换索引。按核心贡献和可比性纳入，排除同一成果的冗余版本并保留关联。沿关键论文参考文献和被引方向查遗漏。系统综述另存可复演的查询与纳排流程，普通相关工作不用穷举。

- 发现可用 OpenAlex、Semantic Scholar、DBLP、arXiv 等。核实用原论文、出版社、DOI 注册记录、会议论文集、OpenReview 的最终状态等。核查勘误、撤稿和版本日期。预印本明确版本，不称已录用。会议扩展版与期刊版核查所用结果在哪个版本。无 DOI 时查正式目录、作者、页码、稳定链接或其他 ID。
- 先读原文的主张、实验设置和局限，再填“键 / 版本与链接 / 问题与假设 / 方法 / 数据和划分 / 基线与指标 / 结果位置 / 与本研究关系”。条件不同则并列而不排名。围绕未解释的机制、缺少的条件或不一致结论写研究空白，只主张在已核范围内成立的差异。
- 逐句核查时列“句子位置 / 键 / 书目状态 / 原文定位 / 支持度及理由 / 处理”。错误 DOI、年份或会议要回原始来源判定，未查到不等于伪造。只能看到摘要时限定为摘要明确内容。已撤稿不能当作有效支持。冲突未消除时撤回或弱化依赖句并记录缺口。

## 本地小工具

```text
python -I -B <literature>/scripts/refs.py check refs.bib
python -I -B <literature>/scripts/refs.py check public.bib --online > check-01.json
python -I -B <literature>/scripts/refs.py check refs.bib --cache check-01.json
python -I -B <literature>/scripts/refs.py search "robot tracking delay" --online --limit 5
```

需 Python 3.10+。输出写到未占用的 UTF-8 路径。只有 `--online` 查询 [Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)，check 只发 DOI，search 发给定词和条数。仅对获准公开的条目运行，搜索只返回候选。限流、断网或无记录时保留未核验状态，记时间与来源。缓存为先前 check 输出，审核来源、时间与内容，恢复只读；重要条目提交前重新核验。

支持常用花括号、引号、跨行和数字字段。每个条目另起一行。字符串宏、拼接、继承、复杂人名、TeX 重音、期刊缩写和线上/印刷年份差异可能导致漏检、需人工核对或解析停止。保守比较，metadata_match 仅表示规范化后的字段吻合。所有结果的 support 都需独立查证，未返回 notices 也不能保证无撤更。0 表示无脚本警报，1 有待查或冲突，2 未能完成。无写库、自动纠正或自动入稿功能。

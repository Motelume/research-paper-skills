# 断点、来源变更与用户锁

一次性答疑无须建档。先核实可写范围，项目只读时在聊天或另获准的位置给出交接摘要。若已有项目记录，先读当前状态、要求、适用锁和最近检查点，勿覆盖或自动迁移。兼顾旧版 `.paper-workflow/paper_status.md`、`checkpoints/` 和明确的用户指令。发现矛盾只冻结受影响内容。旧项目由用户决定是否迁移，旧锁始终有效，v2 工具不会解析旧记录。

## 建立最小记录

用绝对脚本路径、明确项目根和相对文件路径。Python 3.10+ 标准库，本地普通文件系统需支持硬链接。下面的 P 代表 `python -I -B <workflow>/scripts/paper.py --root <project>`，不是命令名。

```text
P scan data src main.tex
P init --scope "结果与讨论；只使用已给的合成数据"
P resume
P save --base 0 --note "复算 C1；C2 无实机记录" --next "核查图注和讨论"
```

scan 只列所选范围内常见文件路径和大小。init 创建独立 `.paper-workflow/v2/plan.json`，已有目录不覆盖。用 UTF-8 编辑 plan，保存前核读差异。只收录关键陈述和相关材料，不保存长对话、原始全文、密钥或隐藏推理。大型数据可监控有可靠校验和的清单，明确未重验原件。只读恢复用 resume，检查锁、变更、关联 ID、缺口与下一步，再读需要的 plan 条目和原件。中断后若有未保存修改，先比对最新 rev 的 plan；不得回写旧副本覆盖未保存工作。

```json
{
  "version": 2,
  "scope": "仅为合成测试示例",
  "venue": "虚构会刊；要求见 protocol.md",
  "watch": ["protocol.md"],
  "claims": [
    {
      "id": "C1", "text": "合成场景变体均值为 10 mm",
      "kind": "synthetic", "status": "verified",
      "sources": {"trials.csv": "pair 1-4 / variant_mm", "summary.json": "mean_variant"},
      "targets": {"main.tex": "Results，均值句"},
      "basis": "逐行复算，按场景等权；未验证实机",
      "links": [{"record": "summary.json", "keys": ["variant", "sha256"], "file": "trials.csv"}],
      "checks": [{"result": "summary.json", "keys": ["mean_variant"], "places": 1, "target": "main.tex", "pattern": "Variant mean: {value} mm"}]
    },
    {
      "id": "C2", "text": "实机表现未知",
      "kind": "hardware", "status": "gap", "sources": {}, "targets": {},
      "need": "同条件设备记录；不能写入实机结果"
    }
  ]
}
```

- kind 取 hardware、observational、simulation、synthetic、theory、literature、implementation、plan。status 取 verified、derived、hypothesis、pending、gap、conflict。前两项要求有依据和来源，后四项填 need。仅提出假设时标出假设，不能当结果。证据用途由作者/审查者据实判断，脚本不自动升级等级。
- sources 和 targets 用“相对路径 → 精确定位”映射。关键实现、配置、日志、来源、图与正文要与相应陈述关联。watch 仅放其他全局文件，变更时另外查全局影响。checks 可选，从结果 JSON 按 keys 取值，以指定小数位、十进制半偶舍入填入唯一的文本片段。文件内容、定位、指标口径、符号、正文上下文需另查。可用相同结构分别校验摘要、表、图注和配置参数。
- 可选 links 连接输入与结果。上例比对 paired.py 的输入摘要和实际 CSV，能发现“数据已换、汇总仍旧”。绘图清单可对 input_sha256、pdf_sha256 和 script_sha256 做同样检查。若另指定 `"file_keys":["controller","gain"]`，则比较两份 JSON 的给定字段，适用于核对配置和运行记录。涉及的文件需在同一陈述的来源或目标中。这里要求严格一致，容差和单位换算需另行复算。
- save 用 resume 给出的 revision 作 `--base`。后续有变动须核实影响，必要时降级陈述、重算图表，再加 `--reviewed "变化与复验依据"`。若数字不符、输入缺失、锁漂移，先处理冲突；丢失材料转为缺口时保留原记录和缺项路径说明。不能为了保存删除约束。退出 0 为操作完成，1 为恢复发现变化或错误，2 为执行失败。pending 即使返回 0 也须处理，不代表论文可交付。

## 用户确认与锁

准确记录用户授权的版本、范围和时间。确认方向可写入 scope 和变更记录；需要锁定时将已确认的范围说明保存为独立文件并锁定。只有用户明确要求才运行以下命令。不要推断“继续”代表解锁。用户确认过的结构包括标题、职责、顺序与范围，内容还包括语义、数字、公式和论证。默认保持内容锁定区域逐字不动。

```text
P lock --base 1 --id L1 --mode content --file methods.tex --user-ref "用户消息时间及确认原意" --note "记录确认" --next "写讨论"
P unlock --base 2 --id L1 --user-ref "用户消息时间及解锁范围" --note "保留原检查点" --next "修订方法"
```

可用 `--begin "唯一开始标记" --end "唯一结束标记"` 限定已有区间，含两端。structure 仅检查单行常见标题与包含指令，不理解范围、子文件内部和宏。复杂结构用独立大纲或分文件内容锁并人工核对。锁只检测变更，不是权限系统。出现漂移先保全现场，禁止擅自重置、重锁或解锁。

每次有效交接写一个含 plan、指纹、锁、变化依据与下一步的全量小快照，编号只增。用同目录临时文件和排他硬链接发布，避免同号覆盖。单人编辑 plan，保存后再 resume。历史摘要链可发现常见损坏或中间缺页，不能防止末尾截断、恶意重写或计划文件并发编辑。保留外部备份，发现损坏时比对最近交接编号并从可信副本恢复。

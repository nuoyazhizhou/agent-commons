---
name: paper-writing-craft
description: "Method pack for thesis writing: topic framing with feasibility scoring and literature-availability verification, reproducible search strategies and PRISMA-based review matrices, argument-chain construction with claim-evidence-warrant-rebuttal-qualifier structure, citation discipline, and a draft linter that clears a manuscript before handing it to integrity audit. Used by the paper-writing-architect expert (Lexi)."
---

# 论文写作工艺包（paper-writing-craft）

配套专家：**立言（paper-writing-architect）**，负责写作侧；下游专家：**维真（paper-integrity-auditor）**，负责核查侧。本工艺包只解决「怎么写得成立」，不解决「怎么查得真实」——后者归维真。

## 目录结构

| 文件 | 作用 | 何时读 |
|---|---|---|
| `references/topic-selection.md` | 选题框架、四维可行性打分、可获性验证门槛 | Step 1 选题 |
| `references/search-review.md` | 检索式构造、选库、PRISMA、综述矩阵、四种综述组织法 | Step 2 综述 |
| `references/argument-chain.md` | 五段式论证、主链支链、最弱环、谬误清单 | Step 3 论证 |
| `references/citation-discipline.md` | 引用纪律、GB/T 7714 要点、常见错误 | Step 5 锚点化 |
| `references/handoff-audit.md` | 与维真的接口：送核查清单、交接话术、纠偏回流 | Step 6 送核查 |
| `templates/topic-brief.md` | 选题说明书 | Step 1 交付 |
| `templates/literature-matrix.md` | 综述矩阵 | Step 2 交付 |
| `templates/outline.md` | 章节大纲 | Step 4 交付 |
| `templates/handoff-checklist.md` | 送核查清单 | Step 6 交付 |
| `scripts/draft_lint.py` | 交稿自清门禁（零依赖） | Step 6 执行 |

## 硬规则（写作侧六条，违反即返工）

1. **可获性先行**：选题定稿前必须真实跑一遍检索式；可读全文量不达标即判不可行，不得带病推进。
2. **不凭记忆写元数据**：DOI、卷、期、页码、年份一律以检索结果为准；查不到写「待补」，禁止臆造。
3. **一手优先**：能用原始文献就不用综述；确需二手引注必须写「（转引自 X, 年份）」并说明原因。
4. **论断必挂锚点**：每一条事实性、因果性断言后面必须有 `E-xx` 编号与对应 `R-xx` 引用；没有出处的断言不许进稿。
5. **按授权起草**：可以按用户要求写完整稿，但不得虚构事实、数据、引文或作者研究；证据不足明确标注。
6. **不做事实终判**：数据/政策/法条/标准类断言标注「待核查 + 候选信源」，交维真核验。

## 标准流程对照

| 阶段 | 输入 | 产出 | 自清动作 |
|---|---|---|---|
| 选题 | 模糊方向 | 选题说明书 + 3—5 个备选 + 可获性记录 | 可读文献量是否达标 |
| 检索 | 确定选题 | 检索式 + 检索记录表 + PRISMA 筛选数据 | 检索式是否可复现 |
| 综述 | 纳入文献 | 综述矩阵 + 叙述性综述 + 研究空白判定 | 是否写成流水账 |
| 论证 | 研究问题 | 论证链表 + 最弱环与补强方案 | 是否每条主张都有证据 |
| 骨架 | 论证链 | 章节大纲（每节四要素） | 覆盖是否完整 |
| 交稿 | 初稿 | 稿件 + 送核查清单 | `draft_lint.py` 退出码 0 |

## 交稿自清

```bash
python scripts/draft_lint.py <稿件.md>            # 默认按硕博论文检查
python scripts/draft_lint.py <稿件.md> --type course  # 课程论文
python scripts/draft_lint.py <稿件.md> --json         # 机器可读输出
```

退出码：`0` 通过（可送核查）｜`2` 存在致命项（禁止送核查，先销账）。

## 与维真的接力

稿件自清通过后，用 `templates/handoff-checklist.md` 生成送核查清单，交给维真做全检；维真退回的问题按编号回流，由立言逐条改写，应逐条核验；有依据时可解释、降级、撤回或改判，并保留原意见与依据。接口细节见 `references/handoff-audit.md`。

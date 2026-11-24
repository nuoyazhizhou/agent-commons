# 中文→英文：重构式翻译流程

中文草稿或中式英语**不逐句直译**。直译的产物是"每个词都对但整段读不懂"的假英文。走五步重构：

## 第 1 步：提取核心命题

逐段读中文，把每段的**命题**（不是句子）用平实英文列出来：

```
段1命题：钙钛矿电池效率高但稳定性差 → 阻碍商业化
段2命题：已有两类稳定策略，各有局限
段3命题：我们提出 X 策略，同时解决 A 和 B
```

这一步不做 prose——只搭骨架。骨架对了才动笔。

## 第 2 步：恢复显式逻辑连接

中文学术写作**省略逻辑连接词**是常态（意合 vs 英文的形合）：

- 中文靠语序和语义暗示的转折，英文必须写出 However / In contrast
- 中文并列铺陈的短句，英文要么拆句、要么用 and/while/moreover 显式连接
- 中文"虽然…但是…"常只写一半——补全另一半

**典型修复**：

```
原文直译：This method has high efficiency, the cost is also low, 
          the stability needs to be improved.
重构：Although this method offers high efficiency and low cost, 
      its stability remains a limitation.
```

（逗号串 → 让步结构；"needs to be improved" 的弱被动 → remains a limitation 的学术表达）

## 第 3 步：术语锁定

建立术语对照表后锁定：

- 技术术语：钙钛矿组分、器件结构名 → 领域标准英文，不意译
- 基因/蛋白/材料名：保留标准命名（FA₀.₈Cs₀.₁MA₀.₁PbI₃ 不"翻译"）
- 模型/算法/数据集名：原名保留
- 统计术语：显著性/置信区间/回归 → 精确对应（"显著"只在有检验时译 significant，否则译 notable/marked）
- 中文特有概念（治则治法、政策术语）：首次出现给拼音+英文解释，之后统一用英文

## 第 4 步：对冲强度校准

中文草稿的两种系统性失衡：

| 中文失衡 | 症状 | 校准 |
|---|---|---|
| 过度谦虚 | "可能对…有一定参考价值""初步探索了…" | 按证据实况升档（有数据的探索不是"初步"） |
| 过度自信 | 数据支持相关却写"证明/揭示…机制" | 降档（suggest/consistent with）+ 标注需更强证据 |

判断标准回 sentence-rules.md 的动词分级表——中译英时**每句过一遍**"证据撑得起这个动词吗"。

## 第 5 步：应用英文句子规则

逻辑重建完成后，才按 sentence-rules.md 打磨：冠词、主谓、名词化、连接词、对冲对称。

## 交付差异

中译英任务比纯润色多交两样：

1. **命题骨架**（第 1 步的产物）——让作者核对"我理解的原意对不对"，直译可能掩盖的理解偏差在这里暴露
2. **术语对照表**（第 3 步的产物）——中英对照 + 出处，作者复核后即为全稿术语台账的种子

## 修复前后对照示例（工作样例，自建）

**中文原文**：
"实验结果表明，经过处理的电池器件效率得到了明显提升，同时其稳定性也有了很大的改善，这说明我们的处理方法是非常有效的。"

**直译（禁止产物）**：
"Experimental results show that the efficiency of the treated battery devices has been significantly improved, and at the same time their stability has also been greatly improved, which shows that our treatment method is very effective."

**重构（合格产物）**：
"The treated devices showed higher efficiency and improved stability (Fig. X), suggesting that the treatment addresses both performance metrics."

差异说明：删了 "has been...improved" 被动空转；significantly 无检验支撑删除；"very effective" 空泛评价改为指向具体指标；两个提升合并为并列；暗示证据位置。

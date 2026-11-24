# 检索式构建与 MeSH 策略

把"一个研究想法"变成"一条能被数据库精确执行的检索式"。

## 通用组式流程

1. **拆概念**：从研究问题里抽出 2–4 个核心概念。例："深度学习预测蛋白质结构"→ {深度学习} {蛋白质结构} {预测}。
2. **配同义词**：每个概念列出同义词、缩写、全称、英美拼写、上位/下位词。例：深度学习 → (deep learning OR "neural network*" OR CNN OR transformer)。
3. **概念内用 OR、概念间用 AND**：`(概念A OR 同义A1 OR 同义A2) AND (概念B OR 同义B1)`。
4. **加字段限定提精度**：题名/摘要 `[Title/Abstract]`、MeSH `[MeSH Terms]`、期刊 `[Journal]`。
5. **试跑再调**：命中 >500 → 加限定词/过滤年份类型；命中 <10 → 去字段限定、扩同义词、用更上位概念。

## PubMed / MeSH 专项

生物医学强烈建议先做 MeSH 映射，因为自由词会漏掉规范标引入库的文献。

1. 用 MeSH 词表查每个概念的规范主题词：
   `GET https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=mesh&term=<中文或英文主题词>&retmode=json`
2. 看词表层级：上位(broader)、下位(narrower)、同义(entry terms)。决定是否用"explodes"（含下位词）。
3. 组装 PubMed 式，主题词加 `[MeSH Terms]`、自由词加 `[Title/Abstract]`：
   `("Neoplasms"[MeSH Terms] OR cancer[Title/Abstract]) AND (immunotherapy[Title/Abstract])`
4. 执行取 PMID：
   `.../esearch.fcgi?db=pubmed&term=<上面的式子>&retmode=json&retmax=<n>`

## 领域模板（改词即用）

- **临床问题 PICO**：`(Patient/Population[MeSH]) AND (Intervention[Title/Abstract]) AND (Comparison...) AND (Outcome...)`，再 `AND (review[Publication Type] OR randomized controlled trial[Title])`。
- **系统综述（要查全）**：主题词 + 自由词 + 拼写变体全上，多库（PubMed + OpenAlex + arXiv/CrossRef）分别跑再合并去重。
- **追最新**：在式后加 `AND (2024:2026[dp])`（PubMed 日期字段）或按年份过滤。

## 输出

给用户时包含：① 拆分后的概念与同义词表；② 最终可粘贴的检索式；③ 在哪个库、命中多少；④ 如果结果不理想，下一步放宽/收紧建议。

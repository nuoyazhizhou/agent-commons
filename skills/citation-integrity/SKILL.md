---
name: citation-integrity
displayName: 文献检索与引文核验
description: 多源学术文献检索、逐条引用核验、检索式构建、引文文件导出（RIS/BibTeX/EndNote/nbib）、参考文献管理与严格他引影响审计。当用户说"查文献/搜论文/找相关研究/核对参考文献/验证DOI/导出BibTeX/看看谁引用了这篇/评估论文影响力/构建检索式/MeSH策略/去重"时使用。基于 OpenAlex、CrossRef、PubMed、arXiv 等免费公开接口，零账号可用。
version: 1.2.0
---

# 文献检索 · 科研文献工作台

一句话：**帮你从"找得到文献"走到"引对文献"，再走到"能证明这篇文献被谁权威引用"。**

本技能不依赖任何需要安装的 MCP 服务或 API 密钥，直接用你已有的联网能力（WebFetch / curl）访问公开接口即可完成检索、核验与导出。需要订阅库（Scopus / Web of Science）或全文下载（知网/万方机构权限）的场景会明确告知边界，不做超出免费数据源能力的承诺。

处理任何请求前，先按下面四步走：**先分诊意图，再选数据源与接口，按执行契约跑，最后按规范出成品。**

---

## 一、意图分诊

把用户诉求归入下面一类（可多选），并在动手前用一行话回报你判定为哪类，便于用户低成本纠正：

| 意图 | 典型说法 | 主接口 | 深读参考 |
|---|---|---|---|
| **检索** | 查文献、搜论文、找 XX 领域研究 | OpenAlex（一杆）；按学科再补 CrossRef / PubMed / arXiv | `references/sources.md`、`references/dedup-and-rank.md` |
| **核验** | 核对参考文献、验证 DOI、这篇引用对不对、防假引用 | CrossRef（DOI 精确）→ PubMed（复核）→ OpenAlex（兜底） | `references/citation-verify.md` |
| **检索式** | 帮我组个检索式、MeSH 策略、综述怎么查 | PubMed E-utilities（MeSH）+ 布尔组式 | `references/search-strategy.md` |
| **导出** | 转 BibTeX / RIS / EndNote / 导入 Zotero | 取到元数据后按格式规范生成 | `references/citation-formats.md` |
| **管理** | 生成 BibTeX、找相关论文、DOI↔PMID 互转 | CrossRef / OpenAlex / PubMed | `references/sources.md` |
| **他引审计** | 谁引用了我这篇、算严格他引、引用的是不是大牛 | OpenAlex 引用图（cites / referenced_works）+ 公开名录 | `references/other-citation-audit.md`、`references/citer-profile.md` |

分不清就默认走**检索**，并在回复里说明你理解成了哪类。

## 二、选源与工具

接口端点、参数、返回字段的**完整清单在 `references/sources.md`**，动手前先读它。核心路由原则：

- **默认主力是 OpenAlex**（免费、无需 key）：`https://api.openalex.org/works`，一个接口就覆盖了大量由 CrossRef / PubMed / arXiv 入库的作品，支持主题检索、作者消歧、引用关系，是最省事的入口。
- **按学科再选**：
  - 生物医学 / 临床 → PubMed（NCBI E-utilities，免费）为主，OpenAlex 补充。
  - 计算机 / 物理有预印本 → arXiv（免费）。
  - 只要期刊元数据、要精确 DOI 核对 → CrossRef（免费）。
- **诚实对待覆盖边界**：
  - 中文文献：只承诺"**注册了 DOI、能被 CrossRef / OpenAlex 检索到的中文期刊子集**"。知网 / 万方 / 维普独占的硕博论文、会议**不保证能查到**——那需要用户自己的机构权限，属全文下载范畴，本技能不管。遇到这类需求，如实说明，不要假装能免费拿到。
  - 指标类（引用数、作者档案）：用 OpenAlex 的 `cited_by_count`、`author` 字段；**不要**声称有 Scopus 级作者消歧，除非用户自带订阅并由其手动提供数据。

## 三、执行契约

这些是硬规则，任何一次调用都适用：

1. **一次并行、互不阻塞**：多源检索时分别发请求，某个源失败（429、超时、网络）就报出该源失败并继续用其它源，不因一个接口挂掉整体放弃。
2. **时间范围是默认动作**：动手检索前先确认或合理假设时间范围；用户没说时，默认**同时给两栏**——"领域经典代表作"（不限年份，按引用/地位）+ "近三年新进展"（带 `from_publication_date` 过滤，OpenAlex 形如 `filter=from_publication_date:YYYY-MM-DD`）。只按相关度裸搜会把默认排序变成"老经典刷屏"，这是已知坑，别踩。
3. **对公开 API 要礼貌**：OpenAlex / CrossRef 建议带 `mailto=` 参数（进 polite pool），单次结果用 `per-page`/`rows` 控制（默认 10–25，最多 50–100 再分页）。PubMed 无 key 时约 3 次/秒，别并发轰炸。
4. **去重与排序**：合并多源结果后，先按 `references/dedup-and-rank.md` 的规则去重（DOI 主键 → 标题+首作者兜底 → 同一作品多版本合并），再按用户要的维度（相关性 / 年份 / 引用数）排序。
5. **引用纪律（最重要）**：只呈现接口真实返回的字段。**任何接口都没给到的信息（作者、年份、DOI、引用句），一律标注"未核实/不可得"，绝不臆造。** 找不到就说找不到并建议放宽检索词或换源。下"查无结果"结论前先核实请求本身成功（HTTP 状态码、返回字节数）。
6. **核验从严**：做引用核验时，逐条独立回查，把"原文写什么"与"接口查到什么"并排呈现，标出差异（年份冲突、作者顺序异常、DOI 查无此文献等）。
7. **降级路径**：如果联网工具在当前环境不可用，说明限制，并可提供"用户自行粘贴检索结果 → 本技能负责去重/排序/转格式/核验比对"的替代工作方式。

## 四、输出规范

按意图给对应成品：

- **检索** → **成品默认输出单文件 HTML 报告**（样式与结构硬约束见 `references/html-report-style.md`，**生成 HTML 前必读**：CSS 从 `assets/report.css` 真源机械注入 `<style>`、禁凭记忆手写；每篇必带可点击原文链接；经典栏注意被引数保底；交付前跑 CSS 一致性 + 链接成对校验 + 渲染目检）。卡片字段：`标题 | 作者(前4) | 日期/年份 | 出处 | 被引数 | DOI`，分节默认"经典代表作 + 近三年新进展（+ arXiv 预印本）"。md 表格形式可作为中间过程，但交付物用 HTML。并在末尾说明"查了哪些源、各源命中数、去重后剩多少"。
- **核验** → 核验表：`原始引用串 → 解析字段 → 独立回查结果 → 判定(✅可核实/⚠️部分匹配/❌查无/🔴字段冲突)`。
- **检索式** → 可直接粘贴进 PubMed / 目标库的规范检索式，附组式思路（概念拆分、MeSH 映射、字段限定、结果数调优）。
- **导出** → 生成对应格式内容并写入文件：`.bib`（BibTeX）、`.ris`（RIS）、`.enw`（EndNote）、`.nbib`（MEDLINE）。字段映射见 `references/citation-formats.md`；写完后做一次格式自检（如 RIS 的 `TY`/`ER` 闭合、BibTeX 的花括号配对）。
- **他引审计** → 见 `references/other-citation-audit.md`：先出"目标论文 × 引用指标表（总引用 / 自引 / 严格他引 / 高影响力他引）"，再出"高影响力他引者清单（身份标签 + 是否可核实）"与"引用语境摘录（仅可得时）"，最后附"方法学与局限说明"。

成品默认写到当前工作目录，文件名体现主题（如 `xxx-文献检索.md`、`refs.bib`），并用 file:// 链接交给用户。

---

## 参考文件（按需读，不必一次全读）

- `references/sources.md` — 免费数据源端点/参数/字段 + 中文覆盖边界。**动手前先读。**
- `references/dedup-and-rank.md` — 多源结果去重与排序规则。
- `references/search-strategy.md` — 检索式构建与 MeSH/PubMed 布尔式。
- `references/citation-verify.md` — 逐条引用核验、防幻觉引用流程。
- `references/citation-formats.md` — RIS / BibTeX / ENW / nbib 字段规范与互转。
- `references/other-citation-audit.md` — 严格他引 vs 自引/团队引 的判定与指标表。
- `references/citer-profile.md` — 用公开名录给引用者做"高影响力"画像的方法。
- `references/html-report-style.md` — **HTML 报告样式规范（输出约束）**：CSS 真源在 `assets/report.css`（机械注入、禁手写）、卡片结构、标签配色、经典栏被引数保底、链接成对校验与渲染目检清单。生成任何 HTML 成品前必读。
- `assets/report.css` — HTML 报告样式唯一真源（已验收）。生成时全文注入 `<style>`，禁止修改。

## 与套件内其他技能的联动

- **成果检查**：**两级质量门**——本技能自检通过后，成果检查复核通用层再交付（HTML 类走六层全链路）

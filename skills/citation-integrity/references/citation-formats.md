# 引文格式规范与互转（RIS / BibTeX / ENW / nbib）

拿到规范化的文献字段后，按目标格式生成文本并写入文件。字段来源用 `sources.md` 的接口，**格式定义是公开标准，以下为重新整理的字段映射**。

## 通用中间字段
先对每条文献统一抽成：`作者列表 / 年份 / 标题 / 期刊或出处 / 卷 / 期 / 起止页 / DOI / PMID / 文献类型 / 摘要 / 关键词 / 出版方`。再由它渲染各目标格式。

## RIS（EndNote / Zotero 通用导入）
两字符标签，行尾换行，`TY`(类型)开头、`ER`(空)结尾。

```
TY  - JOUR
AU  - 张三
AU  - Li, Si
TI  - 论文标题
T2  - 期刊名
PY  - 2024
VL  - 12
IS  - 3
SP  - 101
EP  - 118
DO  - 10.xxxx/yyy
AB  - 摘要……
ER  -
```
常见 `TY`：`JOUR` 期刊、`CONF` 会议、`BOOK` 书、`RPRT` 报告、`THES` 学位论文、`JOURNAL ARTICLE`(MEDLINE 风格)。

## BibTeX
条目类型 + 引用键 + 字段，注意 `{}` 配对、作者用 ` and ` 连接。

```bibtex
@article{zhang2024title,
  title   = {论文标题},
  author  = {张三 and Li, Si},
  journal = {期刊名},
  year    = {2024},
  volume  = {12},
  number  = {3},
  pages   = {101--118},
  doi     = {10.xxxx/yyy}
}
```
常见类型：`@article` `@inproceedings` `@book` `@phdthesis` `@techreport` `@misc`(预印本可用 `@misc` + `eprint`/`archivePrefix=arXiv`)。

## ENW（EndNote tagged）
`%` 双字符标签，无 `ER`：

```
%0 Journal Article
%A 张三
%A Li, Si
%T 论文标题
%J 期刊名
%D 2024
%V 12
%P 101-118
%R 10.xxxx/yyy
%X 摘要……
```

## nbib（MEDLINE / PubMed 原生）
PubMed 端点可直接返回 nbib（`rettype=nbib`），一般**下载即可**、不必手搓。人工生成时用 `PMID - xxxx` 起头、`TI`/`AU`/`FAU`/`JP`/`DP`/`AB` 等标签、记录间空行分隔。

## 转格式纪律
- 一条源记录 → 输出里必须仍是一条，作者不得丢、DOI 不得被"修正"成猜的。
- 特殊字符：RIS/ENW 基本纯文本可留原样；BibTeX 里 `& % $ # _ { } ~ ^ \` 需转义、`--` 表示页码范围。
- 生成后**自检**：RIS 每条有 `TY` 且有 `ER`；BibTeX 每条 `@type{key,` 且花括号闭合；字段值与中间字段一致。
- 用户没指定格式时，默认给 `.bib` 和 `.ris` 两种，并说明用途（.bib→LaTeX，.ris→Zotero/EndNote）。

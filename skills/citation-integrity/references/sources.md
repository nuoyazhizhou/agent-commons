# 数据源与接口（免费公开为主）

本技能默认只用**无需账号、无需 API key** 的公开接口。联网方式：直接用 WebFetch，或在有终端能力时用 `curl`。以下端点与参数均为各服务公开文档所述的**事实信息**。

## OpenAlex —— 默认主力

覆盖最广、最省事的一杆检索入口。免费、无需 key，强烈建议带 `mailto` 进礼貌队列。

- 检索：`GET https://api.openalex.org/works?search=<关键词>&per-page=<n>&mailto=<邮箱>`
- 精确定位：`?filter=doi:10.xxxx/yyy` 或 `?filter=title.search:...`
- 按作者：`?filter=raw_author_name.search:<姓名>`，作者档案在 `/authors`
- 引用关系（本技能做他引审计的核心）：
  - 查"哪些作品引用了目标"：`GET https://api.openalex.org/works?filter=cites:W<目标ID>`
  - 查"目标引用了哪些"：作品的 `referenced_works` 字段
  - 被引总数：作品字段 `cited_by_count`
- 有用字段：`display_name`(标题)、`authorships[].author.display_name`、`authorships[].author.id`(ORCID 常在此)、`authorships[].institution.display_name`、`publication_year`、`doi`、`ids`、`primary_location`(出处)、`cited_by_count`、`open_access`(是否 OA、PDF 链接)。

把 DOI 换成 OpenAlex 的 Work ID：`GET https://api.openalex.org/works/https://doi.org/<DOI>`。

## CrossRef —— 期刊元数据与 DOI 权威核对

免费、无需 key，建议带 `mailto`。

- 检索：`GET https://api.crossref.org/works?query=<关键词>&rows=<n>&mailto=<邮箱>`
- 按 DOI 精确取：`GET https://api.crossref.org/works/<DOI>`
- 生成规范引用串（内容协商）：`GET https://api.crossref.org/works/<DOI>/transform/text/x-bibliography?style=apa`（style 可换 `modern-language-association`、`chicago-note-bibliography` 等）
- 注册机构：中国大陆不少中文期刊通过"中文DOI / ISTIC"把 DOI 注册进 CrossRef，因此这里能查到**一部分**中文期刊元数据（仅元数据，无全文）。

## PubMed / NCBI E-utilities —— 生物医学与 MeSH

免费；无 key 时约 3 请求/秒（可选去 NCBI 免费申请 key 提到 10/秒，非必需）。

- 检索取 ID：`GET https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term=<检索式>&retmode=json&retmax=<n>`
- 取摘要(MEDLINE 原文)：`.../efetch.fcgi?db=pubmed&id=<PMID>&rettype=abstract&retmode=text`
- 取结构化摘要：`.../efetch.fcgi?db=pubmed&id=<PMID>&rettype=xml`
- 概要字段：`.../esummary.fcgi?db=pubmed&id=<PMID>&retmode=json`
- 相关文章：`.../elink.fcgi?dbfrom=pubmed&db=pubmed&id=<PMID>&linkname=pubmed_pubmed&retmode=json`
- MeSH 词表：`.../esearch.fcgi?db=mesh&term=<主题词>&retmode=json`（再用 efetch 看层级树）
- ID 互转（DOI↔PMID↔PMCID）：`.../elink.fcgi?dbfrom=pubmed&db=pmc&id=<PMID>`，或用 DOI 直接 `https://www.ncbi.nlm.nih.gov/pmc/utils/ctxr?format=json&ids=<DOI>`。

## arXiv —— 预印本（CS/物理/数学等）

免费、无需 key。两次请求建议间隔 ≥3 秒。

- **必须用 `https://`**：`GET https://export.arxiv.org/api/query?search_query=all:<关键词>&start=0&max_results=<n>`（裸 http 会被 301 重定向；curl 不加 `-L` 会拿到 0 字节而误判"查无结果"）
- `search_query` 支持 `ti:`、`au:`、`abs:`、`cat:` 等字段前缀。返回 Atom XML。
- **返空自查**：下"查无结果"结论前，先核实请求本身成功（看 HTTP 状态码与返回字节数；0 字节多半是重定向/网络问题，不是真没结果）。

## 覆盖边界（必须对用户诚实）

| 场景 | 能不能做 | 说明 |
|---|---|---|
| 英文期刊 / 会议 / 预印本检索 | ✅ | OpenAlex + CrossRef 基本覆盖 |
| 生物医学 / 临床 | ✅ | PubMed + OpenAlex |
| 中文期刊（注册了 DOI 的） | ⚠️ 部分 | 只能查到进了 CrossRef/OpenAlex 的那部分元数据 |
| 知网 / 万方 / 维普 独占（硕博论文、会议、部分中文核心） | ❌ 不在范围 | 无官方免费 API；需用户机构权限走全文下载，属另一类能力 |
| Scopus / Web of Science 权威指标 | ❌ 不承诺 | 需订阅；本技能用 OpenAlex 的 `cited_by_count` 等做**替代近似**，并注明口径差异 |
| Google Scholar / Semantic Scholar | ⚠️ 可选 | 非官方、结果不稳定；仅在前几源不足时作补充，且需提示用户 |

> 原则：**免费源能给多少给多少，给不了的如实说，绝不编造字段或冒充订阅库结果。**

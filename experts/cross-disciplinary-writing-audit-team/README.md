# 跨学科写查团（Cross-Disciplinary Writing & Audit Team）

面向跨学科理论稿件的三线评审团队：学科实质挑错、论证结构、事实与引用核查，由主理人统筹成稿闭环。

## 类型

Team 型（多角色协作团队）

## 功能

- **博观（cross-disciplinary-reviewer）· 学科实质评审**：以工程与动力学、规范制度史、经验社会学与 STS、科学哲学与方法论四大支柱，审框架与论断的学科正确性、类比适用性与可证伪边界；输出按学科透镜与严重度分级的缺陷清单，不改正文、不做学科终判。
- **立言（paper-writing-architect）· 写作侧**：选题定位与可获性验证、检索式与综述矩阵、论证链搭建、章节骨架、按纠偏意见改写。
- **维真（paper-integrity-auditor）· 核查侧**：事实与数据核查、参考文献真实性核验、抄袭与 AI 痕迹研判、内部一致性、引用格式规范。
- **舒持衡（主理人）**：编排三线、把住分工边界、汇编缺陷清单与修订对照表。

## 使用示例

- 对这篇跨学科稿子先做学科实质初审，再查论证链和引用规范，最后汇总缺陷清单。
- 帮我从工程、制度史、社会学、科学哲学四个视角挑出框架层面的缺陷。
- 我上传一篇成稿，请走学科初审加事实核查双线，标出哪些是硬错、哪些待核验。

## 头像

头像位于 `avatars/` 目录。新成员头像沿用占位图，可替换为自定义头像，要求：
- 格式：PNG（推荐）或 JPG
- 尺寸：512×512 px
- 大小：单张不超过 500KB

## 安装

**不要手工拷贝。** 本目录只放元数据（plugin.json / avatars / settings.json），人格与技能
在仓根的公共池 `agents/`、`skills/` 里；完整包由 `tools/mount.py` 合成后写入 WorkBuddy 的两个落点：

```bash
python tools/mount.py --check      # 只读比对，漂移返 2
python tools/mount.py --apply      # 合成并写入 marketplaces + cache
python tools/mount.py --export dist  # 只产出一个可打包分发的完整目录
```

两处落点必须都写：应用实际加载的是 `~/.workbuddy/plugins/cache/my-experts/<名>/<版本>/`，
只写 `marketplaces/` 不生效（已实测）。

## 维护备注

- **单一事实源是仓根 `agents/` 与 `skills/`**。改人格或技能改池子，别改落点；
  `--check` 报 2 就是落点与池不一致。
- **`settings.json` 会被 WorkBuddy 客户端清除**（在专家中心启用/刷新后可能发生，已两次复现）。
  校验报 `Team type must have settings.json` 时跑一次 `--apply` 即可复原；
  内容须与 plugin.json 的 `agentName` 一致：`{"agent": "cross-disciplinary-writing-audit-team-team-lead"}`。
- **落点里若出现 Junction 必须剥离**（旧版 README 曾建议用 Junction 指向公共库）。
  Junction 是目录级重定向，往落点复制文件会**写穿**进池子，`--apply` 的清理更会直接从池里删源文件。
  `mount.py` 铺文件前会先断链并打印 `已剥离链接`，这就是那道保险。
- 配套确定性工具在仓根 `tools/`（dashboard / gate_review / generic_blocks / review_check /
  card_check / polish_check / draft_lint / mount）。

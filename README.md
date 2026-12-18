# Agent Commons（跨 Agent 公共技能与闭环治理中枢）

> **一次沉淀，多端共用**：面向 Antigravity、千问办公（QwenWork）、WorkBuddy / CodeBuddy 及主流 AI Coding 工具的通用专家、技能（Skills）与闭环台账引擎。

---

## 一、 系统架构

```
                     https://github.com/nuoyazhizhou/agent-commons (单一事实真相源 SSOT)
                     ├── agents/                # 跨平台专家角色定义 (博观, 维真, 立言, 舒持衡)
                     ├── skills/                # 标准化技能库 (符合 SKILL.md 规范)
                     │   ├── chapter-review-protocol/   # 逐章评审与缺陷台账规程
                     │   ├── simulated-peer-review/     # 模拟同行审稿 (格式审 + 互盲三审 + 意见契约)
                     │   ├── citation-integrity/        # 文献检索与引文真实性 (他引画像)
                     │   ├── paper-integrity-audit/     # 论文规范与完整性审计
                     │   ├── paper-writing-craft/       # 论证链搭建与写作手艺
                     │   ├── academic-polish/           # 诊断先行的学术润色
                     │   └── scientific-humanization/   # 去 AI 感与人本化学术表达
                     ├── experts/               # 专家包元数据 (完整包由 tools/mount.py 合成)
                     │   └── cross-disciplinary-writing-audit-team/
                     │       ├── .codebuddy-plugin/plugin.json   # 声明用池里哪几个人格/技能
                     │       ├── avatars/                       # 头像（含 team.png）
                     │       ├── settings.json                  # team 型必需：{"agent": "<lead>"}
                     │       └── README.md
                     └── tools/                 # 自动化确定性质检与看板引擎
                         ├── dashboard.py               # 台账解析器与静态快照看板 (零外部依赖)
                         ├── gate_review.py             # 修订前预检与修订后声明检查
                         ├── generic_blocks.py          # 通用长文分块读写（任意 BEGIN/END 前缀 + SHA-256 锁定 + 写锁 + 备份）
                         ├── review_check.py            # 审稿意见契约门禁
                         ├── card_check.py              # 精读卡片与证据链门禁
                         ├── polish_check.py            # 润色漂移校验
                         ├── draft_lint.py              # 论文草稿规范检查
                         └── mount.py                   # 专家包合成 / 挂载 / 漂移检测
```

**池与包的关系**：`agents/` 与 `skills/` 是唯一副本；`experts/<名>/` 只放元数据，
由 `tools/mount.py` 把两者**合成**成宿主能加载的完整包。所以包目录里看不到
`agents/`、`skills/` 实体——这是有意的，见下文「仓库卫生」。

---

## 二、按需加载与评审闭环

按任务选择相关技能，按“问题 → 证据 → 裁决 → 修订 → 复核”记录；阶段可回退。用户要求和项目规则优先。角色文件是模板，并不会自动创建独立专家或实现互盲。

1. **统一缺陷台账（Ledger）**：保存在项目 `.local/评审台账.md`。
   - `E-xx`：Substantive Defect（实质框架/逻辑硬错）
   - `T-xx`：To-Verify（待核验事实/引文/数据）
   - `R-xx`：Refinement / Style（表达/规范/排版/格式）
   - `D-xx`：Decision（人类战略决策项）
2. **意见证据契约（Exit Conditions）**：每条入册意见均带有具体位置、证据指针与解约条件，解约即核销。
3. **一键生成可视化看板**：
   ```bash
   python tools/dashboard.py --file <path/to/评审台账.md> --html <path/to/评审看板.html> --cli
   ```
   - 旧 Markdown 表格仅作历史行预览，可能重复或包含过时裁决，不计算收敛率。
   - HTML 为生成时的静态快照；源文件更新后须重新生成。

---

## 三、 跨平台挂载指引

### 1. 接入 Antigravity (当前 IDE / CLI)
- **全局生效**：软链接或复制 `skills/` 下的技能到 `C:\Users\<user>\.gemini\skills\`。
- **项目级生效**：软链接到对应工作区的 `.agent/skills/`。

### 2. 接入千问办公 (QwenWork)
- 软链接或复制到 `C:\Users\<user>\.qwenworkcn\plugins-custom\` 或 `C:\Users\<user>\.qwenworkcn\skills\`。

### 3. 接入 WorkBuddy / CodeBuddy

**专家包不要手工拷贝，也不要建 Junction。** 跑挂载工具，它把池与元数据合成到两个落点：

```bash
python tools/mount.py --check        # 只读比对，落点与池不一致返 2
python tools/mount.py --apply        # 写入 marketplaces + cache
python tools/mount.py --export dist  # 只产出可打包分发的完整目录
```

两处落点都必须写——应用实际加载的是 `~/.workbuddy/plugins/cache/my-experts/<名>/<版本>/`，
只写 `marketplaces/` 不生效（已实测）。

### 4. 只用技能、不要专家团

把 `skills/` 下需要的目录拷或链到对应宿主的技能目录（`~/.workbuddy/skills/`、
`~/.gemini/skills/`、`~/.codex/skills/` 等）。技能是自包含的，不依赖 `agents/`。

VS Code Copilot：

```bash
python tools/mount.py --apply --host vscode
python tools/mount.py --check --host vscode
```

宿主平台与 `cw-alm` 一致：除 VS Code 外还支持 `all`、`workbuddy`、`skills`、
`expert`、`codex`、`codex-expert`、`trae`、`antigravity` 以及各可移植宿主。

通用挂载器：

```bash
python tools/mount_common.py check --config mount.config.json
python tools/mount_common.py apply --config mount.config.json
python tools/mount_common.py check --config mount.config.json --host vscode
python tools/mount_common.py apply --config mount.config.json --host vscode
```

---

## 四、仓库卫生

本仓历史上靠人工维护「池 → 专家包」的同步，结果两头都失控：包内 README 声称 5 个技能是
Junction，实测 7 个全是实副本；`cache` 落点的 README 还比 `marketplaces` 旧一版。
现在把这条链路工具化，并锁死两条规则：

| 规则 | 为什么 | 谁守 |
|---|---|---|
| 落点里**不许出现 Junction/符号链接** | Junction 是目录级重定向，往落点复制文件会**写穿**进池子；`--apply` 的清理更会直接从池里删源文件 | `mount.py` 铺文件前先断链并打印 `已剥离链接` |
| 落点必须与池**逐字节一致** | 副本晚一天生成就会漂，且漂了没有任何信号 | `mount.py --check` 返 2 |

`settings.json` 会被客户端在专家中心启用/刷新时清掉（已两次复现）。丢了跑一次 `--apply`
即可复原；`mount.py` 在合成期就会校验它与 `plugin.json` 的 `agentName` 一致，
不会出现「铺好了但宿主拒绝加载」。

```bash
C:/Python314/python.exe -m pytest tests/ -q   # 24 例：合成规则 / 漂移检出 / 写穿防御 / 退出码
```


## 五、结构化台账试点

`tools/review_state.py` 使用 JSON 分别登记裁决、修订、复核、证据四个状态，附来源位置和变更轨迹；能记录有理由的撤回和改判。看板的数据由维护者填写，程序不验证史料、授权或实际修订。当前只适用于经人工核对的样本；不要把旧报告中的所有历史行自动当成现行裁决。

```powershell
# 查看编号及输入文件 SHA-256
python tools/review_state.py show <台账.json>
# 根据台账生成快照
python tools/dashboard.py --structured --file <台账.json> --html <看板.html> --cli
# 调整状态并记录原因；使用上一步取得的完整 SHA-256
python tools/review_state.py set <台账.json> --id E-100 --set review=通过 --reason "复核记录：具体位置" --expect-sha256 <完整SHA256>
```

结构化台账并不自动取代项目现有的正文、评审记录或 ROADMAP；试点阶段须把裁决回写项目权威记录。状态更新使用协作锁和写前哈希检查；外部编辑器不参与锁时仍须协调，不能保证所有并发写入安全。

修订前后分别检查：`python tools/gate_review.py --input <声明.json> --phase pre` 与 `--phase post`。前者不会因尚未修复的硬错或尚未运行的门禁而禁止已授权的修复；后者检查输入所声明的门禁、同步和未决项。两者均只处理输入声明，不认证其真实性。退出码 0 表示运算完成，**实际裁决以输出的 verdict 为准**。

`generic_blocks.py` 不应替代项目既有的分块工具；并发安全及项目约束需要各自验证。可运行 `python -m unittest discover -s tests -v` 验证试点工具的针对性测试；测试通过不等于理论或引文已经验证。

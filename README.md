# Commander Deck Insight

一个独立、透明的 MTG Commander / EDH 牌表分析 Web 应用。支持基础分析、功能标签、Combo、Expected Win Turn、智能配地、Rule 0 评分、模拟与协作工具。评分模型 v2 增加了按目标核对的导师评估与单人战斗压力分析。

## Phase 1 功能

- 可分别填写指挥官和主牌，也可一次粘贴带分区的导出牌表。
- 显示格式错误、重复输入和无法识别的卡牌，保留原始行号。
- 30 天本地 Scryfall 成功响应缓存；
- 基础张数、颜色标识、singleton 和基本地豁免检查；
- 总张数、土地、平均法术力值、Mana Curve、颜色、色点和类型统计；
- 仅展示 Commander 卡图；
- 网络失败时继续显示可用报告与友好提示。

### 录入指挥官牌表

指挥官和主牌合计 100 张。指挥官赛制没有备牌。输入框可按每行一名填写指挥官，最多两名。如果导出文本已有 `Commander` 分区或 `*CMDR*` 标记，可把指挥官框留空。两处都填写时会核对规范卡名，冲突时按指挥官框分析并提示修正。

以下是仅用于核对张数的粘贴样例。

```text
Commander (1)
1 Krenko, Mob Boss (M13) 138
Deck
1x Sol Ring (CMM) 396 [Ramp]
98 Mountain
```

- 支持 `1 Card Name`、`1x Card Name`、`1× Card Name`，也可整份主牌每行只写一个卡名。混用时会提示缺数量的行。
- 导出的 `Sideboard`、`Maybeboard`、`Considering`、`Companion` 和 `Tokens` 等分区不参与查牌、统计、合法性、模拟、评分或配地。分区中的空行、`Creatures` 或 `Lands` 等小标题不会恢复主牌。切回主牌请明确写 `Deck`、`Mainboard` 或“主牌”。无分区标记时，系统无法判断哪几行在套牌之外。
- 会清理版本、编号、闪卡标记及常见排版差异。能核对到同一张牌的正面名、背面名和完整名会合并数量。无法匹配时请核对原行，优先使用完整英文牌名。查询中断时保留已成功读取的牌。
- 自动配地只更新主牌。输入有解析错误时先修正再预览。应用后会重新查验张数，复核失败则保留原文。
- 签名分享链接使用完整输入文本，包含忽略的分区和注释。分享前请移除不打算公开的内容。

## Phase 2 功能标签

- 根据 Oracle text、牌型和集中配置识别 21 类功能标签；
- 一张牌可以拥有多个标签；
- 支持策划名单添加或移除自动标签；
- 显示每个标签的规则来源、中文理由和置信度；
- 按牌组实际张数汇总标签统计；
- 自动分类属于启发式识别，报告会明确提示可能存在遗漏或误判。

规则与策划覆盖统一保存在 `app/config/card_tags.json`。修改规则后应运行完整测试。

## Phase 3–4：Combo 与 Expected Win Turn

- 使用 `app/config/combos.json` 检测完整 Combo 和仅缺一张的接近组合；
- 区分无限 Combo、直接制胜、特殊胜利条件和不能保证获胜的强协同；
- Expected Win Turn 仅使用已确认的可靠路线，并输出理论最快回合、典型范围、路线、一致性、置信度及全部回合修正；
- 所有回合权重保存在 `app/config/win_turn_weights.json`；
- 没有可靠路线时明确显示“无法可靠估算”。

Expected Win Turn 是无对手干扰的 Goldfish 启发式估算，不是实际对局保证。

## Phase 4.5：智能自动配地

- 只有主动点击“智能自动配地”才计算；普通分析和输入修改不会触发；
- 先生成只读预览，确认应用后才追加地牌并重新分析；
- 分析加权色点、现有颜色来源、Commander 颜色标识、Fetch 目标、横置地、基本地和 Utility 上限；
- 从 Scryfall 批量获取并缓存候选地数据；
- 显示推荐理由、参考价格、高价/Reserved List 提示和预算替代；
- 配置位于 `app/config/land_scoring.json` 与 `app/config/land_categories.json`。

本结果属于基础合法性检查，不是完整 Commander 规则裁定。

## Phase 5：Rule 0 评分

- 使用独立 JSON 权重输出 Power Level 及各维度贡献；
- 输出 Saltiness、主要贡献牌与原因；
- 根据已识别路线与规则触发器给出暂定 Bracket；
- 三项结果都是确定性、可解释的项目启发式指标，不是官方分级或胜率预测。

配置位于 `app/config/scoring_weights.json`、`app/config/salt_cards.json` 与 `app/config/bracket_rules.json`。

## Phase 6：模拟、导入与协作

- 使用固定随机种子运行 Combo 组件 Monte Carlo 抽取概率；相同输入产生相同结果；
- `app/config/combos.local.json` 可作为本地 Combo 扩展并覆盖同 ID 条目，该文件默认忽略；
- 实验性读取公开 Moxfield / Archidekt URL，只填充输入框，不自动分析、不缓存用户牌表；
- 两副牌可并排比较核心结构、Power、导师折算张数、战斗伤害、指挥官攻击次数、Saltiness、Bracket 与功能标签；
- 可生成默认 30 天有效的签名分享链接，无需数据库；链接内容经过签名但没有加密；
- 高级 JSON 输入允许为单次分析覆盖 Power 权重或增删已有标签，不写入磁盘。

自定义配置示例：

```json
{"power_weights":{"tutors":0.10,"combat":0.12},"tag_overrides":{"Card Name":{"add":["ramp"],"remove":[]}}}
```

组件 Monte Carlo 汇总按每次抽样是否集齐任一完整制胜路线统计。它只模拟自然抓牌形成已知组件，不模拟 Mulligan、导师搜索、加速施放顺序、互动或复杂替代费用。第三方站点未承诺本项目使用的数据格式稳定，接口变化时会显示导入失败，不会降级为不透明的 HTML 抓取。

## 评分模型 v2

`app/services.py` 负责输入、Scryfall 和合法性检查。`app/analysis/report_builder.py` 接收已经解析的卡牌，先应用单次标签覆盖，再做分类、组合检测、导师分析与战斗抽样。Power、制胜回合和暂定 Bracket 共用这些结果。普通分析、重新分析、配地预览与应用、分享和比较使用同一入口。分享与比较使用默认配置。

### 导师强度

`app/analysis/tutors.py` 按最终的 `tutor` 标签核对牌库。纯找地不计。核对时排除导师自己和命令区，可识别牌类别、部分副类别、颜色、指定牌名及固定费用或力量限制。双面牌在牌库按正面处理。无法核实的限制不视为任意检索。

- 以二费法术、任意检索到手为 1 张。每张导师的折算值为数量乘以费用、去向、范围、时机、条件、可重复性和命令区系数。有多个搜寻效果时只保留折算值最高的一段。目标为零则折算为零。
- 起动费用计入总费用。X 费的法术力值上限默认假设 X 为 3。系数和假设在 `app/config/tutors.json`，报告可展开核对目标与系数。
- 每条完整直接制胜路线另算适用量。每张导师的折算值乘以能覆盖的牌库组件比例，再对导师求和。同一张导师即使能找齐两种组件也只计算一次。送入坟墓场的检索无法给需要从手牌施放的组合提速。区域匹配使用组合层面的 `zones`，未推演逐张施放顺序。
- 在 `win_turn_weights.json` 的默认配置下，适用量达到 3 张时该路线提前 1 回合，仍受理论下限约束。每条路线单独计算，按预期范围起点、终点、理论下限和名称依次选主路线。牌库检索覆盖率还会影响一致性。

例如，牌库中有 Thassa's Oracle 与 Demonic Consultation 时，一张二费搜生物到手的法术默认折算 0.75 张，能搜其中一种组件，对路线贡献 0.375 张。二费任意搜牌到手的法术贡献 1 张。牌库中另有神器时，搜神器可以提高导师强度，对这条路线仍贡献 0 张。

### 战斗伤害

[指挥官赛制规则](https://magic.wizards.com/en/formats/commander)规定初始生命为 40，同一指挥官累计造成 21 点战斗伤害可使该玩家输掉游戏。伙伴各自累计。指挥官造成的战斗伤害已包含在总伤害中。

`app/analysis/combat.py` 按 `app/config/combat.json` 固定种子抽样 512 次，起手 7 张，每回合抓 1 张，假定第 T 回合有 T 点可用法术力。优先施放可用指挥官，再部署能造成更多基础伤害的攻击者和增幅。未填满的位置视为空白。模拟针对一名对手，无阻挡，持续累计至观察回合。

1. 分别记录总伤害和每位指挥官的战斗伤害。压力为两者相对各自阈值的最高比例，上限为 1。
2. 对有飞行、威慑、践踏等能力的攻击者单独算一次穿透压力。单次分数为 `10 × (0.88 × 总压力 + 0.12 × 穿透压力)`。穿透能力不会增加显示的伤害点数。
3. 取每个观察回合的样本均值。第 6 回合占 55%，第 8 回合占 45%。单卡击倒回合独立显示，假设只有该指挥官、每次都命中且无额外加成。

支持固定力量、敏捷、连击、部分固定衍生物、全队增幅、单体装备/灵气和额外战斗。只采用正面数据，忽略异能直伤。不模拟阻挡、法术力颜色、去除、变身、侵染、动态身材、可变衍生物引擎或完整出牌决策。复杂战斗套牌可能被低估。只有单人压力时，整桌制胜回合仍显示“无法可靠估算”。

### 分数与分档

Power 保留原有 14 项并增加战斗伤害。默认 15 项权重合计 100%，导师强度占 10%（6 张折算导师为满分），战斗伤害占 12%。各项限于 0–10。原始分为加权和除以权重和，最终分为 `1 + 0.9 × 原始分`，保留一位小数。单次设置权重为零只移除该项直接贡献。权重和阈值属于项目假设，未根据对局胜率校准，跨版本比较应重新分析两副牌。

暂定 Bracket 使用折算导师张数。战斗分达到 4 或 7.5 时分别触发第 2 或第 3 档下限。单人战斗压力不会单独触发竞技档。Saltiness 仍按独立标签和策划牌表计算，不随战斗分或 Power 权重调整。

### 设计参考

- [mtg-deckchecker 的一致性分析](https://github.com/Waffelnsalat/mtg-deckchecker/blob/main/src/consistencyAnalysis.ts)将检索限制与去向分开处理。本项目进一步用实际牌库与本地 Combo 组件交叉核对。
- [Commander Deck Analyzer 的模拟器](https://github.com/rabidbot/commanderdeckanalyzer/blob/main/backend/app/services/simulator.py)将 Goldfish 模拟独立于结构分析。本项目按攻击者累计伤害，保留单人压力与整桌制胜的区别。

以上项目只作为设计参考。所有评分由本项目本地计算，未接入外部评分服务。

## 技术栈

Python 3.14、Flask、Jinja、CSS、少量原生 JavaScript、requests、pytest。项目以 Python 3.14 系列作为正式开发基准，不锁定具体补丁版本。

## 安装

在 Windows PowerShell 中：

请先确认 `python --version` 显示 Python 3.14，再创建项目虚拟环境。

```powershell
cd D:\checkyourdecks
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

如果 PowerShell 禁止激活脚本，可以直接使用 `.\.venv\Scripts\python.exe` 执行后续命令。

## 运行

Windows 用户可以直接双击项目根目录中的：

```text
CommanderDeckInsight.exe
```

启动器会使用项目自己的 `.venv` 启动 Flask，等待首页可用后打开默认浏览器。如果服务已经运行，则直接打开 `http://127.0.0.1:5000/`。请保留 EXE、`.venv`、`run.py` 和 `app/` 的相对目录结构；关闭 Flask 控制台即可停止服务。

也可以从 PowerShell 手动启动：

```powershell
.\.venv\Scripts\python.exe run.py
```

打开 `http://127.0.0.1:5000`。

本地开发可使用默认签名密钥；若对其他人开放服务，请先通过环境变量设置随机的 `SECRET_KEY`，否则不要依赖分享链接签名。

## 测试

```powershell
.\.venv\Scripts\python.exe -m pytest
```

测试使用 Mock 客户端和 `tmp_path`，不会访问真实 Scryfall API，也不会写入实际缓存。

## 缓存

成功的 Scryfall 响应缓存在 `instance/cache/`，默认有效 30 天。404、超时和网络失败不缓存。损坏文件会被忽略并重新请求。

手动清理缓存：

```powershell
.\.venv\Scripts\python.exe -c "from app.integrations.cache import JsonCache; JsonCache('instance/cache').clear()"
```

缓存只保存卡牌响应，不保存牌表、用户输入或输入历史。

## 当前限制与路线图

基础合法性检查覆盖张数、颜色标识、Scryfall 赛制状态、常见指挥官与搭档条件、基本地和部分明示重复张数的牌。特殊指挥官、替代构筑条件和复杂异能仍需人工核对。英文规范卡名是正式支持范围。其他语言依赖 Scryfall 返回的印刷名或牌面信息。双面牌按正面统计地牌和曲线。单体战斗增幅在施放时选定目标，模拟期间不会转移。

后续可在确认范围后扩展预算配地、账户/云端牌表、更多稳定数据源和更精细的对局模拟；当前版本不实现购买系统或用户数据库。

## 数据来源与免责声明

卡牌资料来自 Scryfall。卡图直接使用 Scryfall 返回的 URL，不下载或提交图片文件。

本项目与 Wizards of the Coast、CommanderSalt 无关联。Magic: The Gathering 相关名称与素材归其权利人所有。分析适合用于结构检查和 Rule 0 讨论，不是官方规则裁定或比赛结果预测。

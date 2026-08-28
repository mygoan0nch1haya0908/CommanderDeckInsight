# Commander Deck Insight

一个独立、透明的 MTG Commander / EDH 牌表分析 Web 应用。当前已完成 Phase 1–6：基础分析、功能标签、Combo、Expected Win Turn、智能配地、Rule 0 评分、模拟与协作工具。

## Phase 1 功能

- 独立输入一至两名 Commander；
- 解析 `1 Card Name` 和 `1x Card Name`；
- 显示格式错误、重复输入和未找到的卡牌；
- 30 天本地 Scryfall 成功响应缓存；
- 基础张数、颜色标识、singleton 和基本地豁免检查；
- 总张数、土地、平均法术力值、Mana Curve、颜色、色点和类型统计；
- 仅展示 Commander 卡图；
- 网络失败时继续显示可用报告与友好提示。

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
- 两副牌可并排比较核心结构、Power、Saltiness、Bracket 与功能标签；
- 可生成默认 30 天有效的签名分享链接，无需数据库；链接内容经过签名但没有加密；
- 高级 JSON 输入允许为单次分析覆盖 Power 权重或增删已有标签，不写入磁盘。

自定义配置示例：

```json
{"power_weights":{"fast_mana":0.12},"tag_overrides":{"Card Name":{"add":["ramp"],"remove":[]}}}
```

Monte Carlo 目前只模拟自然抓牌形成已知组件，不模拟 Mulligan、导师搜索、加速施放顺序、互动或复杂替代费用。第三方站点未承诺本项目使用的数据格式稳定，接口变化时会显示导入失败，不会降级为不透明的 HTML 抓取。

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

当前合法性功能仍仅提供 Phase 1 基础检查，不完整覆盖全部特殊 Commander、Background、Doctor's Companion 或允许重复牌的特殊规则。英文规范卡名是正式支持范围；其他语言仅在 Scryfall 能解析时可用。功能标签、Combo、Expected Win Turn 与配地建议均是有限规则库上的启发式结果，不代表对卡牌所有玩法的完整理解。

后续可在确认范围后扩展预算配地、账户/云端牌表、更多稳定数据源和更精细的对局模拟；当前版本不实现购买系统或用户数据库。

## 数据来源与免责声明

卡牌资料来自 Scryfall。卡图直接使用 Scryfall 返回的 URL，不下载或提交图片文件。

本项目与 Wizards of the Coast、CommanderSalt 无关联。Magic: The Gathering 相关名称与素材归其权利人所有。分析适合用于结构检查和 Rule 0 讨论，不是官方规则裁定或比赛结果预测。

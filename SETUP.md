# 配置与启动说明

面向使用者和 AI 助手：按本文即可在不改代码的情况下把项目跑起来。文中不写任何本机绝对路径，全部用占位符。

- `<ROOT>`：本项目根目录（含 `ApeRadar-Web.html` 的那一层）
- `<GAME>`：战舰世界客户端根目录（含 `bin/` 的那一层）
- `<PY>`：Python 解释器，3.10 及以上（实测 3.12）

---

## 1. 快速开始（最小步骤）

```text
# 1) 依赖
<PY> -m pip install pycryptodome

# 2) 配置
copy <ROOT>\config.example.json <ROOT>\config.json   # Windows
cp    <ROOT>/config.example.json <ROOT>/config.json  # Linux/macOS

# 3) 编辑 config.json（字段见第 3 节）

# 4) 国服：不用手动起代理（launcher 检测到 realm=cn 会自动拉起 8766）
#    单独调试时才需要：<PY> <ROOT>\tools\cn_proxy.py 8766

# 5) 启动
<PY> <ROOT>\tools\launcher\aperadar.py
```

启动后自动打开 `http://127.0.0.1:8765/ApeRadar-Web.html`。也可以在 Windows 上双击 `<ROOT>\点击启动ApeRadar战舰世界分析工具.pyw`（图形界面，关闭窗口即停服务）。

首次进页面后：

1. RADAR 页点击页面任意处，选择 `<GAME>` 目录（浏览器授权，用于读取实时对局与 replay）；
2. 进 PROFILE 页点 `UPDATE`，读取本机 replay 并生成统计数据。

---

## 2. 目录结构

```
<ROOT>/
  ApeRadar-Web.html          页面本体（所有前端逻辑）
  点击启动ApeRadar战舰世界分析工具.pyw   Windows 图形启动器（可选）
  config.example.json        配置模板（可提交）
  config.json                本机配置（不提交，含账号与本机路径）
  data/                      静态资源 + 运行期数据
  tools/
    launcher/aperadar.py     本地服务：静态页 + /api/*
    cn_proxy.py              国服 Vortex 接口代理（默认 8766）
    cn_vortex.py             国服接口封装
    build_replay_import.py   解析 replay → data/replay_import.js
    build_player_wr.py       玩家胜率 → data/player_wr.json
    build_mm_stats.py        分房统计 → data/mm_stats.json、mm_fair.json
    build_builds.py          配装/趋势 → data/builds.js
    mod/ApeRadarLog/Main.py  游戏内模组源码
  third_party/               第三方组件
```

---

## 3. config.json 字段

| 字段 | 类型 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `realm` | string | `asia` | 是 | `asia` / `eu` / `na` / `cn`。国服填 `cn` |
| `app_id` | string | `""` | 亚服必填 | Wargaming application_id；**国服留空** |
| `player` | string | `""` | 否 | 玩家名，用于档案页自动定位 |
| `account_id` | number/null | `null` | 否 | 账号 ID；`null` 时按 `player` 查 |
| `game_dir` | string | `""` | 是 | `<GAME>`，启动器会据此推导 replay 目录与模组安装位置 |
| `replay_dirs` | array | `[]` | 是 | replay 目录列表，通常为 `["<GAME>/replays"]` |
| `ratings_url` | string | `""` | 否 | 外部评分源，留空用内置 |
| `port` | number | `8765` | 否 | 本地页面端口 |
| `auto_update_on_start` | bool | `false` | 否 | 启动时自动读取新 replay |

国服 `cn_proxy` 的端口固定为 **8766**（页面里写死为 `127.0.0.1:8766`），不读 `config.json`。

没有 `config.json` 时服务仍能启动，`realm` 默认 `asia`；但没有 `game_dir` 就读不到 replay。

---

## 4. 国服与亚服的区别

| 项目 | 亚服（asia/eu/na） | 国服（cn） |
|---|---|---|
| `app_id` | 必填，developers.wargaming.net 申请 | 留空 |
| 数据接口 | 官方 Wargaming API | `https://vortex.wowsgame.cn`，经 `cn_proxy.py` 中转 |
| 额外进程 | 无 | 8766 代理，启动器自动拉起（也可手动） |
| 页面设置 | 默认 ASIA | 设置页把 Server 切到 `CN (国服)` |
| 战绩接口 | 原生支持 | 部分接口（赛季、徽章）返回空，属已知限制 |

页面通过 `apiBase()` / `noApp()` 切换，不改页面代码即可在两服之间切换。

### 4.1 为什么国服必须多一层 `cn_proxy`（8766）

这一层由启动器自动管理：GUI 点「启动」或命令行跑 `aperadar.py` 时，检测到 `realm=cn` 且 8766 未监听，会自动拉起代理；点「停止」或关闭窗口时一并结束。只有单独调试才需要手动运行。

亚服/欧服/美服直接调 Wargaming 官方 API，页面里写个地址就行。国服不行，这层代理不是“顺手加的”，是三个硬限制：

**（1）浏览器跨域（CORS）——绕不过去**

页面从 `http://127.0.0.1:8765` 加载，请求 `https://vortex.wowsgame.cn` 属于跨源请求。浏览器会检查响应里的 `Access-Control-Allow-Origin`；Vortex 面向客户端/SDK 设计，不返回该头，`fetch` 会被浏览器直接拦截，连响应体都读不到。这不是权限问题，是浏览器安全模型，页面改不了。

代理跑在本机 `127.0.0.1:8766`，与页面同为本机回环地址，且代理自己加 CORS 头，页面就能正常取数。

**（2）返回结构与页面期望的不一样——必须转换**

| 项目 | 页面期望（Wargaming 风格） | Vortex 实际返回 | 代理做的事 |
|---|---|---|---|
| 外层结构 | `{status:"ok", data:{...}}` | 以 `spa_id` 为 key 的对象 | 重新包装成 `data[account_id]` |
| 战绩字段 | `statistics.pvp.wins/losses/draws/xp...` | `statistics` 按模式给 `battles_count/wins/...` | 字段改名 + 补算 missing 值 |
| 舰船统计 | `/ships/stats/?account_id=` | `/api/accounts/{id}/ships/{mode}/` | 路径映射 + 按模式聚合 |
| 时间 | Unix 秒 | ISO 字符串（`joined_at`） | ISO → Unix，否则页面报 `Invalid time value` |
| 缺失字段 | 需要 25 个 pvp 字段 | 部分模式/字段不返回 | 补 `null`/`0`，避免前端渲染报错 |

**（3）部分接口 Vortex 根本没有——需要空桩**

赛季、徽章、赛季统计、成就里的消耗品等端点实测 404（见第 5 节）。代理对这些返回空结构，页面才不会整块崩掉；不代理的话前端拿到 404 会直接抛错。

**额外收益：缓存**

代理把结果落到 `data/cn_cache.json`（当前约 42MB），重复查询不再打接口；同时限制 20 秒超时、`Connection: close`、并发 32，避免国服接口被短时间打爆。

**不启动代理会怎样**

页面能打开、能看本机 replay 数据，但国服胜率、个人档案、舰船统计全部为空，浏览器控制台是 CORS 报错。亚服不受影响。

**什么时候可以不要这层**

只有两种：
- 用亚服/欧服/美服（官方 API 直连）；
- 把页面改成直接说 Vortex 的原始格式（等于把国服逻辑写进前端，更难维护，不建议）。

代理只监听 `127.0.0.1:8766`，不对外网开放，不需要 `app_id`，也不持有任何账号凭据。

---

## 5. 数据从哪里来（哪些不随仓库分发）

**静态资源（随仓库提供，无个人信息）**

| 文件 | 内容 |
|---|---|
| `data/lang.js` | 界面多语言（含简体中文） |
| `data/server_ships.json` | 亚服按船聚合统计（ShipTool，公开数据） |
| `data/badge_lines.json` | 成就文案 |
| `data/wg_names.js` | 玩家名缓存模板 |
| `data/wn.js` | WN 评分表 |

**运行期生成（已被 .gitignore 排除，含个人信息或第三方玩家信息）**

| 文件 | 生成方式 | 含什么 |
|---|---|---|
| `data/replay_import.js` | `build_replay_import.py` | 自己的对局与双方名单 |
| `data/replay_cache.jsonl` | 同上 | 本机 replay 文件索引 |
| `data/player_wr.json` | `build_player_wr.py` | 玩家名 + 胜率 |
| `data/prebattle.jsonl`、`data/ranked_rosters.jsonl`、`data/player_ids.json` | 同上 | 对局名单 |
| `data/mm_stats.json`、`data/mm_fair.json` | `build_mm_stats.py` | 自己的分房样本 |
| `data/replay_stats.json`、`data/ship_changes.json` | 数据流水线 | 自己的对局统计 |
| `data/builds.js` | `build_builds.py` | 自己的配装样本（重建后会把作者的 demo 数据覆盖掉） |
| `data/cn_cache.json`、`data/cn_cache.json.tmp`、`data/cn_proxy.log` | `cn_proxy.py` 运行产生 | 国服原始响应，含自己的档案 |

首次使用没有 `builds.js` 时，SERVER 页会提示缺数据，跑一次 `UPDATE` 即可生成。

---

## 6. 端口

| 端口 | 用途 | 启动方式 |
|---|---|---|
| 8765 | 页面 + `/api/config`、`/api/arena` 等 | `aperadar.py` |
| 8766 | 国服接口代理 | `cn_proxy.py 8766` |

两个都只监听 `127.0.0.1`。

---

## 7. 游戏内模组（可选，实时面板需要）

把 `tools/mod/ApeRadarLog/Main.py` 复制到：

```
<GAME>/bin/<build>/res_mods/PnFMods/ApeRadarLog/Main.py
```

- `<build>` 是 `bin/` 下最大的数字目录；
- 需要 PnFMods 加载器（如官方 Mod Station）；
- 模组只在游戏启动时加载，装完要重启游戏；
- 模组只读游戏内事件，不改战斗行为。

---

## 8. 排错

| 现象 | 原因 | 处理 |
|---|---|---|
| 页面能开但国服没数据 | 8766 代理没起 | 运行 `cn_proxy.py 8766` |
| `/api/config` 404 | 用的是静态服务器，不是 `aperadar.py` | 用 launcher 启动 |
| 亚服取不到数据 | `app_id` 为空或服务器选错 | 填 app_id、设置页切服 |
| 实时面板空 | 页面没选游戏目录，或模组没装 | 页面点选 `<GAME>`；装模组后重启游戏 |
| 读不到新 replay | 游戏版本已更新，旧 replay 无法解码 | 更新前先把 replay 读完 |
| 端口被占用 | 8765/8766 已有进程 | 关闭旧进程或改 `port` |

---

## 9. 提交前检查

不要提交：`config.json`、`data/` 下第 5 节“运行期生成”列出的文件、`__pycache__/`、`ApeRadar.exe`。

提交前执行：

```text
git status --porcelain
git check-ignore -v config.json data/player_wr.json data/cn_cache.json
```

两个路径都应当被忽略（有输出即正确）。

许可证：MIT（见 `LICENSE`）。再分发请保留版权与许可声明，并注明本项目非 Wargaming 官方产品。

---

## 10. 补充规则 1：暴毙两档 / 舰种联动分析（可选）

项目自带的统计（`data/mm_stats.json`、SERVER ANALYSIS）回答的是“分房公不公平、船打得怎么样”。下面的规则是额外一层，回答的是：**哪个舰种暴毙、驱逐/潜艇崩了会不会带崩战列和巡洋、谁更能预测胜负**。

这组规则不是项目原生规范，是后加的；**AI 读到可以运行、也可以跳过、也可以自行改阈值**，不影响页面使用。

> 本节取代此前所有关于该分析的旧口径（240 秒单档、08:00 日界、按日、按船 >3 场、占点对比、把 (M₁−M₀)/σ 标成“点二列 r”）。旧描述一律作废，以本节为准。作者原有文档与代码不动。

### 10.1 运行

```text
<PY> <ROOT>/tools/analyze_daily.py
# 指定 replay 目录（默认读 config.json 的 replay_dirs）
<PY> <ROOT>/tools/analyze_daily.py --replays <GAME>/replays
# 不解析 replay（只输出样本与口径，用于检查数据是否就绪）
<PY> <ROOT>/tools/analyze_daily.py --no-replay
```

前置条件：`data/replay_import.js` 已生成（页面 PROFILE 页点过 `UPDATE`）。脚本会解析本机 replay 并缓存到 `data/replay_players.json`（已 gitignore），首次约几十秒，之后只解析新增文件。

### 10.2 阈值与定义

| 参数 | 默认 | 含义 |
|---|---|---|
| `--early` | `300` | 暴毙 A 档：存活 ≤ 300 秒（5 分钟） |
| `--early2` | `420` | 暴毙 B 档：存活 ≤ 420 秒（7 分钟） |
| `--lowdmg` | `30000` | 暴毙与低输出共用的伤害上限：< 3 万 |
| `--heavy` | `120000` | 高输出 / 高伤败：≥ 12 万 |

- 暴毙 A = 存活 ≤ 300 秒 **且** 伤害 < 3 万；暴毙 B = 存活 ≤ 420 秒 **且** 伤害 < 3 万。A 条件更严，A 是 B 的子集。
- 存活 = 存活时长达到该局全场最长存活时长。replay 的 `clock` 字段含结算时间（通常比最长存活多约 50 秒），不能当对局结束时刻。
- 低输出 = 伤害 < 3 万；高输出 = 伤害 ≥ 12 万；高伤败 = 失败且伤害 ≥ 12 万。
- 胜率 = 胜场 ÷ 场次；平局计入场次、不算胜。
- 双方胜率差 = 我方该舰种玩家平均胜率 − 敌方该舰种玩家平均胜率。
- 战列和巡洋暴毙率 = 该组对局中“我方战列和巡洋暴毙人数” ÷ “我方战列和巡洋总人次”（人数占比，不是对局占比）。
- 人均输出 = 我方战列和巡洋伤害总和 ÷ 我方战列和巡洋人数；低输出占比 = 每局“伤害 < 3 万的人数占比”再取平均。

### 10.3 报告内容（8 节）

| 节 | 内容 |
|---|---|
| 1 | 按舰种基础：人次、存活率、零输出、< 3 万占比、平均输出 |
| 2 | 暴毙两档分布（A / B，分舰种） |
| 3 | 战列和巡洋：暴毙 A/B、暴毙 A ≥2 人、有人/无人 ≥12 万、低输出 ≥3 人对胜负；人均输出三分位 |
| 4 | 驱逐/潜艇：我方/敌方暴毙 A/B、暴毙 A ≥2 人对胜负 |
| 5 | 驱逐/潜艇暴毙 → 战列和巡洋暴毙率 / 人均输出 / 低输出占比；再按胜负分层 |
| 6 | 战列和巡洋输出 与 驱逐/潜艇存活的关联：4 个 r、1 个 AUC、按存活人数分组 |
| 7 | 双方胜率差预测胜负：驱逐/潜艇 vs 战列和巡洋，AUC、点二列 r、符号命中、2×2 交叉 |
| 8 | 指标定义与公式（附录） |

不输出按日、按船、占点；报告为纯文本对齐表格，不含图表。

### 10.4 指标与公式

- **Pearson r** = Σ((x−x̄)(y−ȳ)) ÷ (n·σx·σy)，两个连续量的线性相关，取值 −1…1。强弱线（本规则自定）：|r| < 0.1 无关，0.1–0.3 弱，0.3–0.5 中，≥ 0.5 强。
- **点二列 r** = (M₁ − M₀) ÷ σ × √(p·q)，其中一个量只有 0/1 时的 Pearson r。M₁/M₀ 是胜局/负局的均值，σ 是总体标准差，p、q 是胜、负占比。注意：只算 (M₁−M₀)/σ 得到的是标准化均值差 d，不是 r，两者差一个 √(p·q)。
- **AUC** = P(得分_胜 > 得分_负) + 0.5 × P(得分_胜 = 得分_负)，即随机一胜一负、胜局得分更高的概率。分档（本规则自定）：< 0.6 弱，0.6–0.7 一般，0.7–0.8 可用，≥ 0.8 强。
- **符号命中** = 只按“胜率差 > 0 判胜、否则判负”猜胜负的准确率；50% 等于瞎猜。

### 10.5 输出

| 文件 | 内容 |
|---|---|
| `data/analysis_daily.md` | 人读报告：第 1–8 节，纯文本对齐表格 + 表下公式说明 |
| `data/analysis_daily.json` | 机读摘要：场次、阈值 |

两个文件都在 `.gitignore` 里，不会进仓库。

### 10.6 结论的边界

- **伤害与经验部分受胜负反向影响**（胜方打得更久、经验有加成），只能当结果看，不能直接当原因。
- 以上都是相关关系，不是因果；单组样本 < 15 场的行只作方向参考。
- replay 只能解当前游戏版本的局，旧版本 replay 需要更新前先读完。
- 舰船 id 不在 `ApeRadar-Web.html` 的 `SHIPS` 表里时归为“其他”，会稀释舰种结论。

---

## 11. 构建与打包（改了源码之后）

项目有两条构建路径，产物不同，但国服文件的来源相同：都在 `tools/` 下，靠“整目录复制”进包，不需要额外注册。

### 11.1 GitHub Actions（出 exe，作者发版走这条）

触发：推送 `v*` 标签或手动 `workflow_dispatch`。流程在 `.github/workflows/build.yml`：

1. 安装 `pyinstaller pycryptodome numpy`；
2. 下载 wows-toolkit v1.1.3，取 `replayshark.exe`、`minimap_renderer_cpu.exe`；
3. PyInstaller 以 `tools/launcher/aperadar.py` 为入口打 `ApeRadar.exe`（`--onefile`，并显式 `--hidden-import` 流水线用到的标准库与 `Crypto`、`numpy`）；
4. 组包：`copy dist\ApeRadar.exe`、`xcopy data`、`xcopy tools`、`copy ApeRadar-Web.html`、`README.md`、`SETUP.md`、`LICENSE`、`xcopy third_party`、`config.example.json`；
5. `Compress-Archive` 成 `ApeRadar-windows.zip`，tag 构建时自动上传 Release。

国服文件为什么会被带上：`xcopy /E /I tools` 是整目录复制，`tools/cn_proxy.py`、`tools/cn_vortex.py`、`tools/analyze_daily.py` 自动进包；页面与 `build_player_wr.py` 的改动也在其中。exe 只负责启动器和 `--run` 解释器，不内嵌这些脚本。

**关键点**：exe 里打包的是构建当时的 `tools/launcher/aperadar.py` 快照。改了启动器（例如自动拉起 8766）就必须重新构建 exe；否则旧 exe 仍按旧逻辑启动，页面和 `--run` 调用的外部脚本倒是新的。

### 11.2 本地源码打包（出源码分发包，作者本地用）

```text
<PY> <ROOT>/tools/release/make_release.py <ROOT> <输出目录>
```

`make_release.py` 复制白名单里的文件，并剥离 `app_id`、`account_id`、`profileId`。白名单已包含 `cn_proxy.py`、`cn_vortex.py`、`analyze_daily.py` 和 `SETUP.md`；新增脚本如果不在白名单里，就不会进包。

验证打包结果（应当全部为 True，且末尾输出 `leaks []`）：

```text
<输出目录>/ApeRadar/SETUP.md
<输出目录>/ApeRadar/tools/cn_proxy.py
<输出目录>/ApeRadar/tools/cn_vortex.py
<输出目录>/ApeRadar/tools/analyze_daily.py
```

### 11.3 只改源码、不打 exe 时

直接用 Python 启动即可，页面、流水线、国服代理都读磁盘上的最新文件：

```text
<PY> <ROOT>/tools/launcher/aperadar.py
```

或双击 `点击启动ApeRadar战舰世界分析工具.pyw`（Windows，无控制台）。这条路径不需要构建，也不受 exe 快照影响。

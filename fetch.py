# -*- coding: utf-8 -*-
"""
外盘涨跌统计 · 云端抓取脚本（GitHub Actions 版 v1.26）
======================================================
  - 马棕油两个国内开盘前档位补强（v1.26，2026-11-27 用户要求）：
      · 13:30 前沿用 m1130 档：起始价=当日 11:30，最新价统计到 FCPO 12:30 午收；
        12:00 预触发轮若提前落地，显式等到 12:31:05 再抓，12:40 保险轮补漏。
      · 21:00 前沿用 day 档：起始价=当日 15:00，最新价统计到 FCPO 18:00 午后收盘；
        新增 17:30 预触发轮（等到 18:01:05）与 18:10 保险轮，不再依赖手动抓数。
      · 不改全品种统一参考时点，不新增前端版本；只把已有统计口径的收盘取价轮次补齐。
  - 换月自检同值误标修复（v1.25，2026-11-27）：
      · 铁矿 89.42 出日K覆盖区间，但按 FEF2701 原时点重新取价仍是 89.42；
        数值没变却写 roll='fix' 是假换月。现在同值（含浮点误差）保留原行、不写换月身份。
      · 保留真实价差修正与布伦特续存链；补旧分时跨午夜、坏快照隔离、零持仓指纹、
        日K坏根、自检分时新鲜度闸门及 data.json 原子写。
  - 美铜口径统一为【美分/磅】（v1.24，2026-11-16 用户要求）：
      · 事故背景：网页主页美铜显示 6 块多（美元/磅），点进去的新浪 K 线页显示 600 多
        （美分/磅），同一品种两个数，用户核对时无法对上。
      · 决策：全链路统一美分/磅（对齐 K 线页与国内行情软件）；K 线页保持新浪原版不改。
      · 各源实测单位（2026-11-16 12:39）：
          新浪快照 hf_HG / 月份合约 → 美分（610.87）⇒ 原值直用（删 v1.21 的 ÷100）
          新浪分时 minLine           → 美分（610.883）⇒ 原值直用（删 v1.23 的 ÷100）
          新浪日K                    → 美分（610.950）⇒ 本来就是美分，自检不再换算
          腾讯 qt.gtimg.cn           → 美分（610.87）⇒ 前端原值直用（删 5 处 ÷100）
          东财快照 101.HG00Y / 5分钟K → 美元（6.0135）⇒ 入口 ×100 转美分（EM_CENT_SECIDS）
      · 口径迁移：续接继承的旧美元值（6.18）与新一轮美分值（610.8）偏离 >25%，
        ×100 后回到正常 → 自动迁移；反向（÷100）也保留兜底，将来口径再反转同样兜得住。
      · 比例类阈值（25% 护栏、2% 日K区间容差）不受单位影响。
  - 美铜换月 -99% 单位混算根治（v1.23，2026-11-16 美铜事故）：
      · 事故：美铜换月穿越取价时，新浪月份合约分时（HG2703）返回美分/磅，
        未经换算直接写入起始价 618.873，对美元/磅最新价 6.17104 算出 -99.00%。
      · 根因：主流程取价有美分→美元换算，但换月穿越路径（v1.16/v1.17）
        调用 sina_minline_today 后漏了换算；污染值又经续接继承逐轮原样复制，永不自愈。
      · 修复三处：① 换算收进 sina_minline_today 内部统一做（所有调用点同口径）；
        ② v1.16 穿越路径补「偏差 >25% 放弃穿越退昨结」护栏（与 v1.17 自检同款）；
        ③ 续接继承补美分口径去污（继承值偏离最新价 >25% 且 /100 后正常 → /100 纠正）。
      · 同步治愈 data.json 污染行：close 618.873 → 6.18873，涨跌幅恢复 -0.29%。
  - 锚定误判修复（v1.22，2026-11-02 马棕油非换月日误标 FCPO2702）：
      · 价格接近、时间接近只说明「像」，不再足以认定主连与月份合约是同一条行情流。
      · 强、弱判据都增加独立指纹硬门槛：昨结相同或成交量指纹相同，至少满足一项；
        两项都冲突时返回「无法确认」，不写 ref_contract，前端「切月中」保持静默。
      · 马棕油实录：FCPO2702 与主连最新价仅差 0.163%，但昨结、成交量均不同；
        旧弱判据因此误锚，新逻辑拒绝。正常精确锚定与带昨结佐证的弱锚定保持不变。
  - 换月误报根治（v1.21，2026-10-30 原糖闪标 / 伦铅长亮 / 铁矿反复换月）：
      · _snap_gap_min 改用完整日期时刻的绝对差，删除 24 小时环绕：旧算法会把
        数日前的僵尸合约算成负分钟、把跨日近一天算成几分钟，新鲜度闸门因此失效。
      · 强判据不再「首个命中即停」：强、弱候选都按价格差、昨结差、成交量是否一致、
        时间差择优，近似近月不能抢在字段完全相同的真主力前面（铁矿 2611/2612 实录）。
      · 快照补成交量指纹；美铜月份合约与主连统一美分→美元，修掉单位不一致导致的不锚定。
      · 前端 v2.25 配套：「切月中」只由同源同请求的主连/锚合约证据确认，缺证据不猜。
  - 换月标签形态统一（v1.20，2026-10-28 用户要求）：
      · 「起始时间」列的换月提示从【整列「换月」大字】改为【主文字显示基准真身
        （昨结）+ 前端「换月」小标】，与「切月中」小标同款样式 ——
        主文字永远回答"基准是什么"（时间 / 昨结），小标永远回答"状态是什么"
        （换月=口径已修正、可信；切月中=口径混着、暂不可信）。
      · 语义分工：v1.15.1 起「换月」二字整列显示，但没说基准是昨结；统一后
        「昨结 [换月]」自解释。穿越成功行维持原时点 + 前端也亮「换月」小标
        （roll='fix' 行统一亮标，此前穿越成功行无任何提示）。
      · 改动点：ref='换月' → ref='昨结'（锚定法穿越失败 / v1.17 自检 / 旧通道
        三处）；过渡继承与续存继承两处把旧版 '换月' 值平滑迁移为 '昨结'。
        前端配套见 index.html v2.24（含对旧 data.json 里 ref='换月' 行的兼容显示）。
  - 「切月中」假阳性根治（v1.19，2026-10-27 结算翻页误报事故）：
      · 事故：v1.18 的 L1 昨结指纹假设「昨结是盘中常数」，只在单交易日内成立。
        每日结算翻页窗口（CME 北京约 06:00 Globex 重开、ICE 约 08:00-09:00 电子盘
        开盘后）昨结从上一交易日结算翻到本交易日结算，幅度 = 相邻两结算价之差 =
        真实行情量级（10-27 实测 NG +0.228% / CT 1.42%），超 0.1% 阈值即亮标 ——
        两例均「口径一致但昨结翻页」，涨跌幅其实全程干净。date 防线拦不住：新浪
        date 字段（f[12]）先于昨结值刷新，防线通过、值比对照常触发。
      · 修复：每行加写 ref_contract（锚合约代码，如 NG2701）。前端 v2.23 拿它经
        中转拉「锚合约昨结」，与同请求拉的「主连昨结」比对（同源同刻，结算翻页
        绝对同步）：相等 = 翻页假阳性静默不亮；不等 = 真口径切换才亮。比口径就比
        两个口径各自的昨结，判据回归口径本质。第二层证据缺失时回退第一层判定
        （保守亮标，宁可误报不可漏报）。
  - 换月拉锯期口径振荡根治（v1.18，2026-10-26 美豆粕事故）：
      · 事故：10-26 16:08 轮锚定 SM→SM2701 并完成换月修正（当时主连口径真是 2701，
        修正本身正确）；但 19:30 轮被 GitHub 丢弃（schedule 免费档常态），16:08~23:01
        之间无任何轮次跑锚定 —— 主连口径在 20:44 摆回 SM2612（昨结 346.10 与
        SM2612 精确相等，三证齐），页面起始价 2701 口径 337.67 vs 实时价 2612 口径
        338.70，涨跌幅虚高 +0.31%（真实约 -0.06%，方向反）。
      · 根因：锚定法只要在跑，多小的价差都能发现（判据是"同价同刻"的身份匹配，
        与两合约价差无关）；它不在跑（轮次间隙 / GitHub 丢任务），多大的价差都
        发现不了。换月拉锯期（10 月底豆粕 12月→1月移仓，两合约成交持仓咬得近）
        主连口径来回摆，摆动恰好落在轮次间隙就是盲区。
      · 修复三层（独立生效）：
        L1 昨结指纹：每行写 ref_prev（起始价口径合约的昨结算）+ ref_prev_date
           （该昨结的数据日期）。前端实时通道快照 f[7] 每 15 秒都返回主连昨结，
           与 ref_prev 同交易日比对，不等（>0.1%）= 口径脱节 → 页面「起始时间」
           列标「切月中」。轮次间隙的振荡从此 15 秒内可见（前端 v2.22 配套）。
           口径对应关系：锚定合约 = 起始价口径合约（正常取价走主连分时表 = 锚定
           合约口径；换月修正/续存后 close 也是锚定合约口径，自洽）。
        L2 锚定去抖：判出锚变化的品种，等 30 秒重拉快照二次锚定。两次一致才
           确认换月（正常走修正）；二次摆回旧锚 / 判不出 → 锚定结果按旧锚处理
           （contracts_now 改回旧锚，续存链/指纹链不断），本轮不触发换月修正。
           防的是"瞬时摆动误触发修正把起始价切到振荡口径"（宁可晚一轮，不切错）。
        L3 夜盘保险轮：fetch.yml 新增北京 20:45 预触发 cron（落地约 21:11-21:21），
           把夜盘断档从约 7 小时压到约 2.5 小时，同时赶在 21:00 夜盘看盘后不久
           完成一次重锚 + ref_prev 刷新。
  - 美股三行「同批对齐」（v2.18，2026-10-20 纳指滞留事故）：
      · 事故：07:45 --us-only 轮与 08:00 完整轮落地时，新浪 .IXIC 的 10-19 日线尚未落库，
        而 .INX / .DJI 已落库 → 表里标普/道指是 10-19 口径，纳指停在 10-16，
        并按 10-15→10-16 两根算出 -2.15%（实际 10-19 是 +1.11%）。
      · 成因：us_index_daily_bars 是单源单次请求，无重试、无备源；既有「防回退」只在
        本轮比上一版更旧时触发，"两新一旧"的同批不同步它管不到。
      · 修复：① 日线取数改多源 —— 新浪 3 次重试（4s / 8s 退避）+ 腾讯美股日K兜底 2 次；
              ② 新增 align_us_index_rows()：三行抓完比对日期，落后行按"本批最新日期"
                 定向重抓（want_last）；仍不齐则三行统一退到共同最新日
                 —— 宁可旧一天，也不让同一张表混两种口径（该行 note='滞后'）；
              ③ 主流程与 --us-only 两条路径都接入，对齐放在「防回退」之后（防止被拉回去）。
      · 腾讯备源实测：.INX / .DJI / .IXIC 收盘与新浪逐位一致
        （10-19：7690.73 / 51966.03 / 26430.89）。
  - 换月检测换引擎：主力合约锚定法（v1.16，用户方案，替代价格区间判据为主通道）：
  - 富时A50 回归（v2.19，2026-10-20）——v1.3 曾因"仅东财有源"移除；实测新浪 hf_CHA50CFD
    快照/MinLine/日K 全通（当时的判断不成立），按双窗口口径重新接入（见 a50_window）。
      · 原理：主连 hf_CL 的行情流就是当前主力合约的行情流，所以枚举候选月份合约
        快照（hf_CL + YYMM，本月起 6 个月窗口——实测美天然气主力跳 NG2701、
        美原糖跳 RS2703，跨多月换月真实存在，窗口窄了会漏），找与主连
        【同价且同刻】（快照 date+time 完全相同、价差 <=0.3%）者 = 当前主力合约。
      · 持久化：每轮把 {sym: 'CL2612'} 写进 data.json 顶层 contracts；
        下一轮比对，锚变了 = 换月（首轮回无锚只建锚，不动作）。
      · 修正两级：① 优先"穿越换月"——拉【新合约】自己的当日分时表，按原参考时点
        重新取价（新合约换月前也在交易，口径无缝连续，「起始时间」列保持原时点）；
        ② 分时取不到 → 参考价 := 新合约昨结算，起始时间列标「换月」。
        行字段 roll='fix'，页面「起始时间」列显示「换月」二字（不放涨跌幅小标，v2.17 用户要求）；跨轮续接时一并继承。
      · 与旧通道的关系：锚定法覆盖的品种（判得出当前主力）【不再走】v1.9/1.14/1.15
        的价格区间检测——旧判据依赖"当段分时表=同一合约"，换月点落在时段中段时
        该假设破裂（2026-10-17 WTI 事故：23:00 行 97.578 与 02:30 行 101.58 同轮
        相差 3.9%，区间被两个合约共同撑宽，双通道全部漏检）。锚定法判不出的品种
        才由旧通道兜底。
  - 换月检测补第二通道（v1.15，采纳同行评审）：
      · v1.14 只查【最新价】是否跑出当段分时表区间 —— 覆盖"分时表与快照切合约不同步"的瞬间；
        但真实事故（10-16 美燃油）不是这样：两个源**都已切到新合约**，失真的是【起始价】
        —— 它跨过换月线后被"续接继承"钉成了老合约价（close=4.834 / last=4.596 / 昨结 4.654），
        所以每轮都不触发。经复核，该案例属实。
      · 新增通道2 `rollover_suspect_close()`：起始价跑出当段表区间、且明显偏离昨结算。
        双阈值分级：偏离 >= 2.5% → 自动修正（roll='fix'）；1.5%~2.5% → 只记录嫌疑
        （roll='watch'，不动数值，避免把"跨时段继承的正确值"改错）。留痕字段：roll / roll_gap。
      · 新增 ROLLOVER_EXCLUDE：日橡胶 / 新加坡铁矿石 / 伦敦银现货 不参与通道2
        （它们的起始价有专门来源，不是当段分时表）。

  - 换月检测判据重写（v1.14）：
      · 新判据：**最新价是否跑到【当段分时表】的价格区间之外**（±0.5% 容差）。
        同一段分时表必然是同一个合约 → 最新价理应落在它的 [min,max] 内；
        跑出去就说明两个数据源切合约不同步 = 换月。
      · 为什么废掉旧判据：新浪日K在换月点附近【自身数据矛盾】（实测布伦特 10-02 那根
        "低>开"、伦铝 10-09 那根"高<开"），拿它当区间不可靠；而且"最近 2 根"
        会把换月前那根【老合约】包进来、把区间撑宽 → 系统性漏检（回测 2/4 漏检）。
      · 新增手工覆盖表 ROLLOVER_OVERRIDE（自动检测失灵时按品种强制按换月处理）。
      · 修正动作不变：参考价 := 昨结算；起始时间列标「换月」。
      · 保护：分时表点数 < 3、区间幅度 < 0.2%、或表末根距今 > 30 分钟（时段已滚动）时不判。

v1.13 更新（2026-10-16 · 海鸥工作区）：
  - 美原糖改为与所有品种统一口径：**基准 = 国内 15:00 收盘时刻的价**。
    原糖 15:00 那一刻没有成交（它 15:30 才开盘）→ day 档取"15:00 之后的第一笔"（≈它今天开盘价），
    时间跨度与其他品种一致；不再退到今晨 01:00 的收盘价（跨 14 小时空档），也不再走日K。
    分时表滚出该笔时由 v1.8 继承机制按同 ref 顶住。

v1.12 更新（2026-10-16 · 海鸥工作区）：
  - 美原糖基准修正（用户口径）：基准取【国内对应品种最近一次收盘时刻】的价，不跟外盘自己的收盘走。
    国内糖（郑糖）收盘时刻：日盘 15:00、夜盘 23:00；原糖自身时段 15:30 → 次日 01:00，
    所以白档（10:15/11:30/15:00）它一律没有价 → 统一退到"最近一个已收盘的 23:00"。
    **删掉**原来"退到它自己 01:00 收盘的日K价"那条路径（那是外盘自己的收盘时刻，不是国内的，用户否掉）。
    原糖在分时表取不到时由 v1.8 继承机制按同 ref 顶住。
    记住这条总口径：**基准 = 国内最近一次对应品种收盘时刻的价**；只有外盘在那个时刻已经收盘
    （如日胶 14:50 收、节点 15:00）才用它自己的收盘价顶上。
  - 品种改名（用户要求，只改显示名，新浪/东财代码一律不动）：
      美黄豆粉 → 美豆粕、美黄豆油 → 美豆油、美国棉花 → 美棉花、美国天然气 → 美天然气
    前端匹配表（NAME2CODE）已同步。改名后第一轮会与上一版名字对不上，
    等于放弃一次继承机会；若恰逢"该品种本轮取不到价"，会显示一次"缺"，下一轮即恢复。

v1.11 更新（2026-10-16 · 海鸥工作区）：
  - 日橡胶基准修正：day 档（15:00 基准）改用"今天日K那根的收盘价"（= 日盘 14:50 收盘价）。
    该品种 14:50 收盘且成交极稀疏，分时表在收盘前常已无成交（实测最后一笔只到 14:11），
    原规则会取到 14:11 的价；而日K"今天"那根的 close 才是真实收盘价（夜盘 16:00 开盘后也不变）。
    「起始时间」列随之如实显示 14:50。仅此一品种、仅 day 档改动，其余数值口径不变。

v1.10 更新（2026-10-16 · 海鸥工作区）：
  - 新增两个【说明性】字段，数值口径零改动（close/last/chg/pct 与 v1.9.2 完全一致）：
      ref_actual = 该行基准价实际取自哪一笔分时的时刻，如 "10-16 10:23"
      gap_min    = 该笔时刻与本档位标称节点相差的分钟数，如 67
    背景：稀疏品种（美豆粕 / 伦锡 / 伦铅 / 天然气…）在档位节点附近没有成交，
    实际取的是更早的最后一笔，而页面「起始时间」列显示的是标称节点 ——
    看起来精确、实际模糊，拿它去分钟图上反查会对不上。这两个字段供前端如实显示。
  - 继承（v1.8 续接）、换月修正行过渡继承（v1.9.1）时一并继承这两个字段；
    换月修正行置空（修正值来自"昨结算"，不对应任何一笔分时）。
  - 文件末尾新增一行统计打印，便于日志里直接看到偏移情况。

v1.9.2 更新（2026-10-16）：
  - 新增「10:15 档预轮等待」：GitHub 定时任务实测稳定延迟 26~36 分钟执行，
    原 10:17 轮实际要 10:4x 才跑，赶不上 10:30 前参考。为此在 fetch.yml 新增
    北京 09:50 / 09:55 两条预触发 cron（把排队延迟吃进触发点）。
    本脚本配套：若本轮执行时间落在 09:46:05 ~ 10:16:05 之间（即预轮提前落地），
    等待到 10:16:05 再继续 —— 否则 10:15 的基准价尚未产出，会取到错误参考价。
    （仅在上述窗口生效，不影响其它任何轮次。）

v1.9.1 更新（2026-10-16）：
  - 换月修正的起始时间标注由「昨结」改为「昨结 换月」（提醒更醒目，用户要求）。
  - 新增「换月修正行过渡期兜底继承」：某行上轮被换月修正（note 含"换月"）后，
    在下一轮取到新值之前，若遇取不到价且 ref 匹配失败，沿用其修正值（连 ref 一并沿用），
    不再跌回"缺"（覆盖场景：修正当天的手动 Run、或任何中间轮次）。

v1.9 更新（2026-10-16）：
  - 新增「换月检测」：主连换月时，若参考时点落在换月前（参考价=老合约），
    而行情已切到新合约，页面涨跌幅会失真（例：10-16 美燃油 老合约 4.834
    vs 新合约 4.596，显示假跌 -4.9%，实际约 -1.3%）。
    双条件同时满足才修正（防误伤正常大波动日）：
      ① 参考价与快照"昨结算"（当前合约）偏离 > 2%；
      ② 参考价不在最近 2 根日K的 [min(low), max(high)] 区间内（±0.5% 容差）。
    修正动作：参考价 := 昨结；起始时间列标注「昨结」；note 记「换月」。
    （美铜日K为美分口径，检测时按 SINA_CENT_TO_DOLLAR 统一换算。）
    【v1.31 注：该符号已删除（v1.24 起即为空 set）；单位口径防护现由
      guard_close_caliber() 的 ×100 / ÷100 通用还原承担。本行仅作历史记录。】

v1.8 更新（2026-10-16）：
  - 新增「取不到价时的续接」：某品种本轮取不到参考价（close 仍为空）时，
    从上一版 data.json 继承【同一参考时点（ref 相同）】的旧值，不再把上一轮
    已取到的好数据覆盖成空。解决场景：轮次跑在"分时时段切换"之后
    （CME 纽约盘 06:00 切换、ICE/CBOT/LME 08:00 切换，旧时段数据被顶掉），
    如 05:50 轮常被 GitHub 排队延迟到 06:05+，导致 WTI/黄金/白银/铜/燃油/天然气
    集体丢参考价。美股三指数接口失败时按名称整体沿用上一版（避免清空）。
  - 新增 --us-only 轻量模式：只重取美股三行（3 个请求、约 10 秒），
    供清晨 07:45 轮"美股日线定格"用（新浪美股日K更新晚于 05:30 判据，
    05:35/05:50 轮拿不到新日线，靠白天轮次补太晚）。其他行与 generated_at 不动；
    美股行无变化时不写文件、不产生提交。

v1.7 更新（2026-10-15）：
  - 新增白天两档参考时点（配套国内日盘作息）：10:15 档（10:15-11:30，含 10:15 休息段；
    10:30 开盘后不切换、连续对比到 11:30）与 11:30 档（11:30-15:00，含午休段）。
    仅交易日生效，非交易日回落 night。
  - data.json 新增 title 字段（各档页面标题），前端优先使用（旧前端自动回落原逻辑）。
  - 原油双档合并条件由「day 模式」放宽为「非 night 模式」（白天两档同样显示单行）；
    夜盘双行时名称不再带「(23:00)/(02:30)」组标记（区分由"起始时间"列呈现）。
  - 美原糖「起始时间」标签修正放宽到白天两档（mode != night 时均显示"最近时段收盘 01:00"，
    与 v1.5 的 day 档口径一致）；马棕等其他品种维持名义档位时点显示。

v1.6 更新（2026-10-15）：
  - rows 每行新增 code 字段（新浪 hf_ 代码，如 "hf_GC"），供网页端直连腾讯行情
    （qt.gtimg.cn）拉取实时最新价时做品种匹配。腾讯行情与新浪同数据体系、
    字段协议一致（实测同一秒数值一致），且响应带 CORS 头、无 Referer 防盗链，
    浏览器可直接获取；新浪官方接口有防盗链，网页端无法直连。

v1.5 更新（2026-10-15）：
  - 美原糖（时段 15:30 → 次日 01:00）参考价标签修正：day 模式（16:50/20:50 轮，
    时段进行中）下参考 = 前一（时段）01:00 收盘价，标签同步显示该收盘时刻
    （如 "10-15 01:00"，跨周末由日K日期推算、自动正确），不再误标"今日 15:00"。
  - 9:00/12:50 轮（时段已收）：参考 = 前一晚 23:00、最新价 = 01:00 收盘价（冻结），维持不变。
  - 日K读取函数升级为返回 (日期, 收盘价)：`sina_dailyk_closed_bar()`。

v1.4 更新（2026-10-15）：
  - 移除"东财 vs 新浪"两源差异比对（※ 标记逻辑）：两源合约口径本就不同，
    在东财偶发放行时会产生误导性 ※（天然气/豆粉曾差 5%~18%）。现东财仅作兜底。
  - 新增日橡胶（RSS3）夜盘 16:00 开盘后的兜底：用日K"今天"那根（当日日盘收盘价）。
  - 修复原糖日K 兜底取值：排除"今天"那根（含进行中的夜盘），改取"昨天"收盘。

v1.3 更新（2026-10-15）：
  - 美股指数（标普/道指/纳指）口径修正为"最近一个收盘价 vs 更早一个收盘价"
    （两个收盘价相差 1 个交易日，如 10-14 收 vs 10-13 收），不再用当日开盘价做基准；
    "收盘价"列=更早一个收盘价，"最新价"列=最近一个收盘价。与行情站常见口径一致。
  - 移除 富时A50：该品种仅东财有源（现被限流），新浪/腾讯/雪球等均无覆盖，
    按用户指示删除（页面 25 个品种全部不依赖东财，稳定性拉满）。
  - 美股指数不再使用 ES/YM/NQ 期货快照（sina_code 已清零），日K 接口失败时显示"缺"。

v1.2 更新（2026-10-15）：
  - 修复"星号（※）大偏差"根因：参考价（新浪）与现价（东财）跨源混用，
    两源的连续/主力合约选择不一致（天然气差 18%、豆粉差 5%，已用腾讯源交叉验证）。
    现改为：现价也优先新浪快照（与参考价同源），东财仅作兜底；两源差 >0.5% 仍标 ※。
  - 美股指数（标普/道指/纳指）改为"最近一根已收盘日线"口径：
    展示该日线的 开盘价→收盘价 对比涨跌，全天不随盘中波动
    （如美东 10-14 日线：北京 10-14 晚开盘 → 10-15 早收盘，收盘后即定格）。
    "收盘价"列=该日线开盘价（对比基准），"最新价"列=该日线收盘价，
    时间区间列标注如 "10-14美"。数据源：新浪美股日K（.INX/.DJI/.IXIC）。
  - 富时A50 维持原逻辑（新浪无此品种数据源，仅东财有）。

v1.1 更新（2026-10-15）：
  - 新增新浪"当日分时"数据源（GlobalFuturesService.getGlobalFuturesMinLine）
    作为参考价主源。原因：东财 K 线接口对云端（尤其 GitHub 海外 IP）限流严重，
    实测一轮 24 个品种只成功 3 个；新浪分时实测覆盖 23/24 个品种，
    且与新浪快照价格口径完全一致（同一数据体系）。
  - 参考价优先级：新浪分时（主）→ 东财 K 线（兜底）。
  - 当前价优先级：东财快照 → 新浪快照 → 新浪分时末根（新增第三兜底）。
  - 美铜（hf_HG）新浪分时价格需美分→美元换算（与快照换算保持同口径）。
  - 伦铅接入新浪源（symbol=PBD）；美原糖加日K 昨收兜底（15:30 开盘后旧时段数据被顶掉）。

v1.0（2026-10-14）：
  从本机版 v1.7 移植核心逻辑：时间统一 UTC+8；结果直接写 data.json；
  不做轮内重试补拉，每轮由 Actions 定时重跑，失败品种下一轮自动补。
"""
import os, sys, json, time, re, random, math, tempfile
import urllib.request, urllib.parse
from datetime import datetime, timedelta, timezone

# ---------------- 北京时间（服务器是 UTC，必须显式换算） ----------------
CN_TZ = timezone(timedelta(hours=8))
def now_cn():
    return datetime.now(CN_TZ).replace(tzinfo=None)

# ---------------- 品种表（与 v1.7 完全一致，用户手排顺序勿动） ----------------
# v1.13: 品种改名对照（旧名 → 新名）。**只用于继承上一版 data.json 时兼容旧名**，
#   保证改名后的第一轮照样能继承到值，不会出现一次"缺"。
NAME_ALIAS_MAP = {
    '美黄豆粉': '美豆粕',
    '美黄豆油': '美豆油',
    '美国棉花': '美棉花',
    '美国天然气': '美天然气',
}

# v1.14: 手工换月覆盖表 {品种名: True} —— 自动检测失灵时，把品种名填进来即可强制按换月处理
#   （基准 := 昨结算，起始时间列标「昨结 换月」）。
# v1.31（D-10）限制说明：它【只被遗留通道咨询】，因此对【已锚定】的品种无效
#   （锚定法成功的品种在遗留通道开头就被 `sym in contracts_now` 跳过）。
#   应急时若需强制处理已锚定品种，得先让锚定失败，或改用 ROLLOVER_NO_CONTRACT
#   把品种整体摘出换月流程。默认留空。
ROLLOVER_OVERRIDE = {}

# v1.15: 明确【不参与】"起始价换月检测"的品种 —— 它们的起始价有专门来源，不是当段分时表：
#   日橡胶（day 档取当天日K收盘价）、新加坡铁矿石（可能走日K兜底）、伦敦银现货（可能走 5 日线兜底）。
#   少了这张表，它们会被误判成换月。
ROLLOVER_EXCLUDE = {
    '日橡胶': True,
    '新加坡铁矿石': True,
    '伦敦银现货': True,
}

# v1.27（2026-12-04）：【无月份合约】的品种 —— 现货/指数CFD 等。
#   它们没有"新合约"可换，任何换月判定对它们恒为误报，且误报会把起始价改成
#   「昨结算」，使涨跌幅口径与同表其它行不可比。
#
#   事故实录（2026-12-04 13:30 轮，m1130 档）：
#     · 伦敦银现货 hf_XAG 是【现货白银】，新浪对 hf_XAG2612 / 2701 / 2702 / 2703
#       全部返回空串 → sina_active_contracts 永远锚不出主力 → 不进 contracts_now；
#     · 因此 v1.16 锚定法 / v1.17 续存自检都碰不到它，但【遗留通道1】不受
#       ROLLOVER_EXCLUDE 约束（该表只接在通道2 上，rollover_suspect 根本没有
#       exclude 形参）；
#     · 当日银价单边跌 5.5%，新浪分时表比快照滞后 5~29 分钟 → 快照最新价跌穿
#       分时表区间 → 通道1 误判换月（max_age_min=30 这道闸门只差 0.3 分钟没拦住）；
#     · 后果：起始价从 11:30 的真实成交价 44.621 被改成昨结 45.90，
#       涨跌幅从 -2.49% 变成 -4.66%（夸大 1.9 倍），且与同表其它行（比 11:30）
#       口径不同 —— 这是会直接导致误判的错误统计结果。
#
#   与 ROLLOVER_EXCLUDE 的区别：
#     · ROLLOVER_EXCLUDE = 起始价来源特殊（不是当段分时表），只该排除"拿分时表
#       区间当判据"的通道，但仍需保留锚定法等真实换月信号（如铁矿 FEF2611→2612）；
#     · ROLLOVER_NO_CONTRACT = 根本没有月份合约，【所有】换月通道都不适用。
ROLLOVER_NO_CONTRACT = {
    '伦敦银现货': True,
}

# v1.29: 锚多久未被 contracts_now 确认就算僵尸（见主流程「僵尸锚剔除」）。
#   真实换月期间旧合约通常在数日内仍有报价/仍被锚定；超过一周未确认的锚
#   基本可判定为死合约残留。取 7 天：保守，宁可晚剔除也不误删刚换月的锚。
ZOMBIE_ANCHOR_DAYS = 7


def is_same_price(a, b):
    """v1.30（D-06）：两个价格是否实质相同（含浮点误差）。

    v1.25 的「同值不误标」修复原本【只】在 v1.17 自检路径里；v1.16 穿越与
    遗留通道都缺这道守卫 —— 数值没变却写 roll='fix' / note='换月'，正是
    2026-11-26 铁矿 89.42 误标的同一机制（当时 close 与重新取到的价相同，
    日K 只是覆盖不全，却被打上换月标）。
    """
    if a is None or b is None:
        return False
    return math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-9)


# v1.30（D-07）：穿越价距原参考时点的最大允许间隔（小时）。
#   原实现用 allow_stale=True 完全绕过 gap 检查，且未应用遗留通道的
#   max_age_min / min_span 闸门 —— 新合约分时表只有一根几天前的 bar 也能产出
#   "穿越"价，ref 保持标称时点而 ref_actual/gap_min 暴露真实偏移（可达上千分钟）。
#   穿越的价值是"口径无缝连续"，前提是那个时点附近【真有成交】。
#   取 26 小时与 ref_price_from_bars 的 max_gap_hours 对齐：正常穿越的取价笔
#   就在参考点附近（分钟级），超过 26 小时说明拿的是无关时点的价。
CROSS_MAX_GAP_HOURS = 26


def cross_gap_too_far(ref_dt, hit_dt):
    """v1.30（D-07）：穿越取价笔是否离原参考时点太远（太远则不算"穿越"）。"""
    if ref_dt is None or hit_dt is None:
        return False
    return abs((ref_dt - hit_dt).total_seconds()) / 3600.0 > CROSS_MAX_GAP_HOURS


def _ref_slot(ref):
    """v1.29: 从 ref 文本提取档位（HH:MM）；无法解析返回 None。

    用于区分同名同 code 的多档行（原油 23:00 / 02:30）。
    """
    _m = re.match(r'^\d{2}-\d{2} (\d{2}):(\d{2})$', ref or '')
    return f'{_m.group(1)}:{_m.group(2)}' if _m else None


def is_no_contract(name):
    """v1.27: 该品种是否没有月份合约（现货等）。

    若是：任何换月判定/修正/继承对它都不适用 —— 没有"新合约"可换，
    把它按换月处理只会把起始价改成昨结算，制造错误统计结果。
    """
    return bool(ROLLOVER_NO_CONTRACT.get(name))


# v1.28（2026-12-04）：起始价【来源口径】表 —— 仅作口径元数据记录。
#
#   曾考虑按口径让 v1.17 自检跳过非 intraday 品种（filter-auditor D-03 建议），
#   【实测否决】：
#     · 新加坡铁矿石 —— 既有回归测试 test_real_contract_price_difference_still_fixes
#       明确断言它必须参与自检，且 v1.25 修复本身就是铁矿 89.42 同值误标事件；
#       跳过自检 = 丢掉已验证有效的保护。
#     · 日橡胶 day 档取【当天】日K收盘价，收盘价必然落在该日K的 [low, high] 内，
#       自检本就不会误伤；跳过它同样只是丢掉保护。
#   真正的自检隐患是 D-04（无最小跨度守卫 / 不校验参考点覆盖），已在
#   month_kline_range 与自检调用处修复，见 v1.28 注释。
#
#   保留本表作为口径文档，供后续排查与前端 tooltip 使用；不参与任何判定分支。
CLOSE_CALIBER = {
    '日橡胶': 'dailyk_close',
    '新加坡铁矿石': 'dailyk_open',
    '伦敦银现货': 'spot',
    '富时A50': 'window',
}


def ref_point_covered(ref_dt, first_date, last_date):
    """v1.28（D-04 ②）：参考点是否真落在日K覆盖范围内。

    v1.17 自检的判据是「参考价必须落在主力月份合约最近 n 根日K的
    [min(low), max(high)] 内」，其前提是【参考时点本来就在这 n 根日K覆盖的
    时段里】。原实现只校验最新一根的年龄，从不校验这一前提。

    night_ref_point 可返回最多 20 天前的参考点 —— 此时参考价必然落在最近 2 根
    日K区间之外，原实现会无条件触发自检，把老时点的价"修正"成当前价。

    ref_dt 无法解析（None）时无从校验 → 放行，与既有"宁漏检不误伤"取向一致。
    """
    if ref_dt is None:
        return True
    return first_date <= ref_dt.date() <= last_date


def guard_close_caliber(close, last, tag='', fallback_last=None):
    """v1.28: 写起始价前的【统一】口径护栏 —— v1.23 美铜 -99% 事故的根治。

    事故复盘：2026-11-16 美铜穿越取 HG2703 分时返回美分未换算 → 起始价 618.873
    → 对美元最新价 6.17 算出 -99%，且污染值经续存继承逐轮复制两天不自愈。

    v1.23 只给「穿越」分支加了 25% 护栏。退化昨结分支与 v1.17 续存分支写值时
    **完全没有护栏** —— 同样的事故只要落在 last 或 ps 上就仍可复现。

    规则：偏离 last > 25% = 口径污染。先试 ×100 / ÷100 还原（v1.24 美铜
    美分↔美元迁移）；都还原不了 → 拒绝写入。
    正常换月两合约价差远小于 25%，此阈值不误伤真换月。

    返回 (value, ok)。ok=False 时调用方【必须放弃本次修正、保留原值】——
    宁可显示原值，不可显示错值。

    v1.31（D-11）：last 缺失（两个快照源都失败）时原本【直接放行】—— 护栏
      恰好在最需要它的时候失效。改为改用 fallback_last（通常是该合约昨结）
      校验；两者都缺才真正无从校验、保守放行。
    """
    if close is None:
        return close, True
    _ref = last if (last is not None and last > 0) else fallback_last
    if _ref is None or _ref <= 0:
        return close, True          # 确实无从校验 → 保守放行
    if abs(close - _ref) / _ref <= 0.25:
        return close, True
    if abs(close * 100.0 - _ref) / _ref <= 0.25:
        return close * 100.0, True
    if abs(close / 100.0 - _ref) / _ref <= 0.25:
        return close / 100.0, True
    return close, False

VARIETIES = [
    ('WTI原油(23:00)',    'M23',   '102.CL00Y',  'hf_CL'),
    ('WTI原油(02:30)',    'M0230', '102.CL00Y',  'hf_CL'),
    ('布伦特原油(23:00)',  'M23',   '112.B00Y',   'hf_OIL'),
    ('布伦特原油(02:30)',  'M0230', '112.B00Y',   'hf_OIL'),
    ('美黄金',       'M0230', '101.GC00Y',  'hf_GC'),
    ('美白银',       'M0230', '101.SI00Y',  'hf_SI'),
    ('伦敦银现货',    'M0230', None,         'hf_XAG'),
    ('伦铝',        'M01',   '109.LALT',   'hf_AHD'),
    ('伦锌',        'M01',   '109.LZNT',   'hf_ZSD'),
    ('伦镍',        'M01',   '109.LNKT',   'hf_NID'),
    ('伦锡',        'M01',   '109.LTNT',   'hf_SND'),
    ('美铜',        'M01',   '101.HG00Y',  'hf_HG'),
    ('伦铜',        'M01',   '109.LCPT',   'hf_CAD'),
    ('伦铅',        'M01',   '109.LLDT',   'hf_PBD'),  # v1.1: 新浪伦铅代码 PBD
    ('美燃油',       'M23',   '102.HO00Y',  'hf_HO'),
    ('美天然气',      'M23',   '102.NG00Y',  'hf_NG'),
    ('美大豆',       'M23',   '103.ZS00Y',  'hf_S'),
    ('美豆粕',       'M23',   '103.ZM00Y',  'hf_SM'),
    ('美豆油',       'M23',   '103.ZL00Y',  'hf_BO'),
    ('美原糖',       'M23',   '108.SB00Y',  'hf_RS'),
    ('美棉花',       'M23',   '108.CT00Y',  'hf_CT'),
    ('马棕油',       'M23',   '110.MPM00Y', 'hf_FCPO'),
    ('新加坡铁矿石',  'M23',   None,         'hf_FEF'),
    ('日橡胶',       'M23',   '111.JRU00Y', 'hf_RSS3'),
    ('标准普尔',     'M23',   '100.SPX',    None),   # v1.3: 走美股日K口径
    ('道琼工业',     'M23',   '100.DJIA',   None),   # v1.3: 走美股日K口径
    ('纳斯达克',     'M23',   '100.NDX',    None),   # v1.3: 走美股日K口径
    # v2.19: 富时A50（SGX，用户要求倒数第4）。组 A50 = 独立双窗口（09:30 前对比昨日 15:00 /
    # 11:30-13:00 对比今日 11:30），窗口外整行隐藏。无东财 secid —— 东财 104.CN00Y 是
    # "期指当月连续"拼接口径，与新浪 hf_CHA50CFD 的主连行情不同源，混用会出假涨跌。
    # 参考价兜底链全部走新浪系（分时 / 日K / 继承）。
    ('富时A50',      'A50',   None,         'hf_CHA50CFD'),
]
GROUP_CLOSE = {'M23': (23, 0), 'M01': (1, 0), 'M0230': (2, 30)}
GROUPS = ['M23', 'M01', 'M0230']
# v2.19: 富时A50 走 A50_GROUP 专属双窗口（a50_window），不进 GROUPS（无固定收盘节点）
INDEX_SECIDS = {'100.SPX', '100.DJIA', '100.NDX'}
# v1.2: 美股指数 → 新浪美股日K symbol（展示"最近一根已收盘日线"的开盘→收盘）
US_INDEX_MAP = {'100.SPX': '.INX', '100.DJIA': '.DJI', '100.NDX': '.IXIC'}
# v2.18: 美股三指数的名称集合 / 名称反查 secid / 腾讯备源符号
US_INDEX_NAMES = {'标准普尔', '道琼工业', '纳斯达克'}
US_INDEX_SECID_BY_NAME = {name: sid for name, group, sid, sina_code in VARIETIES
                          if sid in US_INDEX_MAP}
TX_SYMBOL_BY_SINA = {'.INX': 'usINX', '.DJI': 'usDJI', '.IXIC': 'usIXIC'}

# ---------------- HTTP ----------------
SINA_HEADERS = {'Referer': 'https://finance.sina.com.cn',
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
EM_HEADERS = {'Referer': 'https://quote.eastmoney.com',
              'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
TX_HEADERS = {'Referer': 'https://gu.qq.com/',
              'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}

def http_get(url, headers, enc='utf-8', timeout=15):
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode(enc, errors='replace')

def em_get(url, timeout=15):
    """东财请求：云端串行 + 1.5s 间隔 + 抖动，尽量温和"""
    time.sleep(1.5 + random.uniform(0, 0.6))
    return http_get(url, EM_HEADERS, timeout=timeout)

def em_get_retry(url, tries=2):
    last = None
    for i in range(tries):
        try:
            return em_get(url)
        except Exception as e:
            last = e
            if i < tries - 1:
                time.sleep(6)
    raise last

# ---------------- 快照（当前价） ----------------
def em_snapshot(secids):
    out = {}
    u = ('https://push2.eastmoney.com/api/qt/ulist.np/get?secids=' + ','.join(secids)
         + '&fields=f2,f12,f14,f18&fltt=2')
    d = json.loads(em_get_retry(u))
    for r in (d.get('data') or {}).get('diff') or []:
        code, last, prev = r.get('f12'), r.get('f2'), r.get('f18')
        _last = float(last) if isinstance(last, (int, float)) else None
        _prev = float(prev) if isinstance(prev, (int, float)) else None
        # v1.24: 东财美铜是美元/磅（6.01），对外统一美分/磅 → ×100。
        if secid_of_em_code(code) in EM_CENT_SECIDS:
            _last = _last * 100.0 if _last is not None else None
            _prev = _prev * 100.0 if _prev is not None else None
        out[code] = {'last': _last, 'prev_settle': _prev}
    return out

def secid_of_em_code(code):
    """东财 f12 只给代码（如 HG00Y），补回 secid 形态供白名单比对。"""
    for s in EM_CENT_SECIDS:
        if s.split('.')[-1] == code:
            return s
    return None

# v1.31（D-10）：SINA_CENT_TO_DOLLAR / CENT_UNIT_SYMS 已删除 ——
#   前者 v1.24 起就是空 set、只在注释里被提及；后者零引用。
#   单位口径防护现由 guard_close_caliber() 的 ×100 / ÷100 通用还原承担
#   （v1.28），不需要品种白名单。
# v1.24（2026-11-16 用户要求）：美铜对外报价统一用【美分/磅】（600 多），
#   与新浪 K 线页 / 国内行情软件一致。此前全链路换算成美元/磅（6 块多），
#   与 K 线页长期对不上。
#   各源原始单位（实测 2026-11-16）：
#     · 新浪快照 hf_HG / 月份合约   → 美分/磅（610.87）  ⇒ 原值直用，不再 ÷100
#     · 新浪分时 minLine            → 美分/磅（610.883） ⇒ 原值直用，不再 ÷100
#     · 新浪日K                     → 美分/磅（610.950） ⇒ 本来就是美分
#     · 腾讯 qt.gtimg.cn            → 美分/磅（610.87）  ⇒ 前端原值直用
#     · 东财快照 101.HG00Y / 5分钟K → 美元/磅（6.0135）  ⇒ 入口处 ×100 转美分
#   内部所有比较、阈值、自检都按美分口径，比例类阈值（25% 等）不受影响。
EM_CENT_SECIDS = {'101.HG00Y'}   # 东财源为美元/磅、需 ×100 转美分的 secid

def sina_snapshot(codes):
    out = {}
    if not codes:
        return out
    u = 'https://hq.sinajs.cn/list=' + ','.join(codes)
    txt = http_get(u, SINA_HEADERS, enc='gbk')
    for line in txt.strip().split('\n'):
        m = re.search(r'hq_str_(\w+)="([^"]*)"', line)
        if not m:
            continue
        code, body = m.group(1), m.group(2)
        f = body.split(',')
        if len(f) > 13 and f[0]:
            try:
                prev = float(f[7]) if f[7] else None
            except ValueError:
                prev = None
            try:
                volume = float(f[9]) if f[9] else None   # f[9]=持仓量（与新浪日K position一致），身份辅助指纹
            except (ValueError, TypeError):
                volume = None
            try:
                last = float(f[0])
            except (ValueError, TypeError):
                continue               # 单条坏记录只跳过自己，不拖垮整批快照
            # v1.24: 美铜改全链路美分/磅 —— 新浪快照本来就是美分，不再 ÷100 转美元。
            # （旧版 v1.21 这里 ÷100，是"页面显示美元/磅"时代的归一；口径已反转。）
            out[code] = {'last': last, 'prev_settle': prev, 'volume': volume,
                         'time': f[6], 'date': f[12]}
    return out

# ---------------- K线（参考价，东财兜底通道） ----------------
def em_kline5(secid):
    """东财5分钟K（最近约7天）→ [(datetime, close)]，北京时间"""
    u = ('https://push2his.eastmoney.com/api/qt/stock/kline/get?secid=' + secid
         + '&fields1=f1,f2,f3&fields2=f51,f52,f53,f54,f55,f56&klt=5&fqt=0'
           '&beg=0&end=20500101&lmt=300')
    d = json.loads(em_get_retry(u, tries=1))   # 不重试：本轮失败下一轮定时补
    out = []
    _scale = 100.0 if secid in EM_CENT_SECIDS else 1.0   # v1.24: 东财美铜美元→美分
    for k in (d.get('data') or {}).get('klines') or []:
        p = k.split(',')
        try:
            out.append((datetime.strptime(p[0], '%Y-%m-%d %H:%M'), float(p[2]) * _scale))
        except (ValueError, IndexError):
            continue
    return out

def sina_5day_minline(symbol):
    u = ('https://stock2.finance.sina.com.cn/futures/api/openapi.php/'
         'GlobalFuturesService.getGlobalFutures5MLine?symbol=' + symbol)
    txt = http_get(u, SINA_HEADERS)
    obj = None
    s = txt.lstrip()
    if s.startswith('{'):
        obj = json.loads(s)
    else:
        m = re.search(r'\((\{.*\})\)', txt, re.S)
        if m:
            obj = json.loads(m.group(1))
    data = ((obj or {}).get('result') or {}).get('data') or {}
    days = data.get(symbol) if isinstance(data, dict) else None
    out = []
    if not isinstance(days, list):
        return out
    for day in days:
        if not isinstance(day, list) or not day:
            continue
        try:
            base = datetime.strptime(day[0][0], '%Y-%m-%d')
        except (ValueError, IndexError, TypeError):
            continue
        cur_date, prev_t = base, None
        for i, e in enumerate(day):
            if i == 0:
                tstr = price = None
                for j, f in enumerate(e):
                    if re.match(r'^\d{2}:\d{2}$', str(f)):
                        tstr = f
                        price = e[j + 1] if j + 1 < len(e) else None
                        break
                if tstr is None or price is None:
                    continue
            elif len(e) >= 2:
                tstr, price = e[0], e[1]
            else:
                continue
            try:
                hh, mm = int(tstr[:2]), int(tstr[3:5])
                p = float(price)
            except (ValueError, IndexError):
                continue
            if prev_t and tstr < prev_t:
                cur_date = cur_date + timedelta(days=1)
            prev_t = tstr
            out.append((cur_date.replace(hour=hh, minute=mm), p))
    out.sort(key=lambda x: x[0])
    return out

def sina_minline_today(symbol):
    """新浪"当日分时"（当前交易时段，含时间戳）→ [(datetime, price)]，北京时间。
    v1.1：这是参考价主源。该接口覆盖全部外盘品种（除伦铅），
    与新浪 hf_ 快照同数据体系，价格口径一致。"""
    u = ('https://stock2.finance.sina.com.cn/futures/api/openapi.php/'
         'GlobalFuturesService.getGlobalFuturesMinLine?symbol=' + symbol
         + '&callback=var%20d=')
    txt = http_get(u, SINA_HEADERS)
    m = re.search(r'\((\{.*\})\)', txt, re.S)
    if not m:
        return []
    obj = json.loads(m.group(1))
    data = (obj.get('result') or {}).get('data') or {}
    arr = data.get('minLine_1d') if isinstance(data, dict) else None
    out = []
    if not isinstance(arr, list) or not arr:
        return out
    day = arr[0][0] if isinstance(arr[0], list) and len(arr[0]) >= 6 else None
    fallback_date, prev_clock = None, None
    try:
        fallback_date = datetime.strptime(day, '%Y-%m-%d') if day else None
    except (ValueError, TypeError):
        pass
    for i, e in enumerate(arr):
        if not isinstance(e, list) or len(e) < 2:
            continue
        first = i == 0 and len(e) >= 6
        pidx = 5 if first else 1
        clock = str(e[4] if first else e[0])
        try:
            p = float(e[pidx])
        except (ValueError, IndexError, TypeError):
            continue
        ts = e[-1] if isinstance(e[-1], str) and re.match(r'^\d{4}-\d{2}-\d{2} ', e[-1]) else None
        if ts:
            try:
                hit = datetime.strptime(ts[:16], '%Y-%m-%d %H:%M')
            except ValueError:
                continue
            out.append((hit, p))
            fallback_date = hit.replace(hour=0, minute=0)
        elif fallback_date is not None and re.match(r'^\d{2}:\d{2}$', clock):
            # 无行内时间戳的旧格式：时钟倒退说明跨午夜，不能一直钉在表头日期。
            if prev_clock is not None and clock < prev_clock:
                fallback_date += timedelta(days=1)
            hh, mm = int(clock[:2]), int(clock[3:5])
            out.append((fallback_date.replace(hour=hh, minute=mm), p))
        if re.match(r'^\d{2}:\d{2}$', clock):
            prev_clock = clock
    # v1.24: 美铜改全链路美分/磅 —— 新浪分时本来就是美分，不再 ÷100 转美元。
    # （旧版 v1.23 这里 ÷100，是"页面显示美元/磅"时代的归一；口径已反转。）
    out.sort(key=lambda x: x[0])
    return out

def sina_fef_dailyk():
    u = ('https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20d=/'
         'GlobalFuturesService.getGlobalFuturesDailyKLine?symbol=FEF')
    txt = http_get(u, SINA_HEADERS)
    m = re.search(r'\((\[.*\])\)', txt, re.S)
    return json.loads(m.group(1)) if m else []

def sina_dailyk_closed_bar(symbol, now, exclude_today=False):
    """v1.5: 新浪日K中"已收盘"的最后一根 → (日期str, 收盘价)；无则 (None, None)。
    exclude_today=False: 取日期 <= 北京今天的最后一根（如日橡胶：夜盘归次日，"今天"那根=当日日盘已收）；
    exclude_today=True:  取日期 <  北京今天的最后一根（如原糖："今天"那根含进行中的夜盘，不可用）。"""
    u = ('https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20d=/'
         f'GlobalFuturesService.getGlobalFuturesDailyKLine?symbol={symbol}')
    txt = http_get(u, SINA_HEADERS)
    m = re.search(r'\((\[.*\])\)', txt, re.S)
    if not m:
        return None, None
    try:
        arr = json.loads(m.group(1))
    except Exception:
        return None, None
    if not isinstance(arr, list):
        return None, None
    today = now.date()
    for k in reversed(arr):
        try:
            d = datetime.strptime(k['date'], '%Y-%m-%d').date()
        except (ValueError, KeyError, TypeError):
            continue
        if exclude_today and d >= today:
            continue
        if (not exclude_today) and d > today:
            continue
        try:
            return k['date'], float(k['close'])
        except (ValueError, KeyError, TypeError):
            return None, None
    return None, None

def rollover_suspect(bars, last, now, tol=0.005, min_span=0.002, max_age_min=30):
    """v1.14: 换月嫌疑判定 —— 最新价是否跑到【当段分时表】的价格区间之外。

    原理（物理必然）：同一段分时表 = 同一个合约，所以"当前所有成交价"必然落在
    该分时表的 [min, max] 之内。若"最新价"跑出去了，说明参考价所在的数据源与
    最新价所在的数据源切合约不同步 —— 这就是换月。

    为什么不用日K区间（v1.9 的老判据）：
      · 新浪日K在换月点附近【自身数据矛盾】（实测：布伦特 10-02 那根"低>开"，
        伦铝 10-09 那根"高<开"），拿它当区间不可靠；
      · 且"最近 2 根"会把换月前那根【老合约】包进来，区间被撑宽 → 系统性漏检。

    返回 (是否可疑, 说明文字)。"""
    if not bars or last is None or len(bars) < 3:
        return False, ''
    lo = min(p for _dt, p in bars)
    hi = max(p for _dt, p in bars)
    if hi <= 0 or (hi - lo) / hi < min_span:
        return False, ''            # 区间过窄（表刚重置 / 极稀疏）→ 不可靠，不判
    last_dt = bars[-1][0]
    age_min = (now - last_dt).total_seconds() / 60.0
    if age_min > max_age_min:
        return False, ''            # 表本身已经"不新鲜"（如时段已滚动）→ 不是换月，不判
    if lo * (1 - tol) <= last <= hi * (1 + tol):
        return False, ''
    return True, '最新价 %s 落在分时表区间 [%s, %s] 之外' % (last, lo, hi)

def rollover_suspect_close(bars, close, ps, exclude=False, now=None,
                           tol=0.005, min_span=0.002, fix_pct=0.025, watch_pct=0.015,
                           max_age_min=30):
    """v1.15: 【起始价 close】的换月嫌疑判定 —— 覆盖"参考价跨换月线被继承钉住"这一真实机制。

    为什么要补这条（v1.14 的缺口）：
      v1.14 只检查【最新价】是否跑出当段分时表区间，覆盖的是"分时表与快照切合约不同步"的瞬间。
      但真实事故（2026-10-16 美燃油）不是这样：表和新快照**都已经切到新合约**，
      失真的是【起始价】—— 它跨过换月线后被"续接继承"机制钉成了老合约价
      （close=4.834 老合约、last=4.596 新合约、昨结 ps=4.654），于是每轮都不触发。

    close 正常时有三种来源，都不该"既跑出当段表区间、又远离当前合约的昨结算"：
      · 取自当段分时表 → 必在区间内；
      · 特判规则（日胶日K / 铁矿 / 银现货 5 日线）→ 这些品种已在 ROLLOVER_EXCLUDE 里排除；
      · 跨时段继承 → 继承的是【同一合约】的历史价，与昨结算的差就是真实隔夜波动（通常 <1.5%）。
    只有"继承来的老合约价"会同时满足：跑出区间 + 明显远离昨结算。

    双阈值分级（避免把正确的继承值改错）：
      · 偏离 >= 2.5% → 'fix'   自动修正（高置信度，如美燃油案例 3.87%）
      · 偏离 1.5%~2.5% → 'watch' 只记录嫌疑、不动数值（供观察，零风险）
    返回 (级别, 偏离比例, 说明文字)。"""
    if exclude or not bars or close is None or ps is None or ps <= 0 or len(bars) < 3:
        return None, None, ''
    lo = min(p for _dt, p in bars)
    hi = max(p for _dt, p in bars)
    if hi <= 0 or (hi - lo) / hi < min_span:
        return None, None, ''          # 区间过窄 → 不可靠
    age_min = ((now or now_cn()) - bars[-1][0]).total_seconds() / 60.0
    if age_min > max_age_min:
        return None, None, ''          # 与通道一一致：旧分时表不能证明当前换月
    if lo * (1 - tol) <= close <= hi * (1 + tol):
        return None, None, ''          # 起始价就在当段区间内 → 正常
    gap = abs(close - ps) / ps
    if gap >= fix_pct:
        return 'fix', gap, '起始价 %s 跑出分时表区间 [%s, %s] 且偏离昨结 %s 达 %.2f%%' % (
            close, lo, hi, ps, gap * 100)
    if gap >= watch_pct:
        return 'watch', gap, '起始价 %s 跑出分时表区间 [%s, %s]、偏离昨结 %.2f%%（只记录不发动作）' % (
            close, lo, hi, gap * 100)
    return None, None, ''

def _snap_gap_min(a, b):
    """两个完整快照时刻的绝对差（分钟）；解析失败返回 None。

    v1.21：日期已参与构造 datetime，不能再做 24 小时环绕。旧写法在间隔超过
    一天时会产生负数，在接近一天时会把旧报价折成几分钟，僵尸闸门随之失效。
    """
    try:
        da = datetime.strptime(a['date'] + ' ' + a['time'], '%Y-%m-%d %H:%M:%S')
        db = datetime.strptime(b['date'] + ' ' + b['time'], '%Y-%m-%d %H:%M:%S')
    except Exception:
        return None
    return abs((da - db).total_seconds()) / 60.0


def sina_active_contracts(sina_map, now):
    """v1.16: 锚定法——枚举候选月份合约快照，找"与主连同价同刻"者 = 当前主力合约。

    原理（物理必然）：主连 hf_XXX 的行情流就是当前主力合约的行情流，
    所以必然存在某个月份合约 hf_XXXYYMM 与主连【同一秒、同一价】。
    判据分级：
      · 强判据：快照日期相同、时间戳相差 <= 3 秒且价差 <= 0.3%；
      · 弱判据：价差 <= 0.2%，且与主连时间差 <= 2 分钟（收盘静止期兜底）。
      · 两级都必须另有一项独立指纹相同：昨结或成交量；否则只是「近价」，不是身份证据。
      · 同级取证据评分最优者，不再先到先得；完整时间差 >20 分钟或无法解析即排除。
    v1.22 修误判（2026-11-02 马棕油主连与 FCPO2702 近价但异源）：
      · 最新价接近不能单独证明合约身份；昨结、成交量都冲突时必须判「无法确认」。
      · 防止错误 ref_contract 进入前端，再把「主连 ≠ 错锚」误显示成「切月中」。
    v1.21 修误判（2026-10-30 铁矿 2611/2612 同刻近价、伦铅僵尸合约）：
      · 强判据也遍历全部候选，按价差 / 昨结差 / 成交量 / 时间差择优；
      · 完整日期时刻直接取绝对差，禁止超过一天后环绕成负数或几分钟；
      · 月份合约美铜同步归一单位，成交量加入身份辅助指纹。
    v1.16.3 修误判（2026-10-19 美黄金 GC2612 被判成 GC2610）：
      · 新增新鲜度闸门——报价时刻落后主连 > 20 分钟的合约是"僵尸报价"
        （GC2610 停在 19:14、主连已 20:24，价差 0.25% 恰好落在弱判据区间），
        价格再接近也不得当主力；
      · 弱判据由"第一个命中者"改为"价差最小者"——原实现先到先得，
        GC2610 排在候选第一位，一旦命中 0.2% 就会抢占锚，后面更接近的
        GC2612 不再替换；
      · 强判据由"秒级完全相同"放宽到 <= 3 秒——新浪各合约快照常差 1 秒，
        原判据在跨秒瞬间失效，正是这次误判的入口。
    判不出的品种不进结果（调用方跳过，走原有价格区间检测兜底）。

    返回 {sym: {'contract': 'CL2612', 'prev_settle': float|None, 'date': '2026-10-26'|None}}。"""
    out = {}
    syms = sorted({c[3:] for c in sina_map if c.startswith('hf_')})
    for sym in syms:
        main_q = sina_map.get('hf_' + sym)
        if not main_q or not main_q.get('last'):
            continue
        y, m = now.year, now.month
        cand_codes = []
        # 本月起 6 个月，跨年进位。窗口要宽：主力不一定是次月——
        # 实测美天然气 2026-10-19 主力已是 NG2701（跳过 2611/2612），
        # 国内外都存在"跨多月换月"，窗口窄了会判不出 = 换月漏检。
        for k in range(6):
            mm = (m - 1 + k) % 12 + 1
            yy = y + (m - 1 + k) // 12
            cand_codes.append(f'hf_{sym}{yy % 100:02d}{mm:02d}')
        try:
            cands = sina_snapshot(cand_codes)
        except Exception:
            continue
        # v1.21: sina_snapshot 已把主连和月份合约归一到同一价格单位，这里不得再除 100。
        # 强、弱候选都遍历完后择优；评分先看价差，再看昨结差、成交量指纹和时间差。
        # 不能只取第一个强命中：铁矿 2611/2612 会同刻近价，2611 排前但不是主连真身。
        best_strong = None             # (gap, prev_gap, volume_mismatch, lag, code)
        best_weak = None
        mlast = main_q['last']
        mprev = main_q.get('prev_settle')
        mvolume = main_q.get('volume')
        for cc in cand_codes:
            q = cands.get(cc)
            if not q or not q.get('last'):
                continue
            qlast = q['last']
            gap = abs(qlast - mlast) / mlast if mlast else 1.0
            lag = _snap_gap_min(q, main_q)
            if lag is None or lag > 20:
                continue               # 时间不可核验或确属僵尸报价：不参与锚定
            qprev = q.get('prev_settle')
            prev_gap = (abs(qprev - mprev) / abs(mprev)
                        if qprev is not None and mprev else 1.0)
            qvolume = q.get('volume')
            volume_match = (qvolume is not None and qvolume > 0
                            and mvolume is not None and mvolume > 0
                            and qvolume == mvolume)
            volume_mismatch = 0 if volume_match else 1
            # v1.22: 近价 + 近刻不是充分的身份证明。昨结或有效持仓量至少一项相同，
            # 才允许进入强/弱候选；0 == 0 是空壳共同特征，不是身份证明。
            corroborated = prev_gap == 0 or volume_match
            score = (gap, prev_gap, volume_mismatch, lag, cc)
            if not corroborated:
                continue
            if q.get('date') == main_q.get('date') and gap <= 0.003 and lag * 60 <= 3:
                if best_strong is None or score < best_strong:
                    best_strong = score
            elif gap <= 0.002 and lag <= 2:
                if best_weak is None or score < best_weak:
                    best_weak = score
        if best_strong:
            found = best_strong[4]
        elif best_weak:
            found = best_weak[4]
        else:
            found = None
        if found:
            q = cands[found]
            ps = q.get('prev_settle')
            # v1.18: date = 主连快照的数据日期（f[12]），供前端昨结指纹做"同交易日"校验
            #（跨结算更新窗口昨结会变，不同日不比对，防误报）。
            out[sym] = {'contract': found[3:], 'prev_settle': ps,
                        'date': main_q.get('date')}
        time.sleep(0.2)                        # 温和请求
    return out

def month_kline_range(symbol, n=2, max_stale_days=5, now=None, min_span=0.002):
    """v1.17: 【月份合约】日K最近 n 根有效根的 [min(low), max(high)]，供换月口径自检。

    自检原理：参考时点本来就在这两根日K覆盖的时段里，与当前主力【同口径】的
    参考价不可能跑出这个区间；出区间 = 参考价是老合约口径（换月失真）。
    必须用月份合约日K，不能用主连日K —— 主连日K在换月点前后是拼接的
    （实测 2026-10-23 那根 O 112.96 > H 112.45 自相矛盾），区间被老合约撑宽会漏检。

    有效根 = 日期字段可解析。新浪月份合约日K混有坏日期根（实测 OIL2701 夹着
    '2026-10-21' 这类根）；LME 月份合约日K残缺（CAD2611 只有 1 根 09-01 旧数据）。
    有效根不足 n 根、或最近一根距今超过 max_stale_days（长假停市/残缺数据，
    时段已不覆盖参考点，正常价也可能出区间）→ 一律返回 None：宁漏检不误伤。

    v1.28 修复（D-04，两项）：
      ① 最小跨度守卫：原实现【没有】min_span 检查，而两个遗留通道都要求
         (hi-lo)/hi >= 0.002。薄合约（low == high）会让调用方算出的 _pad17 = 0，
         于是【任何】 close ≠ 那个单一价都会触发修正 —— 这是系统性误判。
      ② 返回日期范围：原实现只校验【最新一根】的年龄，从不校验参考点是否真的
         落在返回的 n 根日K覆盖范围内。night_ref_point 可返回最多 20 天前的
         参考点，此时参考价必然落在最近 2 根日K区间之外 → 自检必然误判。
         调用方须用返回的 (first_date, last_date) 校验参考点覆盖。

    返回 (lo, hi, first_date, last_date)；不可用返回 None。"""
    now = now or now_cn()
    u = ('https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20d=/'
         f'GlobalFuturesService.getGlobalFuturesDailyKLine?symbol={symbol}')
    try:
        txt = http_get(u, SINA_HEADERS)
        m = re.search(r'\((\[.*\])\)', txt, re.S)
        if not m:
            return None
        arr = json.loads(m.group(1))
    except Exception:
        return None
    if not isinstance(arr, list):
        return None
    ks = []
    for k in arr:
        try:
            d = datetime.strptime(str(k.get('date', '')), '%Y-%m-%d').date()
        except (ValueError, TypeError):
            continue
        try:
            lo, hi = float(k['low']), float(k['high'])
            if not math.isfinite(lo) or not math.isfinite(hi) or lo <= 0 or hi < lo:
                continue               # 坏高低价/单位空壳不能参与换月判据
            if d <= now.date():
                ks.append((d, lo, hi))
        except (ValueError, KeyError, TypeError):
            continue
    if len(ks) < n:
        return None
    ks.sort(key=lambda x: x[0])
    ks = ks[-n:]
    if (now.date() - ks[-1][0]).days > max_stale_days:
        return None
    _lo, _hi = min(x[1] for x in ks), max(x[2] for x in ks)
    # v1.28 ①：最小跨度守卫 —— 薄合约（low==high）会让调用方 _pad17 = 0，
    #   任何 close ≠ 该单一价都触发修正。与通道1/2 的 min_span 对齐。
    if _hi <= 0 or (_hi - _lo) / _hi < min_span:
        return None
    # v1.28 ②：附带日期范围，供调用方校验参考点是否真被这 n 根覆盖
    return _lo, _hi, ks[0][0], ks[-1][0]

# v1.31（D-10）：原 sina_dailyk_highlow_range() 已删除 —— 它是 v1.9 的日K区间助手，
#   v1.14 重写判据后【零调用点】，只剩定义。留下它会让人误以为"日K区间"仍是
#   换月判据的一部分（v1.9 段注释曾这样描述）。区间校验现由
#   month_kline_range（v1.17 自检）与两个遗留通道的分时表区间承担。

def _us_bar_closed(dstr, now):
    """v2.18: 该日线是否已收盘 —— 日线日期(美东)的次日北京 05:30 之后（覆盖夏/冬令时收盘差）"""
    try:
        d = datetime.strptime(dstr, '%Y-%m-%d')
    except (ValueError, TypeError):
        return False
    return now >= d + timedelta(days=1, hours=5, minutes=30)

def _us_series_from_sina(symbol, now, limit):
    """v2.18: 新浪美股日K（主源）。带时间戳参数破缓存，返回已收盘日线 [(date, close)] 升序。"""
    u = ('https://stock2.finance.sina.com.cn/usstock/api/jsonp.php/var%20d=/'
         f'US_MinKService.getDailyK?symbol={symbol}&_={int(time.time() * 1000)}')
    txt = http_get(u, SINA_HEADERS, timeout=12)
    m = re.search(r'\((\[.*\])\)', txt, re.S)
    if not m:
        return []
    try:
        arr = json.loads(m.group(1))
    except Exception:
        return []
    if not isinstance(arr, list):
        return []
    out = []
    for k in arr:
        try:
            d, c = k['d'], float(k['c'])
        except (KeyError, ValueError, TypeError):
            continue
        if _us_bar_closed(d, now):
            out.append((d, c))
    out.sort()
    return out[-limit:]

def _us_series_from_tx(symbol, now, limit):
    """v2.18: 腾讯美股日K（备源）。实测三指数收盘与新浪逐位一致。
    数组格式：[日期, 开, 收, 高, 低, 量, ...]（第 3 个字段是收盘）。"""
    u = ('https://web.ifzq.gtimg.cn/appstock/app/usfqkline/get'
         f'?_var=kline_dayqfq&param={symbol},day,,,{max(limit, 12)},qfq'
         f'&_={int(time.time() * 1000)}')
    txt = http_get(u, TX_HEADERS, timeout=8)
    try:
        j = json.loads(txt)
    except Exception:
        m = re.search(r'=\s*(\{.*\})', txt, re.S)
        if not m:
            return []
        try:
            j = json.loads(m.group(1))
        except Exception:
            return []
    node = (j.get('data') or {}).get(symbol) or {}
    arr = node.get('day') or node.get('qfqday') or []
    out = []
    for b in arr:
        try:
            d, c = b[0], float(b[2])
        except (IndexError, ValueError, TypeError):
            continue
        if _us_bar_closed(d, now):
            out.append((d, c))
    out.sort()
    return out[-limit:]

def us_daily_series(symbol, now, limit=8, want_last=None, quiet=False):
    """v2.18: 单个美股指数已收盘日线（升序）。
    主源新浪重试 3 次（4s / 8s 退避），仍拿不到期望日期就切腾讯重试 2 次。
    want_last='YYYY-MM-DD'：期望的最新日线日期；不传则拿到就返回（旧行为）。"""
    best = []
    for i in range(3):
        try:
            s = _us_series_from_sina(symbol, now, limit)
        except Exception as e:
            s = []
            if not quiet:
                print(f'  新浪日K({symbol})第{i + 1}次失败: {type(e).__name__}')
        if s and (not best or s[-1][0] >= best[-1][0]):
            best = s
        if s and (not want_last or s[-1][0] >= want_last):
            return s
        if i < 2:
            time.sleep(4 + 4 * i)
    for i in range(2):
        try:
            t = _us_series_from_tx(TX_SYMBOL_BY_SINA.get(symbol, symbol), now, limit)
        except Exception as e:
            t = []
            if not quiet:
                print(f'  腾讯日K({symbol})第{i + 1}次失败: {type(e).__name__}')
        if t and (not best or t[-1][0] >= best[-1][0]):
            best = t
        if t and (not want_last or t[-1][0] >= want_last):
            if not quiet:
                print(f'  腾讯日K({symbol})接管 -> {t[-1][0]}')
            return t
        if i < 1:
            time.sleep(3)
    if want_last and not quiet:
        print(f'  日线未达期望 {want_last}（{symbol} 手上最新 {best[-1][0] if best else "无"}）')
    return best

def us_index_daily_bars(symbol, now, n=2, want_last=None):
    """v2.18: 取最近 n 根【已收盘】美股指数日线 → [(日期str, 收盘价), ...]（升序，新的在后）。
    多源：新浪为主 + 腾讯兜底；want_last 让调用方指定"至少要拿到哪一天"。"""
    s = us_daily_series(symbol, now, limit=max(n + 6, 8), want_last=want_last)
    return s[-n:] if len(s) >= n else []

def us_ref_date(ref, today):
    """v1.9: 解析美股行 ref（如 '10-15美'）为 date，按"最近原则"归属年份（跨年安全）。
    解析失败返回 None。用于"防回退"比较：本轮算出的日线不该比上一版更旧。"""
    m = re.match(r'^(\d{2})-(\d{2})美$', ref or '')
    if not m:
        return None
    mm, dd = int(m.group(1)), int(m.group(2))
    try:
        d = today.replace(month=mm, day=dd)
        if d > today + timedelta(days=7):
            d = d.replace(year=today.year - 1)
        return d
    except ValueError:
        return None

def align_us_index_rows(rows, now, quiet=False):
    """v2.18: 美股三行「同批对齐」—— 解决"标普/道指已到 10-19、纳指还停在 10-16"。
    事故（2026-10-20 早盘）：07:45 --us-only 轮与 08:00 完整轮跑的时候，新浪 .IXIC
    的 10-19 日线尚未落库（.INX/.DJI 已落库），于是纳指按 10-15→10-16 两根算出 -2.15%
    （实际 10-19 是 +1.11%），表里混了两种口径。既有的「防回退」只在比上一版更旧时
    触发，同批不同步它管不到。
    处理：① 落后行定向重抓（want_last=本批最新日期，新浪重试 + 腾讯兜底）；
         ② 仍不齐 → 三行统一退到共同最新日（宁可旧一天，也不让同一张表混两种口径）。
    返回：被修正的行数。"""
    idx = [(i, r) for i, r in enumerate(rows) if r.get('name') in US_INDEX_NAMES]
    if len(idx) < 2:
        return 0
    dmap = {i: us_ref_date(r.get('ref'), now.date()) for i, r in idx}
    known = [d for d in dmap.values() if d]
    if not known:
        return 0
    max_d = max(known)
    if len(set(known)) == 1:
        return 0
    if not quiet:
        _ds = ', '.join(sorted(d.strftime('%m-%d') for d in known))
        print(f'美股对齐: 本轮日期不齐 [{_ds}]，以 {max_d:%m-%d} 为目标补齐')
    fixed = 0
    for i, r in idx:
        d = dmap[i]
        if d and d >= max_d:
            continue
        secid = US_INDEX_SECID_BY_NAME.get(r['name'])
        if not secid:
            continue
        try:
            bars = us_index_daily_bars(US_INDEX_MAP[secid], now, 2,
                                       want_last=max_d.strftime('%Y-%m-%d'))
        except Exception as e:
            bars = []
            if not quiet:
                print(f"  对齐取数失败({r['name']}): {type(e).__name__}")
        if len(bars) < 2:
            continue
        (d_prev, c_prev), (d_last, c_last) = bars
        nd = us_ref_date(f'{d_last[5:]}美', now.date())
        if nd and nd >= max_d:
            r['close'], r['last'], r['ref'] = c_prev, c_last, f'{d_last[5:]}美'
            r['chg'] = c_last - c_prev
            r['pct'] = r['chg'] / c_prev * 100 if c_prev else None
            r['flag'], r['note'] = False, ''
            dmap[i] = nd
            fixed += 1
            if not quiet:
                print(f"美股对齐: {r['name']} 补齐 -> {r['ref']}（{c_prev} → {c_last}）")
    # ② 仍有落后行（两个源都没这一根）→ 整组退到共同最新日，保证表内口径一致
    known2 = [d for d in dmap.values() if d]
    if len(set(known2)) > 1:
        common = min(known2)
        if not quiet:
            _ds2 = ', '.join(sorted(d.strftime('%m-%d') for d in known2))
            print(f'美股对齐: 仍不齐 [{_ds2}]，统一退到 {common:%m-%d}')
        for i, r in idx:
            if dmap.get(i) == common:
                continue
            secid = US_INDEX_SECID_BY_NAME.get(r['name'])
            if not secid:
                continue
            try:
                series = us_daily_series(US_INDEX_MAP[secid], now, limit=10, quiet=True)
            except Exception:
                series = []
            part = [x for x in series if x[0] <= common.strftime('%Y-%m-%d')][-2:]
            if len(part) < 2:
                continue
            (d_prev, c_prev), (d_last, c_last) = part
            r['close'], r['last'], r['ref'] = c_prev, c_last, f'{d_last[5:]}美'
            r['chg'] = c_last - c_prev
            r['pct'] = r['chg'] / c_prev * 100 if c_prev else None
            r['note'] = '滞后'
            dmap[i] = us_ref_date(r['ref'], now.date())
            fixed += 1
            if not quiet:
                print(f"美股对齐: {r['name']} 退到 {r['ref']}（标「滞后」）")
    return fixed

def fef_ref_from_dailyk(ref_dt):
    dk = sina_fef_dailyk()
    if not dk or ref_dt is None:
        return None, None
    prev_end = None
    for k in dk:
        d = datetime.strptime(k['date'], '%Y-%m-%d')
        end = d.replace(hour=20)
        start = prev_end if prev_end is not None else d - timedelta(days=1)
        if start <= ref_dt < end:
            try:
                return float(k['open']), start
            except (ValueError, KeyError, TypeError):
                return None, None
        prev_end = end
    return None, None

def get_night_calendar():
    u = ('https://stock2.finance.sina.com.cn/futures/api/jsonp.php/var%20t=/'
         'InnerFuturesNewService.getFewMinLine?symbol=CU0&type=5')
    txt = http_get(u, SINA_HEADERS, enc='gbk')
    m = re.search(r'\((\[.*\])\)', txt, re.S)
    if not m:
        return set(), set()
    arr = json.loads(m.group(1))
    trade_days, night_days = set(), set()
    for e in arr:
        t = e.get('d', '') if isinstance(e, dict) else ''
        if len(t) < 16:
            continue
        day, hm = t[:10], t[11:16]
        if '09:00' <= hm <= '15:05':
            trade_days.add(day)
        if hm >= '21:00':
            night_days.add(day)
    return trade_days, night_days

# ---------------- 参考时点判定（与 v1.7 一致） ----------------
def decide_mode(now, trade_days):
    """档位判定（v1.7 新增白天两档）：
       day   = 15:00-23:00（参考今日 15:00）
       m1015 = 10:15-11:30（参考今日 10:15；10:30 开盘后不切换，连续对比到 11:30）
       m1130 = 11:30-15:00（参考今日 11:30，午休段起）
       night = 其余（夜盘分组参考）
       白天两档仅在交易日生效，非交易日回落 night。"""
    today = now.date().isoformat()
    t = now.hour * 60 + now.minute
    is_trade = (today in trade_days) if trade_days else (now.weekday() < 5)
    if is_trade:
        if 15 * 60 <= t < 23 * 60:
            return 'day'
        if 10 * 60 + 15 <= t < 11 * 60 + 30:
            return 'm1015'
        if 11 * 60 + 30 <= t < 15 * 60:
            return 'm1130'
    return 'night'

# v2.19: 富时A50 显示窗口 —— 用户看盘点与 A50 自身时段错位，单独两个窗口：
#   窗口1：A股 09:30 开盘前（05:20-09:30）→ 对比【前一交易日 15:00】的价
#   窗口2：11:30-13:00（A股午休，下午开盘前）→ 对比【今日 11:30】的价
#   其余时段不显示该行（无看盘意义，A50 16:35 收盘、17:00 接 T+1 段）。
A50_GROUP = 'A50'
def a50_window(now, trade_days):
    """富时A50 当前窗口 → ('ref15prev' | 'ref1130', ref_dt, label) 或 None（窗口外不显示）。
    ref15prev 的 ref_dt = 前一交易日 15:00（按交易日历回退）；ref1130 = 今日 11:30。
    周末/非交易日两个窗口都不显示（前一交易日的 15:00 对当天开盘参考意义弱，保持简洁）。"""
    today = now.date().isoformat()
    is_trade = (today in trade_days) if trade_days else (now.weekday() < 5)
    if not is_trade:
        return None
    t = now.hour * 60 + now.minute
    # 窗口2：11:30 - 13:00（13:00 A股午盘开盘，之后看盘意义弱化 → 隐藏）
    if 11 * 60 + 30 <= t < 13 * 60:
        return 'ref1130', now.replace(hour=11, minute=30, second=0, microsecond=0), '11:30'
    # 窗口1：05:20（夜盘段临近尾声）- 09:30（A股开盘）
    if 5 * 60 + 20 <= t < 9 * 60 + 30:
        # 前一交易日 15:00：今天往前找最近一个交易日
        cand = now.replace(hour=15, minute=0, second=0, microsecond=0)
        cand -= timedelta(days=1)
        for _ in range(20):
            ok = (cand.date().isoformat() in trade_days) if trade_days else (cand.weekday() < 5)
            if ok:
                return 'ref15prev', cand, '15:00'
            cand -= timedelta(days=1)
    return None

def night_ref_point(group, now, trade_days, night_days):
    h, mi = GROUP_CLOSE[group]
    cand = now.replace(hour=h, minute=mi, second=0, microsecond=0)
    if cand > now:
        cand -= timedelta(days=1)
    for _ in range(20):
        night_day = cand.date() if h >= 21 else (cand.date() - timedelta(days=1))
        if night_day.isoformat() in night_days:
            if h < 3:
                day_close = cand.replace(hour=15, minute=0)
                if day_close <= now and cand.date().isoformat() in trade_days:
                    return day_close, 'day'
            else:
                next_day = cand.date() + timedelta(days=1)
                next_day_close = (cand + timedelta(days=1)).replace(hour=15, minute=0)
                if next_day_close <= now and next_day.isoformat() in trade_days:
                    return next_day_close, 'day'
            return cand, 'night'
        day_close = cand.replace(hour=15, minute=0)
        if cand.date().isoformat() in trade_days and day_close <= now:
            return day_close, 'day'
        cand -= timedelta(days=1)
    return None, None

def index_ref_point(now, trade_days):
    cand = now.replace(hour=15, minute=0, second=0, microsecond=0)
    if cand > now:
        cand -= timedelta(days=1)
    for _ in range(20):
        ok = (cand.date().isoformat() in trade_days) if trade_days else (cand.weekday() < 5)
        if ok:
            return cand, 'day'
        cand -= timedelta(days=1)
    return None, None

def ref_price_from_bars(bars, ref_dt, max_gap_hours=14, now=None, allow_stale=False):
    """从 [(datetime, price)] 里找 <= ref_dt 的最后一根。
    v1.10: 返回值增加第三项 = 该笔的 datetime（取价笔时刻），供"实际取价笔"字段使用。
    allow_stale=True 时（新浪分时通道用）：gap 超限也放行——
    覆盖"原糖/豆粉"这类白天已收盘、最后成交价即有效参考价的品种。"""
    best = None
    for dt, c in bars:
        if now is not None and dt > now:
            break
        if dt <= ref_dt:
            best = (dt, c)
        else:
            break
    if best is None:
        return None, 'missing', None
    if (ref_dt - best[0]) > timedelta(hours=max_gap_hours):
        if allow_stale:
            return best[1], 'ok', best[0]          # v1.10: 一并返回取价笔时刻
        feed_live = bars and (now or now_cn()) - bars[-1][0] <= timedelta(hours=8)
        if not feed_live:
            return None, 'stale', None
    return best[1], 'ok', best[0]                   # v1.10: 一并返回取价笔时刻


def write_json_atomic(path, data):
    """同目录临时文件 + os.replace，写失败时保留上一版完整 data.json。"""
    directory = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(prefix='.data-', suffix='.tmp', dir=directory, text=True)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise

# ---------------- 主流程 ----------------
def main():
    t0 = time.time()
    now = now_cn()
    print(f'当前北京时间: {now:%Y-%m-%d %H:%M:%S}')

    # v1.9.2 → v1.16.1: 节点等待泛化到全部档位 —— 配套 fetch.yml 的"提前 30 分钟
    # 预触发"策略（GitHub 定时排队延迟实测 26~36 分钟，预触发把延迟吃进触发点）。
    # 预轮若提前落地，此时基准价还没产出；等待到"节点+1 分 05 秒"再继续取价。
    # 各档目标：10:15→10:16:05 / 11:30→11:31:05 / 马棕油午收 12:30→12:31:05 /
    #           15:00→15:01:05 / 马棕油午后收盘 18:00→18:01:05 /
    #           23:00→23:01:05 / 01:00→01:01:05 / 02:30→02:31:05
    for _hh, _mm in ((10, 16), (11, 31), (12, 31), (15, 1), (18, 1),
                     (23, 1), (1, 1), (2, 31)):
        _t = now.replace(hour=_hh, minute=_mm, second=5, microsecond=0)
        if timedelta(0) < (_t - now) <= timedelta(minutes=32):
            print(f'预轮等待: 本轮于 {now:%H:%M:%S} 提前执行，等待至 {_hh:02d}:{_mm:02d}:05 再取价')
            time.sleep((_t - now).total_seconds())
            now = now_cn()
            print(f'等待结束，现在: {now:%Y-%m-%d %H:%M:%S}')
            break

    # 交易日历
    try:
        trade_days, night_days = get_night_calendar()
        print(f'日历: 交易日 {len(trade_days)} 天, 夜盘日 {len(night_days)} 天')
    except Exception as e:
        print(f'日历失败({type(e).__name__})，按星期退化')
        trade_days, night_days = set(), set()

    mode = decide_mode(now, trade_days)
    ref_map = {}
    if mode == 'day':
        dc = now.replace(hour=15, minute=0, second=0, microsecond=0)
        for g in GROUPS:
            ref_map[g] = (dc, 'day')
        ref_map['IDX'] = (dc, 'day')
        ref_desc = '参考: 今日 15:00'
    elif mode in ('m1015', 'm1130'):
        # v1.7: 白天两档 —— 全组统一参考时点（与 15:00 档同构）
        hh, mm = {'m1015': (10, 15), 'm1130': (11, 30)}[mode]
        dc = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
        for g in GROUPS:
            ref_map[g] = (dc, 'day')
        ref_map['IDX'] = (dc, 'day')
        ref_desc = f'参考: 今日 {hh:02d}:{mm:02d}'
    else:
        for g in GROUPS:
            ref_map[g] = night_ref_point(g, now, trade_days, night_days)
        ref_map['IDX'] = index_ref_point(now, trade_days)
        parts = []
        for g in GROUPS:
            dt, _ = ref_map[g]
            parts.append(f'{GROUP_CLOSE[g][0]:02d}:{GROUP_CLOSE[g][1]:02d}→{dt:%m-%d %H:%M}' if dt else f'{g}:缺')
        ref_desc = '参考(有色01:00/贵金属02:30/其他23:00): ' + '  '.join(parts)
    print(f'模式: {mode}')

    # v2.19: 富时A50 独立双窗口（与商品档位无关）：
    #   09:30 前对比【前一交易日 15:00】；11:30-13:00 对比【今日 11:30】；其余窗口=None（整行隐藏）。
    a50_win = a50_window(now, trade_days)
    if a50_win:
        print(f"A50窗口: {a50_win[0]} ref={a50_win[1]:%m-%d %H:%M}（{a50_win[2]}）")
    else:
        print('A50窗口: 外（本行隐藏）')

    # 当前价
    secids = sorted({v[2] for v in VARIETIES if v[2]})
    em_snap_ok = True
    try:
        em_map = em_snapshot(secids)
    except Exception as e:
        print(f'东财快照失败({type(e).__name__})')
        em_map, em_snap_ok = {}, False
    try:
        sina_map = sina_snapshot([v[3] for v in VARIETIES if v[3]])
        sina_ok = bool(sina_map)
    except Exception as e:
        print(f'新浪快照失败({type(e).__name__})')
        sina_map, sina_ok = {}, False
    print(f'快照: 东财 {len(em_map)}, 新浪 {len(sina_map)}')

    # v1.16: 主力合约锚定 —— 枚举候选月份合约，找与主连"同价同刻"者。
    # 结果每轮写入 data.json 顶层 contracts，下一轮比对：变了 = 换月。
    try:
        contracts_now = sina_active_contracts(sina_map, now)
    except Exception as e:
        print(f'主力锚定失败({type(e).__name__})')
        contracts_now = {}
    if contracts_now:
        print('主力锚定:', {s: i['contract'] for s, i in contracts_now.items()})

    # v1.1 新增：新浪"当日分时"（参考价主源）
    #   按 symbol 去重拉取；间隔 0.35s 温和请求
    #   （铁矿石有自己的 minline + 日K 兜底逻辑，此处跳过）
    #   v1.23: 美铜美分→美元换算已收进 sina_minline_today 内部，此处不再换算
    ml_by_sym = {}
    ml_ok = 0
    skip_names = {'新加坡铁矿石'}
    for name, group, secid, sina_code in VARIETIES:
        if not sina_code or name in skip_names:
            continue
        sym = sina_code[3:] if sina_code.startswith('hf_') else sina_code
        if sym in ml_by_sym:
            continue
        try:
            bars = sina_minline_today(sym)
            ml_by_sym[sym] = bars
            if bars:
                ml_ok += 1
        except Exception:
            ml_by_sym[sym] = []
        time.sleep(0.35)
    print(f'新浪分时: {ml_ok}/{len(ml_by_sym)} 成功')

    # 参考价 K 线（东财兜底通道）：串行拉全部（云端不缓存，每轮独立；失败的下一轮定时补）
    bars_map = {}
    kline_fail = 0
    for secid in secids:
        try:
            bars_map[secid] = em_kline5(secid)
        except Exception:
            bars_map[secid] = []
            kline_fail += 1
    print(f'K线: 成功 {len(secids) - kline_fail}/{len(secids)}')

    # v1.8: 读上一版 data.json（Actions 里 = 上一轮提交的版本），供"取不到价时续接"用。
    # 普通品种按 name+ref 精确匹配；铁矿等特判分支会在行组装时提前用到 prev_by_key。
    # v1.16: 同时读顶层 contracts（上一轮的主力合约锚），供换月判定。
    prev_rows = []
    prev_contracts = {}
    prev_seen = {}
    prev_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data.json')
    try:
        with open(prev_path, encoding='utf-8') as f:
            _prev_data = json.load(f) or {}
        prev_rows = _prev_data.get('rows') or []
        prev_contracts = _prev_data.get('contracts') or {}
        # v1.29: 每个锚最后一次被本轮 contracts_now 确认的时间戳（见僵尸锚剔除）
        prev_seen = _prev_data.get('contracts_seen') or {}
        print(f'续接: 读到上一版 data.json, {len(prev_rows)} 行, 合约锚 {len(prev_contracts)} 个')
    except Exception:
        prev_rows, prev_contracts, prev_seen = [], {}, {}
        print('续接: 无上一版 data.json（首次运行）')

    # v1.29: 僵尸锚剔除（D-01）
    #   某 sym 锚定失败时不进 contracts_now，但 prev_contracts 里的旧值【永不剔除】，
    #   而 rollover_syms 又无年龄限制地拿它比对 —— 几个月前的死合约会被当成
    #   "前一任主力"，日后锚到新合约时【凭空造一次换月修正】。
    #   实测佐证：线上 contracts 含 CAD=CAD2611（项目记录记为坏合约，只有 1 根
    #   09-01 旧数据），而伦铜行无 ref_contract → 证明那轮 contracts_now 缺 CAD
    #   但旧锚存活。
    #
    #   为什么用【时间】而不是"旧合约当前无报价"判僵尸：真实换月时旧合约也可能
    #   刚好停牌，用报价判断会【漏检真实换月】。僵尸锚的真正特征是长期未被确认。
    #   剔除是保守方向（宁漏检不误伤）：长期锚不出的品种，不该凭陈旧锚触发修正。
    #
    #   旧 data.json 无 contracts_seen 字段 → 无从判断 → 全部保留，行为与现在一致
    #   （渐进式部署，首轮零行为变化）。
    _zombies = []
    for _s in list(prev_contracts):
        _ts = prev_seen.get(_s)
        if not _ts:
            continue
        try:
            _age = (now - datetime.strptime(_ts, '%Y-%m-%d %H:%M')).days
        except (ValueError, TypeError):
            continue
        if _age > ZOMBIE_ANCHOR_DAYS:
            _zombies.append((_s, prev_contracts[_s], _age))
            prev_contracts.pop(_s, None)
            prev_seen.pop(_s, None)
    if _zombies:
        print('僵尸锚剔除: ' + ', '.join(
            f'{s}={c}({d}天未确认)' for s, c, d in _zombies))
    prev_by_key = {}
    prev_by_name = {}
    prev_special = {}   # v1.9.1: 换月修正行（note 含"换月"），供过渡期兜底继承
    for _r in prev_rows:
        if _r.get('close') is None:
            continue
        if _r.get('ref'):
            prev_by_key[(_r.get('name'), _r.get('ref'))] = _r
            # v1.13: 上一版里的"旧名 + 同 ref"行，也注册到新名下 → 改名后第一轮照样能继承
            _nn = NAME_ALIAS_MAP.get(_r.get('name'))
            if _nn:
                prev_by_key.setdefault((_nn, _r.get('ref')), _r)
        prev_by_name.setdefault(_r.get('name'), _r)
        _nn2 = NAME_ALIAS_MAP.get(_r.get('name'))
        if _nn2:
            prev_by_name.setdefault(_nn2, _r)
        if '换月' in (_r.get('note') or '') and _r.get('roll') == 'fix':
            # v1.30（D-08）：只登记【真正修正过】的行（roll='fix'）。
            #   v1.30 新增的 roll='suspect' 行 note='换月未修正' 也含「换月」子串，
            #   若按原条件登记，它会被当成换月修正行继承到下一轮 —— 而它恰恰是
            #   「确认换月但未能修正」的行，继承它等于把失真口径固化。
            # v1.27: 无月份合约品种（现货）的「换月」必为误报产物，不登记进
            #   prev_special —— 否则本轮取不到价时会把这行误报的昨结口径
            #   （如伦敦银现货 45.90）继承到【另一个档位/参考时点】，
            #   造成跨档位的错误统计结果传播。
            if not is_no_contract(_r.get('name')):
                # v1.29（D-09）：键必须带【档位】。原油两档同名（'WTI原油'）且
                #   同 code（hf_CL），只有参考时点不同 —— 原实现只按 name 键，
                #   setdefault 只存第一档（23:00），02:30 档取价失败时会继承
                #   23:00 档的 close 与 ref，报出跨档位的错误统计结果。
                #   退化行的 ref 已被改成「昨结」，原时点在 roll_src 里，需还原。
                _slot = _ref_slot(_r.get('roll_src') or _r.get('ref'))
                if _slot:
                    prev_special.setdefault((_r.get('name'), _slot), _r)

    # v1.16: 换月集合 = {sym: (旧合约, 新合约)}，本轮锚 vs 上一轮锚。
    # 锚定判不出的品种不进集合（走旧价格区间通道兜底）；首轮回无锚可比对，自然为空。
    rollover_syms = {}
    for _sym, _info in contracts_now.items():
        _pc = prev_contracts.get(_sym)
        if _pc and _pc != _info['contract']:
            rollover_syms[_sym] = (_pc, _info['contract'])
    if rollover_syms:
        print(f'换月判定(锚定法): {rollover_syms}')

    # ---------------- v1.18 (L2): 锚变化去抖 ----------------
    # 换月拉锯期（10 月底豆粕 12月→1月移仓，两合约成交持仓咬得近）主连口径会在
    # 两个合约间来回摆。锚定是轮次级采样，单次判"锚变了"可能只是瞬时摆动 ——
    # 直接修正会把起始价切到振荡口径，下一轮又切回来，页面来回跳。
    # 规则：等 30 秒重拉主连+候选快照重新锚定（二次采样）：
    #   · 二次锚 == 一次锚 → 确认换月，正常走修正；
    #   · 二次摆回旧锚 / 判不出 / 摆到第三个合约 → 锚定结果按【旧锚】处理
    #    （contracts_now 改回旧锚：写盘锚不变、v1.17 续存链不断、ref_prev 指向
    #      起始价真实口径），本轮不触发换月修正，下一轮再看；
    #   · 二次采样网络失败 → 同样按旧锚保守处理（宁可晚一轮修正，不切错口径）。
    # 代价：仅在有锚变化的轮次发生，每品种 +30 秒。
    if rollover_syms:
        for _sym, (_old, _new) in list(rollover_syms.items()):
            try:
                time.sleep(30)
                _cands = ['hf_' + _sym]
                for _k in range(6):
                    _mm = (now.month - 1 + _k) % 12 + 1
                    _yy = now.year + (now.month - 1 + _k) // 12
                    _cands.append('hf_%s%02d%02d' % (_sym, _yy % 100, _mm))
                _q2 = sina_snapshot(_cands)
                _m2 = _q2.get('hf_' + _sym)
                if not _m2 or not _m2.get('last'):
                    raise RuntimeError('二次快照无主连报价')
                _old_prev = (_q2.get('hf_' + _old) or {}).get('prev_settle')
                _re2 = sina_active_contracts({'hf_' + _sym: _m2}, now)
                _rc = (_re2.get(_sym) or {}).get('contract')
                if _rc == _new:
                    print(f'锚定去抖: {_sym} {_old}→{_new} 二次采样一致，按换月处理')
                    continue
                rollover_syms.pop(_sym)
                contracts_now[_sym] = {'contract': _old, 'prev_settle': _old_prev,
                                       'date': _m2.get('date')}
                print(f'锚定去抖: {_sym} 一次锚 {_old}→{_new}，二次采样={_rc or "判不出"}，'
                      f'按旧锚 {_old} 处理，本轮不触发换月')
            except Exception as _e:
                rollover_syms.pop(_sym)
                contracts_now[_sym] = {'contract': _old, 'prev_settle': None, 'date': None}
                print(f'锚定去抖: {_sym} 二次采样异常({type(_e).__name__})，'
                      f'按旧锚 {_old} 保守处理')

    # 组装行
    rows = []
    for name, group, secid, sina_code in VARIETIES:
        if '原油' in name and mode != 'night' and name.endswith('(02:30)'):
            continue   # 单行档（15:00 / 10:15 / 11:30）：原油只显示一行
        if '原油' in name:
            # 名称不带组标记；两行时的区分（23:00 / 02:30）由「起始时间」列呈现
            name = name.split('(')[0]
        # v2.19: 富时A50 —— 独立双窗口，窗口外整行跳过（不产生任何行数据）
        if group == A50_GROUP:
            if not a50_win:
                continue
            a50_kind, a50_ref_dt, a50_label = a50_win
            ref_dt, ref_show = a50_ref_dt, a50_ref_dt
        else:
            a50_kind = None
            ref_dt, _ = ref_map.get('IDX' if secid in INDEX_SECIDS else group, (None, None))
            ref_show = ref_dt
        ref_text = None   # v1.2: 特判品种直接给出 ref 文本（美股指数等）
        sym = (sina_code[3:] if sina_code.startswith('hf_') else sina_code) if sina_code else None
        bars_ml = ml_by_sym.get(sym, []) if sym else []

        last, flag = None, False
        hit_dt = None   # v1.10: 本行基准价实际取自哪一笔（datetime）；不适用/取不到时 None
        # v1.4: 新浪快照优先（与参考价同源）；东财仅作兜底、不再做两源差异比对
        #（两源的连续/主力合约口径本就不同，比对会产生误导性的 ※ 标记）
        if sina_code and sina_code in sina_map:
            last = sina_map[sina_code]['last']
        if last is None and secid and secid.split('.')[-1] in em_map:
            last = em_map[secid.split('.')[-1]]['last']
        if last is None and bars_ml:
            last = bars_ml[-1][1]   # 两个快照源都缺时，用新浪分时末根

        close, note = None, ''
        if ref_dt is None:
            note = '缺'
        elif name == '富时A50':
            # v2.19: A50 双窗口取价（SGX T+1 时段：17:00-05:15 夜段 + 09:00-16:35 日段）。
            #   MinLine 的表 = "当前交易时段"（09:00 新日段开盘时滚动），每天只有一张：
            #   窗口2（11:30-13:00）今日 11:30 的笔就在当前表里 → 直接按节点取；
            #   窗口1（09:30 前）"前一交易日 15:00"在上一张已滚动的表里 → 当前表取不到，
            #   兜底链：MinLine(≤15:00 最后一笔, 覆盖"表尚未滚动"的清晨轮次)
            #         → 日K前一交易日那根 close（16:35 收盘口径，时间跨度略长但方向正确）
            #         → v1.8 继承（同 ref 沿用上一轮云端值）。
            if bars_ml:
                try:
                    close, st, hit_dt = ref_price_from_bars(bars_ml, ref_dt, max_gap_hours=40,
                                                            now=now, allow_stale=True)
                except Exception:
                    close = None
            if close is None and a50_kind == 'ref15prev':
                # 日K兜底：前一交易日那根 close = 16:35 收盘。仅窗口1用（有总比缺好）；
                # ref_text 标注真实口径（15:00笔取不到时显示 16:35 收盘），不冒充 15:00。
                try:
                    _d, _c = sina_dailyk_closed_bar('CHA50CFD', now, exclude_today=True)
                    if _c is not None and _d == ref_dt.date().isoformat():
                        close = _c
                        ref_text = f'{ref_dt:%m-%d} 16:35收'
                        hit_dt = ref_dt.replace(hour=16, minute=35)
                except Exception:
                    close = None
            if close is None:
                note = '缺'   # v1.8 继承机制按同 ref 顶住
        elif name == '伦敦银现货':
            # v1.1: 新浪当日分时优先（新鲜），5 日线兜底（可跨日）
            if bars_ml:
                try:
                    close, st, hit_dt = ref_price_from_bars(bars_ml, ref_dt, max_gap_hours=26,
                                                    now=now, allow_stale=True)
                except Exception:
                    close = None
            if close is None:
                try:
                    bars5 = sina_5day_minline('XAG')
                    close, st, hit_dt = ref_price_from_bars(bars5, ref_dt, now=now)
                except Exception:
                    close = None
            if close is None:
                note = '缺'
        elif name == '美原糖':
            # v1.13（用户口径）：所有品种统一以"国内 15:00 收盘"为基准价。
            #   原糖自身时段 15:30 → 次日 01:00，所以 15:00 那一刻它【没有成交】。
            #   day 档（15:00 基准）：取"15:00 之后的第一笔"（≈它今天开盘的价），
            #     这样时间跨度与其他品种基本一致，而不是退到 14 小时前（今晨 01:00 的收盘价）。
            #   m1015 / m1130 / night 档：15:00 之后的价还没产生（或基准本就是 23:00），
            #     保持"取 ≤ 节点最后一笔"的通用逻辑。
            #   分时表取不到时（如次日表已滚动）交给 v1.8 继承机制按同 ref 顶住，不降级、不显示缺。
            if mode == 'day' and bars_ml:
                for _dt, _c in bars_ml:
                    if _dt >= ref_dt:
                        close, hit_dt = _c, _dt
                        break
            if close is None and bars_ml:
                try:
                    close, st, hit_dt = ref_price_from_bars(bars_ml, ref_dt, max_gap_hours=26,
                                                    now=now, allow_stale=True)
                except Exception:
                    close = None
            if close is None and secid:
                try:
                    close, st, hit_dt = ref_price_from_bars(bars_map.get(secid, []), ref_dt, now=now)
                    if st != 'ok':
                        close = None
                except Exception:
                    close = None
            if close is None:
                note = '缺'   # 下一轮/上一版按同 ref 继承

        elif name == '日橡胶':
            # v1.11: 日盘 14:50 收盘。day 档（15:00 基准）改用"今天日K那根的收盘价"：
            #   该品种成交极稀疏，分时表在收盘前常已无成交（实测最后一笔只到 14:11），
            #   而日K"今天"那根的 close 就是 14:50 的收盘价，且夜盘 16:00 开盘后也不再变。
            #   （用户实测：新浪行情页显示的是 14:50 的数据，即收盘价。）
            if mode == 'day':
                try:
                    _rd, _rc = sina_dailyk_closed_bar('RSS3', now, exclude_today=False)
                    if _rc is not None and _rd == now.date().isoformat():
                        close = _rc
                        ref_text = f'{now:%m-%d} 14:50'          # 语义即"日盘 14:50 收盘"
                        hit_dt = now.replace(hour=14, minute=50, second=0, microsecond=0)
                except Exception:
                    close = None
            if close is None and bars_ml:
                try:
                    close, st, hit_dt = ref_price_from_bars(bars_ml, ref_dt, max_gap_hours=26,
                                                    now=now, allow_stale=True)
                except Exception:
                    close = None
            if close is None:
                try:
                    _d, close = sina_dailyk_closed_bar('RSS3', now, exclude_today=False)
                except Exception:
                    close = None
            if close is None and secid:
                try:
                    close, st, hit_dt = ref_price_from_bars(bars_map.get(secid, []), ref_dt, now=now)
                    if st != 'ok':
                        close = None
                except Exception:
                    close = None
            if close is None:
                note = '缺'
        elif name == '新加坡铁矿石':
            if ref_dt is not None:
                try:
                    bars = sina_minline_today('FEF')
                    close, st, hit_dt = ref_price_from_bars(bars, ref_dt, max_gap_hours=10, now=now)
                except Exception:
                    close = None
            # v1.8: 日K兜底会把口径降级为"时段起点"（如 20:00），优先继承上一版
            # 同参考时点（如 10-15 23:00）的旧值，保持口径一致
            if close is None and ref_dt is not None:
                _p = prev_by_key.get((name, f'{ref_dt:%m-%d %H:%M}'))
                if _p is not None:
                    close = _p['close']
                    note = '继'
            if close is None and ref_dt is not None:
                try:
                    close, ref_show = fef_ref_from_dailyk(ref_dt)
                    hit_dt = ref_show   # v1.10: 该值取自日K的时段起点
                except Exception:
                    close, ref_show = None, None
            if close is None:
                note = '缺'
        elif secid:
            if secid in US_INDEX_MAP:
                # v1.3: 美股指数（标普/道指/纳指）= 最近一个收盘价 vs 更早一个收盘价
                # （两个收盘价相差 1 个交易日；全天固定，不随盘中波动）
                try:
                    bars_us = us_index_daily_bars(US_INDEX_MAP[secid], now, 2)
                except Exception:
                    bars_us = []
                if len(bars_us) >= 2:
                    (d_prev, c_prev), (d_last, c_last) = bars_us
                    close, last = c_prev, c_last  # "收盘价"列=更早一个收盘价，"最新价"列=最近一个收盘价
                    ref_text = f'{d_last[5:]}美'   # 如 "10-14美"
                    flag = False
                    note = ''
                else:
                    last, note = None, '缺'
            else:
                # 商品：新浪当日分时优先（云端稳定），东财 K 线兜底（v1.1）
                if bars_ml:
                    try:
                        close, st, hit_dt = ref_price_from_bars(bars_ml, ref_dt, max_gap_hours=26,
                                                        now=now, allow_stale=True)
                    except Exception:
                        close = None
                if close is None:
                    try:
                        close, st, hit_dt = ref_price_from_bars(bars_map.get(secid, []), ref_dt, now=now)
                        if st != 'ok':
                            note = '缺' if st == 'missing' else '过'
                    except Exception:
                        note = '缺'
            if close is None and not note:
                note = '缺'

        chg = pct = None
        if close is not None and last is not None and close > 0:
            chg = last - close
            pct = chg / close * 100
        # v1.10: 记录"实际取价笔时刻"与"页面显示的起始时刻和它的差"（纯说明用途，不参与任何计算）
        _ref_actual = f'{hit_dt:%m-%d %H:%M}' if hit_dt is not None else None
        # 偏差基准 = 本行「起始时间」列最终显示的那个时刻（优先 ref_text 修正值，其次档位节点 ref_show）
        _nominal = ref_show if ref_text is None else None
        if ref_text is not None and hit_dt is not None:
            _m = re.match(r'^(\d{2})-(\d{2}) (\d{2}):(\d{2})$', ref_text)
            if _m:
                try:
                    _cand = hit_dt.replace(month=int(_m.group(1)), day=int(_m.group(2)),
                                           hour=int(_m.group(3)), minute=int(_m.group(4)),
                                           second=0, microsecond=0)
                    if (_cand - hit_dt).days > 180:
                        _cand = _cand.replace(year=_cand.year - 1)
                    elif (hit_dt - _cand).days > 180:
                        _cand = _cand.replace(year=_cand.year + 1)
                    _nominal = _cand
                except ValueError:
                    _nominal = None
        _gap_min = None
        if hit_dt is not None and _nominal is not None:
            _gap_min = int(round((_nominal - hit_dt).total_seconds() / 60.0))
        rows.append({
            'name': name, 'close': close, 'last': last, 'chg': chg, 'pct': pct,
            'flag': flag, 'note': note, 'code': sina_code,
            'ref': ref_text if ref_text is not None else (f'{ref_show:%m-%d %H:%M}' if ref_show else None),
            'ref_actual': _ref_actual,   # v1.10: 实际取价笔时刻，如 "10-16 10:23"
            'gap_min': _gap_min,         # v1.10: 与「起始时间」列显示时刻的分钟差，如 67
        })

    # ---------------- v1.8：取不到价的续接（后处理） ----------------
    # 场景：轮次跑在"分时时段切换"之后（CME 纽约盘 06:00 起新时段、ICE/CBOT/LME 08:00 起），
    # 旧时段的参考点（23:00 / 01:00 / 02:30 等）已不在"当日分时"里；若东财 K 线也被限流，
    # close 会取空 —— 此时从上一版 data.json 继承同一参考时点（name+ref 完全一致）的旧值，
    # 避免把上一轮已取到的好数据覆盖成空。
    # 美股三指数：接口临时失败（不足 2 根日线）时按名称整体沿用上一版，避免行被清空。
    us_index_names = US_INDEX_NAMES   # v2.18: 提升为模块级常量
    inherit_n = 0
    for row in rows:
        if row['close'] is not None:
            continue
        p = None
        if row.get('ref'):
            p = prev_by_key.get((row['name'], row['ref']))
        if p is None and row['name'] in us_index_names:
            p = prev_by_name.get(row['name'])
            if p is not None and not row.get('ref'):
                row['ref'] = p.get('ref')   # 美股行整体沿用（含参考日期标签）
        # v1.9.1: 换月修正行的过渡期兜底 —— 本轮取不到价且 ref 匹配失败时，
        # 沿用其修正值（连 ref 一并沿用，保持「昨结 换月」口径标注），不再跌回"缺"
        # v1.27: 无月份合约品种（现货）的「换月修正行」必为误报产物，不走这条兜底
        #   —— 否则会把误报的昨结口径继承到另一个档位/参考时点（prev_special 构建处
        #   已排除，此处是第二道防线，防止日后改动把防线拆掉）。
        # v1.29（D-09）：必须【同档】才继承 —— 原油两档同名同 code，原实现只按
        #   name 查，02:30 档取价失败时会继承 23:00 档的 close 与 ref，报出跨档位的
        #   错误统计结果。档位取本行 ref 的 HH:MM；解析不出则不继承（保守跌回「缺」）。
        if p is None and not is_no_contract(row['name']):
            _slot17 = _ref_slot(row.get('ref'))
            if _slot17:
                p = prev_special.get((row['name'], _slot17))
                if p is not None:
                    row['ref'] = p.get('ref')
                    if row['ref'] == '换月':
                        row['ref'] = '昨结'   # v1.20: 旧版「换月」大字行平滑迁移到新形态（主文字=昨结）
        if p is None:
            continue
        row['close'] = p['close']
        row['ref_actual'] = p.get('ref_actual')   # v1.10: 说明字段一并继承，保持口径一致
        row['gap_min'] = p.get('gap_min')
        if row['last'] is None:
            row['last'] = p.get('last')
        # v1.24 口径迁移：美铜由「美元/磅」改为「美分/磅」对外报价。
        # 旧 data.json 里继承来的起始价是美元口径（6.18），而本轮 last 已是美分（610.8）
        # → 偏离超 25% 且 ×100 后回到正常 = 旧口径，×100 迁移到新口径。
        # （反向去污同理：若将来口径再反转，这条也能兜住 ÷100 的方向。）
        if row['close'] is not None and row['last'] and row['last'] > 0 \
                and abs(row['close'] - row['last']) / row['last'] > 0.25:
            if abs(row['close'] * 100.0 - row['last']) / row['last'] <= 0.25:
                print(f"口径迁移: {row['name']} 继承起始价 {row['close']} 为旧美元口径，"
                      f"×100 迁到美分 {row['close'] * 100.0:.3f}")
                row['close'] = row['close'] * 100.0
            elif abs(row['close'] / 100.0 - row['last']) / row['last'] <= 0.25:
                print(f"口径迁移: {row['name']} 继承起始价 {row['close']} 为旧美分口径，"
                      f"÷100 迁到美元 {row['close'] / 100.0:.5f}")
                row['close'] = row['close'] / 100.0
        if p.get('roll') == 'fix':
            # v1.16: 换月修正行的继承要连"换月"身份一起继承 ——
            # 否则下一轮页面小标消失，且 close 仍是修正口径却没了说明
            row['roll'] = 'fix'
            row['note'] = '换月'
            row['roll_src'] = p.get('roll_src')   # v1.17: 原参考时点一并继承，续存链不断
        elif row.get('note') == '缺':
            row['note'] = '继'
        if row['close'] is not None and row['last'] is not None and row['close'] > 0:
            row['chg'] = row['last'] - row['close']
            row['pct'] = row['chg'] / row['close'] * 100
        inherit_n += 1
    if inherit_n:
        print(f'续接: {inherit_n} 行继承上一版数据')

    # ---------------- v1.9：美股防回退 ----------------
    # 数据源偶尔会撤回"最近一根日线"（如 2026-10-16 新浪 .INX 短暂撤下 10-15 那根，
    # 5736→5735 根），导致页面倒退回前一天。市场数据只向前：
    # 若本轮算出的最新日线比上一版 data.json 的更旧，则保留上一版整行。
    rollback_keep = 0
    for row in rows:
        if row['name'] not in us_index_names:
            continue
        p = prev_by_name.get(row['name'])
        if not p or p.get('close') is None:
            continue
        cur_d = us_ref_date(row.get('ref'), now.date())
        old_d = us_ref_date(p.get('ref'), now.date())
        if cur_d and old_d and cur_d < old_d:
            row['close'], row['last'] = p['close'], p.get('last')
            row['ref'], row['chg'], row['pct'] = p.get('ref'), p.get('chg'), p.get('pct')
            row['ref_actual'], row['gap_min'] = p.get('ref_actual'), p.get('gap_min')
            row['note'] = '防退'
            rollback_keep += 1
            print(f"防回退: {row['name']} 本轮源数据({cur_d})落后于上一版({p.get('ref')})，保留上一版")
    if rollback_keep:
        print(f'美股防回退: {rollback_keep} 行保留上一版')

    # ---------------- v2.18：美股三行同批对齐 ----------------
    # 放在防回退之后：对齐可能有意把某行退到共同日期，不能再被防回退拉回去。
    align_us_index_rows(rows, now)

    # ---------------- v1.16：换月修正（锚定法，优先于旧价格区间检测） ----------------
    # 判据：本轮主力合约锚 != 上一轮锚（用户方案：CL0 等价的具体合约变了 = 换月）。
    # 处理（两步，优先"穿越换月"而不是简单打补丁）：
    #   ① 拉【新合约】自己的当日分时表，按本行参考时点重新取价
    #      —— 新合约在换月前也在交易，能拿到"那个时点的新合约真实价"，
    #      涨跌口径无缝连续，「起始时间」列保持原时点不变；
    #   ② 分时取不到（远月流动性差等）→ 退化为：参考价 := 新合约昨结算，
    #      「起始时间」列标「换月」。
    # 锚定法覆盖的品种不再走 v1.9/v1.14/v1.15 的旧价格区间检测（避免旧判据误伤）。
    roll16_fix = 0
    bars_by_contract = {}   # 新合约分时表缓存：contract -> [(dt, price)]
    for row in rows:
        code = row.get('code')
        if not code or not code.startswith('hf_'):
            continue
        sym = code[3:]
        if sym not in rollover_syms:
            continue
        old_c, new_c = rollover_syms[sym]
        ref_dt = None
        _m = re.match(r'^(\d{2})-(\d{2}) (\d{2}):(\d{2})$', row.get('ref') or '')
        if _m:
            try:
                ref_dt = now.replace(month=int(_m.group(1)), day=int(_m.group(2)),
                                     hour=int(_m.group(3)), minute=int(_m.group(4)),
                                     second=0, microsecond=0)
                if (ref_dt - now).days > 180:
                    ref_dt = ref_dt.replace(year=ref_dt.year - 1)
                elif (now - ref_dt).days > 180:
                    ref_dt = ref_dt.replace(year=ref_dt.year + 1)
            except ValueError:
                ref_dt = None
        # v1.31（D-12）：ref_dt 落在【未来】时拒绝穿越。
        #   ref_price_from_bars 遇到第一根 dt > now 就 break，best 退化成【表末根】
        #   = 当前价 → 穿越静默变成"close := 当前价"，给出 pct≈0 的假结果。
        #   可达路径：ref 从陈旧 data.json 继承、或跨年边界重建年份。
        #   不能 clamp 到 now（那仍会取表末根），必须直接放弃穿越退昨结。
        if ref_dt is not None and ref_dt > now:
            print(f'换月穿越放弃(参考点在未来): {row["name"]} '
                  f'ref_dt={ref_dt:%m-%d %H:%M} > now={now:%m-%d %H:%M} —— '
                  f'否则会退化成取表末根（=当前价），给出 pct≈0 的假结果')
            ref_dt = None
        new_close, new_hit = None, None
        if ref_dt is not None:
            if new_c not in bars_by_contract:
                try:
                    bars_by_contract[new_c] = sina_minline_today(new_c)
                except Exception:
                    bars_by_contract[new_c] = []
            _bc = bars_by_contract[new_c]
            if _bc:
                try:
                    new_close, _st, new_hit = ref_price_from_bars(
                        _bc, ref_dt, max_gap_hours=26, now=now, allow_stale=True)
                except Exception:
                    new_close = None
        # v1.28: 统一口径护栏（v1.23 只覆盖穿越分支；退化/续存分支此前完全无护栏）。
        # 偏离 > 25% 先试 ×100 / ÷100 还原，都还原不了才放弃穿越退昨结。
        # 美铜事故实录：美分值 618.873 未换算，对美元最新价 6.17 算出 -99%。
        if new_close is not None:
            new_close, _ok16 = guard_close_caliber(
                new_close, row.get('last'),
                fallback_last=(contracts_now.get(sym) or {}).get('prev_settle')
                              or (sina_map.get(code) or {}).get('prev_settle'))
            if not _ok16:
                print(f'换月穿越护栏: {row["name"]} 穿越价偏离最新价 '
                      f'{row["last"]} 超 25%，疑口径污染，退昨结')
                new_close = None
        # v1.30（D-07）：取价笔必须真落在原参考时点附近，否则不算"穿越"。
        if new_close is not None and cross_gap_too_far(ref_dt, new_hit):
            print(f'换月穿越放弃(取价笔偏离原时点): {row["name"]} 新合约 {new_c} '
                  f'最近一笔 {new_hit:%m-%d %H:%M} 距参考点 {ref_dt:%m-%d %H:%M} '
                  f'超 {CROSS_MAX_GAP_HOURS}h —— 退昨结')
            new_close = None
        # v1.30（D-06）：同值不改标 —— 数值没变却打换月标，是铁矿 89.42 误标的机制。
        if new_close is not None and is_same_price(new_close, row.get('close')):
            print(f'换月穿越不改标: {row["name"]} 新合约 {new_c} 在原时点的价 '
                  f'{new_close} 与当前起始价相同 —— 已是新合约口径，无需修正')
            continue
        if new_close is not None:
            # ① 穿越成功：参考价 = 新合约在原时点的真实价，ref 文本保持原时点
            row['close'] = new_close
            row['note'] = '换月'
            row['roll'] = 'fix'
            row['ref_actual'] = f'{new_hit:%m-%d %H:%M}' if new_hit else None
            row['gap_min'] = (int(round((ref_dt - new_hit).total_seconds() / 60.0))
                              if new_hit and ref_dt else None)
        else:
            # ② 退化：参考价 := 新合约昨结算（优先合约快照的昨结，其次主连快照昨结）
            ps = (contracts_now.get(sym) or {}).get('prev_settle') \
                or (sina_map.get(code) or {}).get('prev_settle')
            if not ps or ps <= 0:
                # v1.30（D-08）：确认换月但既穿越失败又无昨结 —— 原本静默 continue，
                #   行保留未修正的起始价且【无任何标记】：v1.17 因 sym in rollover_syms
                #   拒绝处理、遗留通道因 sym in contracts_now 拒绝处理，而 v1.18 仍写
                #   ref_contract → 前端可能亮「切月中」，后台却是一条干净未修正无标记的行。
                #   改为留痕 roll='suspect'，供数据层审计与前端提示。
                row['roll'] = 'suspect'
                row['note'] = '换月未修正'
                print(f'换月修正放弃(无昨结): {row["name"]} —— 起始价口径可能失真，'
                      f'已标记 roll=suspect')
                continue
            # v1.28: 退化分支此前【完全没有护栏】—— 同样的口径污染只要落在昨结上
            #   就会直接写进起始价并被续存逐轮复制。此处补齐。
            ps, _ok16b = guard_close_caliber(ps, row.get('last'))
            if not _ok16b:
                print(f'换月修正放弃(昨结口径污染): {row["name"]} 昨结偏离最新价 '
                      f'{row["last"]} 超 25% —— 保留原值，不做修正')
                continue           # 宁可显示原值，不可显示错值
            row['roll_src'] = row.get('ref')   # v1.17: 记下原参考时点，供跨轮续存匹配
            row['close'] = ps
            row['ref'] = '昨结'   # v1.20: 主文字=基准真身（昨结），「换月」降为前端小标（index v2.24 配套）
            row['note'] = '换月'
            row['roll'] = 'fix'
            row['ref_actual'] = None
            row['gap_min'] = None
        if row['last'] is not None and row['close'] > 0:
            row['chg'] = row['last'] - row['close']
            row['pct'] = row['chg'] / row['close'] * 100
        roll16_fix += 1
        print(f"换月修正(锚定法): {row['name']} {old_c}→{new_c}，参考价 -> {row['close']}")
    if roll16_fix:
        print(f'换月修正(锚定法): {roll16_fix} 行')

    # ---------------- v1.17：换月修正的跨轮续存 + 参考价口径自检（2026-10-24 布伦特事故） ----------------
    # 事故复盘：锚定法换月修正只在「锚变化的那一轮」执行 —— 10-24 08:28 轮修正成功
    #（布伦特 close=OIL2701 口径 111.379，实际 +0.65%），但 10:16 轮锚没再变、不做修正，
    # 正常取价从主连【拼接】分时表把老合约口径价 116.114 取了回来，覆盖修正值
    # → 页面假跌 -3.45%（日线根本没有这种跌幅，同期 WTI 还是涨的）。
    # 根因：roll='fix' 身份只在「本轮取不到价」时才继承；本轮取到了价（口径错）身份即丢，
    # 修正链一断就永久失效。
    # 修复两级：
    #   ① 续存：上一版同行是修正行、本轮锚没再变 → 整套沿用上一版修正口径
    #    （穿越口径最优；last 仍用本轮最新，chg/pct 重算）；
    #   ② 自检（用户思路"参考日线"的落地，不依赖历史链）：锚定成功的品种，参考价
    #     必须落在【当前主力月份合约】最近 2 根日K的 [min(low), max(high)] 内 ——
    #     参考时点本来就在这两根日K覆盖的时段里，同口径价出区间物理上不可能；
    #     出区间 = 参考价是老合约口径。失真幅度 ≈ 两合约价差，小到检不出的失真
    #     本身不痛（自适应阈值）。触发后两级修正与锚定法同款：穿越 → 退昨结。
    # 边界：A50 双窗口（v2.19）跳过 —— 窗口口径特殊，维持「换月全靠锚定法」现状；
    #       月份合约日K拉不到 / 有效根不足 / 数据过旧（见 month_kline_range）
    #       → 放弃自检维持原值，宁漏检不误伤。
    fix17_keep = fix17_kline = 0
    prev_fix = {}      # (name, 原参考时点文本) -> 上一版修正行（roll='fix 且有 close）
    for _r in prev_rows:
        if _r.get('roll') == 'fix' and _r.get('close') is not None:
            # 退化口径行 ref 已被改成「换月」，用 roll_src 还原原时点；穿越口径行 ref 本身就是原时点
            prev_fix.setdefault((_r.get('name'), _r.get('roll_src') or _r.get('ref')), _r)
    _k17 = {}          # 月份合约日K区间缓存：contract -> (lo, hi, first_date, last_date) | False
    for row in rows:
        code = row.get('code')
        if not code or not code.startswith('hf_') or row.get('close') is None:
            continue
        sym = code[3:]
        if sym == 'CHA50CFD':
            continue               # A50 双窗口（v2.19）：口径特殊，跳过续存与自检
        info = contracts_now.get(sym)
        if not info:
            continue               # 锚定判不出主力：不猜口径，维持原值（旧通道兜底）
        if '换月' in (row.get('note') or '') or row.get('roll') == 'fix':
            continue               # 本轮已被修正（锚定法 / 旧通道 / 续存继承），不重复处理
        if sym in rollover_syms:
            continue               # 本轮刚判换月：上面 v1.16 段已修
        # ① 续存：上一版同行是修正行 + 本轮锚没再变 → 沿用上一版修正口径
        p17 = prev_fix.get((row['name'], row.get('ref')))
        _keep17 = (p17 is not None and prev_contracts.get(sym) == info['contract'])
        if _keep17:
            # v1.28: 续存值也要过口径护栏 —— 美铜污染值正是被这条路径逐轮复制、
            #   两天不自愈的。此处补齐护栏，污染时【不沿用】、转交下面的自检重新判定。
            _c17, _ok17 = guard_close_caliber(
                p17['close'], row.get('last'),
                fallback_last=info.get('prev_settle'))
            if not _ok17:
                print(f'换月续存放弃(口径污染): {row["name"]} 上一版修正值 '
                      f'{p17["close"]} 偏离最新价 {row["last"]} 超 25% —— 不沿用，转自检')
                _keep17 = False
            else:
                p17 = dict(p17, close=_c17)   # 用护栏还原后的值（如 ×100 迁移）
        if _keep17:
            row['close'] = p17['close']
            row['ref'] = p17.get('ref')
            if row['ref'] == '换月':
                row['ref'] = '昨结'   # v1.20: 旧版「换月」大字行平滑迁移到新形态（主文字=昨结）
            row['ref_actual'] = p17.get('ref_actual')
            row['gap_min'] = p17.get('gap_min')
            row['roll_src'] = p17.get('roll_src')
            row['note'] = '换月'
            row['roll'] = 'fix'
            if row['last'] is not None and row['close'] > 0:
                row['chg'] = row['last'] - row['close']
                row['pct'] = row['chg'] / row['close'] * 100
            fix17_keep += 1
            print(f"换月续存: {row['name']}（{row.get('ref')}）沿用上一版修正口径 {row['close']}")
            continue
        # ② 自检：参考价 vs 当前主力合约日K区间
        # v1.28 ②：先算参考时点 —— 自检判据成立的前提是「参考时点本来就在这两根
        #   日K覆盖的时段里」，必须能校验参考点覆盖（见 month_kline_range）。
        ref_dt17 = None
        _m17 = re.match(r'^(\d{2})-(\d{2}) (\d{2}):(\d{2})$', row.get('ref') or '')
        if _m17:
            try:
                ref_dt17 = now.replace(month=int(_m17.group(1)), day=int(_m17.group(2)),
                                       hour=int(_m17.group(3)), minute=int(_m17.group(4)),
                                       second=0, microsecond=0)
                if (ref_dt17 - now).days > 180:
                    ref_dt17 = ref_dt17.replace(year=ref_dt17.year - 1)
                elif (now - ref_dt17).days > 180:
                    ref_dt17 = ref_dt17.replace(year=ref_dt17.year + 1)
            except ValueError:
                ref_dt17 = None
        # v1.31（D-12）：参考点落在未来时拒绝穿越（同 v1.16）——
        #   否则 ref_price_from_bars 会退化成取表末根（=当前价），给出 pct≈0 的假结果。
        if ref_dt17 is not None and ref_dt17 > now:
            print(f'换月自检穿越放弃(参考点在未来): {row["name"]} '
                  f'ref_dt={ref_dt17:%m-%d %H:%M} > now={now:%m-%d %H:%M}')
            ref_dt17 = None
        rng17 = _k17.get(info['contract'])
        if rng17 is None:
            rng17 = month_kline_range(info['contract']) or False
            _k17[info['contract']] = rng17
            time.sleep(0.15)
        if not rng17:
            continue
        lo17, hi17, _first17, _last17 = rng17
        # v1.28 ②：参考点必须真落在返回的 n 根日K覆盖范围内，否则判据不成立。
        #   night_ref_point 可返回最多 20 天前的参考点，此时参考价必然落在最近 2 根
        #   日K区间之外 → 原实现会无条件触发自检并把老时点的价"修正"成当前价。
        if not ref_point_covered(ref_dt17, _first17, _last17):
            print(f'换月自检跳过(参考点未被日K覆盖): {row["name"]} 参考点 '
                  f'{ref_dt17:%m-%d} 不在 {info["contract"]} 日K范围 '
                  f'[{_first17}, {_last17}] 内 —— 判据不成立，放弃自检')
            continue
        # v1.24: 美铜改美分口径后，新浪日K（本来就是美分）与参考价同口径，无需再换算。
        # （旧版此处 ÷100 转美元；v1.24 起全链路统一美分，该换算已移除 ——
        #   v1.31 起 SINA_CENT_TO_DOLLAR 符号本身也已删除。）
        _pad17 = (hi17 - lo17) * 0.02
        if lo17 - _pad17 <= row['close'] <= hi17 + _pad17:
            continue               # 区间内：口径正常
        # 出区间 → 参考价口径失真，两级修正（与锚定法同款）
        new_close17, new_hit17 = None, None
        if ref_dt17 is not None:
            if info['contract'] not in bars_by_contract:
                try:
                    bars_by_contract[info['contract']] = sina_minline_today(info['contract'])
                except Exception:
                    bars_by_contract[info['contract']] = []
            _bc17 = bars_by_contract[info['contract']]
            if _bc17:
                try:
                    new_close17, _st17, new_hit17 = ref_price_from_bars(
                        _bc17, ref_dt17, max_gap_hours=26, now=now, allow_stale=True)
                except Exception:
                    new_close17 = None
        # v1.28: 统一口径护栏（与 v1.16 同款，含 ×100 / ÷100 还原能力）
        if new_close17 is not None:
            new_close17, _ok17b = guard_close_caliber(
                new_close17, row.get('last'),
                fallback_last=info.get('prev_settle'))
            if not _ok17b:
                new_close17 = None
        # v1.30（D-07）：取价笔必须真落在原参考时点附近，否则不算"穿越"。
        if new_close17 is not None and cross_gap_too_far(ref_dt17, new_hit17):
            print(f'换月自检穿越放弃(取价笔偏离原时点): {row["name"]} '
                  f'最近一笔 {new_hit17:%m-%d %H:%M} 距参考点 {ref_dt17:%m-%d %H:%M} '
                  f'超 {CROSS_MAX_GAP_HOURS}h —— 退昨结')
            new_close17 = None
        old_close17 = row['close']
        if new_close17 is not None and is_same_price(old_close17, new_close17):
            # 日K只是覆盖不全，重新取到的同合约原价已经反驳“口径失真”。
            # 数值没变却写 roll='fix'，正是 2026-11-26 铁矿 89.42 误报的来源。
            print(f"换月自检不改标: {row['name']} 重新取价仍为 {new_close17}，"
                  f"日K区间 [{lo17}, {hi17}] 不覆盖该真实时点")
            continue
        row['roll_src'] = row.get('ref')
        if new_close17 is not None:
            # 穿越成功：参考价 = 新合约在原时点的真实价，ref 文本保持原时点
            row['close'] = new_close17
            row['ref_actual'] = f'{new_hit17:%m-%d %H:%M}' if new_hit17 else None
            row['gap_min'] = (int(round((ref_dt17 - new_hit17).total_seconds() / 60.0))
                              if new_hit17 and ref_dt17 else None)
        else:
            ps17 = info.get('prev_settle')
            if not ps17 or ps17 <= 0:
                row.pop('roll_src', None)
                print(f'换月自检跳过(无昨结): {row["name"]}')
                continue               # 无昨结可用：放弃修正，维持原值
            # v1.28: 自检退化分支此前【完全没有护栏】，补齐。
            ps17, _ok17c = guard_close_caliber(ps17, row.get('last'))
            if not _ok17c:
                row.pop('roll_src', None)
                print(f'换月自检放弃(昨结口径污染): {row["name"]} 昨结偏离最新价 '
                      f'{row["last"]} 超 25% —— 保留原值，不做修正')
                continue               # 宁可显示原值，不可显示错值
            row['close'] = ps17
            row['ref'] = '昨结'   # v1.20: 主文字=基准真身（昨结），「换月」降为前端小标（index v2.24 配套）
            row['ref_actual'] = None
            row['gap_min'] = None
        row['note'] = '换月'
        row['roll'] = 'fix'
        if row['last'] is not None and row['close'] > 0:
            row['chg'] = row['last'] - row['close']
            row['pct'] = row['chg'] / row['close'] * 100
        fix17_kline += 1
        print(f"换月自检修正: {row['name']} 参考价 {old_close17} -> {row['close']}"
              f"（超出 {info['contract']} 日K区间 [{lo17}, {hi17}]，主力锚 {info['contract']}）")
    if fix17_keep or fix17_kline:
        print(f'换月续存: {fix17_keep} 行沿用, 自检修正: {fix17_kline} 行')

    # v1.29: 换月去重已移到【遗留通道之后】（见下方 v1.16.2 段）——
    #   原位置在这里（v1.16 段之后、遗留通道之前），而遗留通道才设置 roll='fix'，
    #   于是锚定失败的品种（原油双档同 code 同 last）会产出两条完全相同的行，
    #   去重已经跑完、拦不住。详见下方注释。

    # ---------------- v1.9：换月检测（参考价失真自动修正） ----------------
    # 主连换月时，若"参考时点"落在换月前（参考价=老合约价），而行情已切到新合约，
    # 页面涨跌幅会失真（例：2026-10-16 美燃油 老合约 4.834 vs 新合约 4.596，
    # 显示假跌 -4.9%，实际约 -1.3%）。
    #
    # v1.31（D-10）：本段注释原先描述的是 v1.9 的【已废弃】判据
    #   （① 参考价与昨结偏离 > 2%；② 参考价不在最近 2 根日K区间内），
    #   与实际代码不符 —— 留着会让人以为"日K区间"仍是判据的一部分
    #   （对应的 sina_dailyk_highlow_range 已随之删除）。实际判据是：
    #   · 通道1 rollover_suspect：最新价落在【当段分时表】[min, max] 区间之外
    #     （同一段分时表 = 同一合约，最新价必然落在区间内；跑出去 = 两源切合约不同步）
    #   · 通道2 rollover_suspect_close：起始价跑出当段分时表区间、且偏离昨结
    #     >= 2.5%（fix）/ 1.5%~2.5%（watch，只记录不动数值）
    #   修正：参考价 := 昨结；ref := '昨结'；note := '换月'。
    # v2.19: 富时A50 不参与旧通道（它的"参考价"是双窗口口径，不来自当段分时表的连续价，
    # 偏离昨结是常态 —— 例：窗口1 的基准是昨日 15:00/16:35，与昨结 16:35 收盘本就不同）。
    # A50 换月完全依赖锚定法（hf_CHA50CFD 实测能锚到具体月份合约）。
    month_fix = 0
    month_watch = 0
    for row in rows:
        code = row.get('code')
        if not code or row.get('close') is None:
            continue
        # v1.27: 无月份合约品种（现货）不参与任何换月判定。
        #   通道1 rollover_suspect 没有 exclude 形参，ROLLOVER_EXCLUDE 拦不住它；
        #   2026-12-04 伦敦银现货就是在这里被误判（分时表滞后 5~29 分钟 + 单边下跌），
        #   起始价被改成昨结，涨跌幅夸大 1.9 倍。详见 ROLLOVER_NO_CONTRACT 注释。
        if is_no_contract(row['name']):
            continue
        sym = code[3:] if code.startswith('hf_') else code
        # v1.16: 锚定法已覆盖的品种（判得出当前主力合约）不再走旧价格区间检测 ——
        # 旧判据依赖"分时表=同一合约"假设，换月点在时段中段时会系统性失效；
        # 锚定法说没换月就是没换月，不让旧通道的结论盖过它。
        if sym in contracts_now:
            continue
        if row['name'] == '富时A50':
            continue   # v2.19: 双窗口口径不适用旧通道，换月全靠锚定法
        if '换月' in (row.get('note') or ''):
            continue   # 本轮已被锚定法修正过
        bars_row = ml_by_sym.get(sym) or []
        ps = (sina_map.get(code) or {}).get('prev_settle')

        # 通道1（v1.14）：最新价跑出当段分时表区间 → 两源切合约不同步
        suspect, why = rollover_suspect(bars_row, row.get('last'), now)
        level = 'fix' if suspect else None

        # 通道2（v1.15）：起始价跑出区间 + 明显偏离昨结 → 跨换月线被继承钉住
        if level != 'fix':
            lv2, gap2, why2 = rollover_suspect_close(
                bars_row, row.get('close'), ps, now=now,
                exclude=bool(ROLLOVER_EXCLUDE.get(row['name'])))
            if lv2:
                level, why = lv2, why2
                # v1.31（D-10）：roll_gap 前端不读，是【纯排查字段】—— 通道2 判定时
                #   起始价偏离昨结的百分比。保留它是因为换月误报排查时需要这个数，
                #   但它不参与任何判定，也不出现在页面上。
                row['roll_gap'] = round(gap2 * 100, 2)

        # 手工覆盖
        if not level and row['name'] in ROLLOVER_OVERRIDE:
            level, why = 'fix', '手工覆盖表指定'

        if level == 'watch':
            row['roll'] = 'watch'      # 只留痕，不动数值（零风险观察档）
            month_watch += 1
            print('换月观察: %s（%s）' % (row['name'], why))
            continue
        if level != 'fix':
            continue
        if not ps or ps <= 0:
            continue
        # v1.28: 遗留通道（v1.9）也是写值点，此前【完全没有护栏】——
        #   未锚定品种（夜盘 LME、锚定失败品种）走这条路时，昨结口径污染会直接
        #   写进起始价。补齐后六个写值点全覆盖。
        ps, _ok9 = guard_close_caliber(ps, row.get('last'))
        if not _ok9:
            print(f'换月修正放弃(昨结口径污染): {row["name"]} 昨结偏离最新价 '
                  f'{row["last"]} 超 25% —— 保留原值，不做修正')
            continue           # 宁可显示原值，不可显示错值
        # v1.30（D-06）：同值不改标 —— 昨结与当前起始价相同说明无需修正，
        #   数值没变却打换月标 + 改 ref，是铁矿 89.42 误标的同一机制。
        if is_same_price(ps, row.get('close')):
            print(f'换月修正不改标: {row["name"]} 昨结 {ps} 与当前起始价相同 —— 无需修正')
            continue
        close = row['close']
        row['close'] = ps
        row['ref'] = '昨结'   # v1.20: 主文字=基准真身（昨结），「换月」降为前端小标（index v2.24 配套；
                              #   v1.15.1 曾要求整列只显示"换月"二字，v1.20 起由小标承担提示职责）
        row['note'] = '换月'
        row['ref_actual'] = None   # v1.10: "昨结算"不对应任何一笔分时，说明字段置空
        row['gap_min'] = None
        row['roll'] = 'fix'
        if row['last'] is not None:
            row['chg'] = row['last'] - ps
            row['pct'] = row['chg'] / ps * 100
        month_fix += 1
        print(f"换月修正: {row['name']} 参考价 {close} -> 昨结 {ps}（{why}）")
    if month_fix or month_watch:
        print(f'换月检测: {month_fix} 行已修正, {month_watch} 行只记录')
    else:
        print('换月检测: 未发现疑似换月失真')

    # ---------------- v1.16.2：换月去重（v1.29 移到此处）----------------
    # 原油这类同品种分两档（23:00 / 02:30）的品种，换月修正后两行都退化为
    # 「同一个新合约昨结 + 同一个最新价」，数字完全重复，页面上并排显示两条
    # 毫无意义（用户要求只留一条）。
    # 判定严格：同 code + 都 roll='fix' + close/last/chg 全等才去重；
    # 正常轮次两档参考时点不同、价格不同，绝不会触发。
    #
    # v1.29（D-05）：原位置在 v1.16 段之后、遗留通道【之前】，而遗留通道才设置
    #   roll='fix' —— 锚定失败的品种（此时两行都走遗留通道，bars_row 与 last
    #   完全相同）会产出两条数值全等的行，而去重已经跑完、拦不住。
    #   移到遗留通道之后，两条路径产出的重复行都能被拦住。
    _seen_dup = {}
    _dedup_rows = []
    for row in rows:
        if row.get('roll') == 'fix' and row.get('code'):
            _k = (row['code'], row.get('close'), row.get('last'), row.get('chg'))
            if _k in _seen_dup:
                print(f"换月去重: {row['name']}（{row.get('ref')}）与上一条数值全等，去掉重复行")
                continue
            _seen_dup[_k] = True
        _dedup_rows.append(row)
    rows = _dedup_rows

    # ---------------- v1.18 (L1): 昨结指纹（ref_prev / ref_prev_date）----------------
    # 给每行写入「起始价口径合约的昨结算」+「该昨结的数据日期」。前端实时通道快照
    # 的昨结（腾讯/新浪 f[7]，每 15 秒都在返回）与之比对：同交易日但不相等（>0.1%）
    # = 实时口径 ≠ 起始价口径 = 换月拉锯脱节 → 页面「起始时间」列标「切月中」
    #（前端 v2.22 配套）。轮次间隙（GitHub 丢任务 / 两轮之间）的口径振荡从此可见
    # —— 2026-10-26 美豆粕事故的根治项。
    # 锚定失败（contracts_now 无该品种，如夜盘 LME）或昨结缺失 → 不写字段，前端跳过。
    # 口径对应关系：锚定合约 = 起始价口径合约（正常取价走主连分时表 = 锚定合约口径；
    # 换月修正 / v1.17 续存后 close 也是锚定合约口径；L2 去抖回滚旧锚后同理，自洽）。
    _ref_prev_n = 0
    for row in rows:
        code = row.get('code')
        if not code or not code.startswith('hf_'):
            continue
        sym = code[3:]
        _info18 = contracts_now.get(sym)
        if not _info18:
            continue
        _ps18 = _info18.get('prev_settle')
        if _ps18 and _ps18 > 0:
            row['ref_prev'] = _ps18
            _ref_prev_n += 1
            # v1.19 (L1b): 锚合约代码写进行字段。前端「切月中」第二层验证用它经中转拉
            # 锚合约昨结，与同请求的主连昨结比对，治每日结算翻页的假阳性（前端 v2.23 配套）。
            # v1.31（D-13）：ref_contract 与 ref_prev【同门槛】。原本无昨结也照写 ——
            #   L2 去抖回滚后锚可能是旧合约且 prev_settle=None，前端 refreshAnchor
            #   会跳过 pv<=0 的空壳（安全），但若昨结是陈旧非零值则会亮一个
            #   永久「切月中」直到下次锚定成功。无昨结就不该声称锚合约口径。
            row['ref_contract'] = _info18['contract']
        if _info18.get('date'):
            row['ref_prev_date'] = _info18['date']
    print(f'昨结指纹: {_ref_prev_n} 行写入 ref_prev')

    em_ok = em_snap_ok and kline_fail < 3
    mode_title = {'day': '对比15:00涨跌统计（日间）',
                  'm1015': '对比10:15涨跌统计',
                  'm1130': '对比11:30涨跌统计'}.get(mode, '隔夜涨跌统计')
    data = {
        'generated_at': f'{now:%Y-%m-%d %H:%M}',
        'mode': mode,
        'title': mode_title,
        'mode_desc': '日间（对比今日15:00）' if mode == 'day' else '隔夜',
        'ref_desc': ref_desc,
        # v2.16.1: 前端版本号 —— 页面拿它和自己内置的 UI_VER 比对，
        # 不一致就自动重载（解决"页面常驻打开时旧 JS 永远不更新"的问题）
        'ui': '2.32',
        'em_ok': em_ok,
        'sina_ok': sina_ok,
        'kline_fail': kline_fail,
        # v1.16: 主力合约锚（{sym: 'CL2612'}）。本轮判不出的品种沿用上一轮锚，
        # 保证"跨轮比对"不断链；页面顺带展示当前主力合约。
        'contracts': {**prev_contracts,
                      **{s: i['contract'] for s, i in contracts_now.items()}},
        # v1.29: 每个锚最后一次被本轮 contracts_now 确认的时间戳。
        #   前端不读此字段（零影响）；仅供下一轮识别僵尸锚（见僵尸锚剔除）。
        #   僵尸锚已在上面从 prev_contracts/prev_seen 剔除，不会再写盘。
        'contracts_seen': {**prev_seen,
                           **{s: f'{now:%Y-%m-%d %H:%M}' for s in contracts_now}},
        'rows': rows,
    }
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data.json')
    write_json_atomic(out, data)
    # v1.10: 顺带把"实际取价笔"的偏移情况打到日志里，方便一眼看出稀疏品种
    _gaps = [(r['name'], r['gap_min']) for r in rows if r.get('gap_min') is not None]
    if _gaps:
        _off = [(n, g) for n, g in _gaps if abs(g) >= 3]
        _msg = f'实际取价笔: {len(_gaps)} 行有记录'
        if _off:
            _msg += f', 其中偏离标称节点 >=3 分钟 {len(_off)} 行: ' + \
                    ', '.join(f'{n}{g:+d}分' for n, g in sorted(_off, key=lambda x: -abs(x[1]))[:8])
        print(_msg)

    ok_n = sum(1 for r in rows if r['pct'] is not None)
    print(f'完成: {ok_n}/{len(rows)} 个品种有涨跌幅, 耗时 {time.time() - t0:.0f} 秒')
    print(f'已写入 {out}')

def main_us_only():
    """v1.8：--us-only 轻量模式 —— 只重取美股三行（标普/道指/纳指）。
    用途：清晨 07:45 轮补最新已收盘日线（新浪美股日K更新晚于 05:30 判据）。
    其他行、generated_at 均保持不动；美股行无变化时不写文件（git 不产生提交）。
    日线「已收盘」判据与主流程一致（日线日期次日北京 05:30 之后）。"""
    t0 = time.time()
    now = now_cn()
    print(f'us-only 模式 · 当前北京时间: {now:%Y-%m-%d %H:%M:%S}')
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data.json')
    try:
        with open(out, encoding='utf-8') as f:
            data = json.load(f)
    except Exception as e:
        print(f'读取 data.json 失败({type(e).__name__})，退出')
        return
    idx_secid = {name: sid for name, group, sid, sina_code in VARIETIES if sid in US_INDEX_MAP}
    changed = 0
    for row in data.get('rows', []):
        secid = idx_secid.get(row.get('name'))
        if secid is None:
            continue
        try:
            bars_us = us_index_daily_bars(US_INDEX_MAP[secid], now, 2)
        except Exception as e:
            bars_us = []
            print(f"{row['name']}: 日K接口失败({type(e).__name__})")
        if len(bars_us) < 2:
            print(f"{row['name']}: 已收盘日线不足 2 根，跳过")
            continue
        (d_prev, c_prev), (d_last, c_last) = bars_us
        new_ref = f'{d_last[5:]}美'
        # v1.9: 防回退 —— 本轮日线若比 data.json 现有的更旧（源数据撤回抖动），跳过不动
        cur_d = us_ref_date(new_ref, now.date())
        old_d = us_ref_date(row.get('ref'), now.date())
        if cur_d and old_d and cur_d < old_d:
            print(f"{row['name']}: 日线回退保护（本轮 {new_ref} 落后于现有 {row.get('ref')}），跳过")
            continue
        if (row.get('close') != c_prev or row.get('last') != c_last
                or row.get('ref') != new_ref):
            row['close'], row['last'] = c_prev, c_last
            row['ref'] = new_ref
            row['chg'] = c_last - c_prev
            row['pct'] = row['chg'] / c_prev * 100 if c_prev else None
            row['flag'] = False
            row['note'] = ''
            changed += 1
            print(f"{row['name']}: -> {new_ref} 收盘={c_prev} 最新={c_last}")
        else:
            print(f"{row['name']}: 无变化（{new_ref}）")
    # v2.18: 同批对齐 —— 某一指数日线慢一拍时定向补齐（新浪重试 + 腾讯兜底），
    # 补齐后三行日期一致，避免表里混两种口径
    changed += align_us_index_rows(data.get('rows', []), now)
    if changed:
        write_json_atomic(out, data)
        print(f'us-only 完成: {changed} 行更新, 已写入 {out}, 耗时 {time.time() - t0:.0f} 秒')
    else:
        print('us-only 完成: 无变化，不写文件')

if __name__ == '__main__':
    if '--us-only' in sys.argv:
        main_us_only()
    else:
        main()

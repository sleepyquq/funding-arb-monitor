# funding-arb-monitor

这是一个**只读**的资金费率套利研究器 / 风控过滤器，用来验证“大币种现货 + USDT 永续”的套利机会是否真实存在，并在进入实盘前过滤掉无法覆盖成本和噪声的交易想法。

当前项目暂停实盘开发，定位为研究与风控工具：

- 数据监控：严禁真实下单，持续收集 1-2 周或更长周期数据。
- 模拟研究：使用历史监控数据和保守假设估算收益。
- 风控过滤：判断基差、资金费率、手续费、滑点和深度是否足以覆盖真实世界噪声。
- 实盘开发：暂停，不接入 API key，不实现真实交易执行。

## 重要安全边界

本项目当前版本只访问公开行情数据：

- 不接入交易所 API key。
- 不读取私钥、密钥或账户环境变量。
- 不实现任何真实交易执行模块。
- 不做账户查询、资金划转、真实下单。
- 所有“机会”和“交易”输出都只是监控或模拟结果。

每次修改后建议运行：

```powershell
python -m funding_arb_monitor safety-scan
```

如果安全扫描失败，应先修复再继续采集。

## 当前项目定位

本项目不再以“尽快进入小额实盘”为目标，而是作为：

```text
资金费率套利研究器 / 风控过滤器
```

最新诊断报告见：

```text
docs/diagnostic_report_2026-04-28.md
```

当前结论：在已有样本中，保守成本模型下没有出现净收益为正的机会；成本模型校验未发现公式或单位错误。

## 当前默认监控范围

- 交易所：Binance、OKX
- 币种：BTC、ETH、SOL、BNB、XRP
- 方向：同一交易所内买现货 + 空 USDT 永续
- 可执行口径：只把正资金费率方向作为可执行机会
- 负资金费率：只记录观察，不模拟借币做空现货
- 数据库：SQLite
- 默认数据库路径：`data\funding_arb_monitor.sqlite3`
- 日报命令：`python -m funding_arb_monitor daily-report`

## 环境要求

- Windows PowerShell
- Python 3.11 或更高版本
- 无需安装第三方 Python 包

进入项目目录：

```powershell
cd E:\Aaaovo\Documents\studydoc\gzq\funding-arb-monitor
```

查看 Python 版本：

```powershell
python --version
```

## 第一次使用流程

建议严格按这个顺序跑。

### 1. 运行测试

```powershell
python -m unittest discover
```

正常结果应类似：

```text
Ran 7 tests in ...
OK
```

### 2. 运行安全扫描

```powershell
python -m funding_arb_monitor safety-scan
```

正常结果：

```text
安全扫描通过：未发现真实交易高风险调用名。
```

### 3. 运行网络诊断

```powershell
python -m funding_arb_monitor doctor
```

`doctor` 会检查：

- SQLite 是否可写
- Binance / OKX 域名 DNS 是否可解析
- Binance / OKX 公开 REST API 是否可访问
- Binance / OKX WebSocket 是否可握手

只有 `doctor` 通过后，才建议开始长时间采集。

如果不想开启 TUN 模式，可以直接让程序走本地 HTTP 代理。例如代理端口是 `7897`：

```powershell
python -m funding_arb_monitor doctor --proxy http://127.0.0.1:7897
```

`--proxy` 会同时用于 REST 公开 API 和 WebSocket 连接。WebSocket 使用 HTTP CONNECT 隧道。

### 4. 试采集 10 分钟

```powershell
python -m funding_arb_monitor collect --duration-seconds 600
```

采集器默认会：

- 优先使用 WebSocket 采集 BBO 最优买卖价和挂单量
- 用 REST 作为兜底轮询
- 定期刷新资金费率
- 按固定间隔自动计算机会快照
- 将数据写入 SQLite

通过本地代理采集：

```powershell
python -m funding_arb_monitor collect --proxy http://127.0.0.1:7897
```

### 5. 查看机会

```powershell
python -m funding_arb_monitor opportunities
```

输出字段含义：

- `净收益bps`：基差 + 资金费率 - 手续费 - 滑点缓冲
- `资金bps`：当前资金费率折算成 bps
- `基差bps`：永续 bid 与现货 ask 的价差
- `可执行`：是否满足当前保守条件
- `原因`：为什么可执行或为什么只观察

注意：`可执行=是` 仍然只是模拟条件成立，不代表程序会真实下单。

### 6. 生成统计日报

```powershell
python -m funding_arb_monitor daily-report
```

日报默认统计本机本地日期的“今天”，包含：

- 今日扫描次数
- 正资金费次数
- 非正资金费次数
- 满足开仓条件次数
- 被手续费过滤次数
- 被波动过滤次数
- 最高资金费率
- 平均资金费率

回看指定日期：

```powershell
python -m funding_arb_monitor daily-report --date 2026-04-28
```

调整过滤口径中的最低净收益阈值：

```powershell
python -m funding_arb_monitor daily-report --min-net-bps 2
```

统计口径：

- 今日扫描次数来自 `opportunity_snapshots`，当天每次机会计算记为一次扫描。
- 被手续费过滤表示正资金费样本在扣除手续费后未达到净收益阈值。
- 被波动过滤表示正资金费样本扣费后达标，但扣除波动/滑点缓冲后未达标。

### 7. 运行模拟交易

```powershell
python -m funding_arb_monitor simulate
```

默认模拟参数：

- 本金：`1000 USDT`
- 高斯噪声标准差：`3 bps`
- 随机种子：`42`
- 只使用历史中 `可执行=是` 的机会

自定义参数示例：

```powershell
python -m funding_arb_monitor simulate --capital-usdt 1000 --noise-std-bps 5 --seed 123
```

## 常用命令

### 查看帮助

```powershell
python -m funding_arb_monitor --help
```

查看某个子命令帮助：

```powershell
python -m funding_arb_monitor collect --help
python -m funding_arb_monitor simulate --help
python -m funding_arb_monitor daily-report --help
```

### 指定数据库路径

```powershell
python -m funding_arb_monitor --db data\test.sqlite3 doctor
python -m funding_arb_monitor --db data\test.sqlite3 doctor --proxy http://127.0.0.1:7897
python -m funding_arb_monitor --db data\test.sqlite3 collect --duration-seconds 600
python -m funding_arb_monitor --db data\test.sqlite3 collect --proxy http://127.0.0.1:7897
python -m funding_arb_monitor --db data\test.sqlite3 opportunities
python -m funding_arb_monitor --db data\test.sqlite3 daily-report
python -m funding_arb_monitor --db data\test.sqlite3 simulate
```

### 指定币种

```powershell
python -m funding_arb_monitor collect --symbols BTC,ETH,SOL
```

### 只用 REST，不用 WebSocket

如果 WebSocket 不稳定，可以先用 REST 模式验证：

```powershell
python -m funding_arb_monitor collect --duration-seconds 600 --no-websocket
```

不开 TUN 但要保留 WebSocket 数据时，优先使用代理参数：

```powershell
python -m funding_arb_monitor collect --proxy http://127.0.0.1:7897
```

### 调整采集间隔

```powershell
python -m funding_arb_monitor collect --interval-seconds 5 --funding-interval-seconds 60 --snapshot-interval-seconds 5
```

参数含义：

- `--interval-seconds`：REST 兜底行情轮询间隔
- `--funding-interval-seconds`：资金费率刷新间隔
- `--snapshot-interval-seconds`：机会快照计算间隔，只影响机会统计，不影响 WebSocket 行情入库

### 调整批量写库强度

```powershell
python -m funding_arb_monitor collect --max-drain-items 10000
```

`--max-drain-items` 表示每个主循环最多从 WebSocket 队列里取出多少条行情并批量写入 SQLite。

如果内存持续上涨，说明写库速度仍然跟不上推送速度，可以尝试增大：

```powershell
python -m funding_arb_monitor collect --max-drain-items 20000
```

这个参数不会主动丢弃行情，只是提高单轮批量写入上限。

### 调整机会计算参数

```powershell
python -m funding_arb_monitor collect --notional-usdt 1000 --slippage-bps 8 --min-net-bps 0
```

参数含义：

- `--notional-usdt`：评估机会时假设投入的名义本金
- `--slippage-bps`：保守滑点缓冲
- `--min-net-bps`：最低净收益阈值

## 长时间采集建议

确认 `doctor` 通过后，可以启动持续采集：

```powershell
python -m funding_arb_monitor collect
```

不加 `--duration-seconds` 时，程序会一直运行，直到手动停止。

建议第一阶段至少连续收集 1-2 周数据。期间可以另开一个 PowerShell 窗口查看机会：

```powershell
cd E:\Aaaovo\Documents\studydoc\gzq\funding-arb-monitor
python -m funding_arb_monitor opportunities
```

如果更新了程序，需要先停止旧采集进程，再重新运行 `collect`。只要仍然使用同一个数据库路径，重启后会继续追加到原来的 SQLite 数据库；停机期间的实时行情不会自动补采。

## 数据库表说明

SQLite 默认写入：

```text
data\funding_arb_monitor.sqlite3
```

主要表：

- `market_ticks`：现货和永续的 BBO 行情
- `funding_rates`：永续资金费率、下次资金费时间、mark/index 信息
- `instrument_specs`：交易所合约规格，尤其是 OKX 合约面值
- `opportunity_snapshots`：每次机会计算结果
- `sim_runs`：每次模拟运行的参数和汇总结果
- `sim_trades`：每次模拟成交记录

## 净收益计算口径

当前第一版使用保守口径：

```text
净收益 bps = 基差 bps + 资金费率 bps - 双边 taker 手续费 bps - 滑点缓冲 bps
```

其中：

- 基差使用 `永续 bid` 和 `现货 ask`
- 现货买入按 taker 估算
- 永续开空按 taker 估算
- 手续费按开仓和平仓都发生来保守扣减
- 默认滑点缓冲为 `8 bps`

这会低估一部分理想收益，但更适合验证真实世界噪声下是否仍有空间。

## 当前实现的局限

当前版本仍然是验证系统，不是生产交易系统：

- 只采 BBO，不维护完整订单簿。
- 不处理账户余额、保证金、强平、资金划转。
- 不考虑借币做空现货。
- 不实现跨交易所执行。
- 不处理真实交易所账户风控。
- 模拟交易只基于历史机会快照，不代表真实成交保证。

这些限制是刻意保留的，目的是让项目保持研究和风控过滤定位，不进入实盘执行。

## 网络故障排查

如果 `doctor` 出现类似：

```text
getaddrinfo failed
WinError 10106 无法加载或初始化请求的服务提供程序
无法加载或初始化请求的服务提供程序
```

通常说明当前 Windows 命令行网络、DNS、代理或 Winsock 有问题。

可以按顺序检查：

1. 浏览器能否打开 Binance / OKX 官网。
2. PowerShell 能否解析域名：

```powershell
Resolve-DnsName www.okx.com
Resolve-DnsName api.binance.com
```

3. PowerShell 能否访问公开 API：

```powershell
curl.exe "https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT"
curl.exe "https://api.binance.com/api/v3/ticker/bookTicker?symbol=BTCUSDT"
```

4. 检查系统代理、VPN、杀毒软件或防火墙。
5. 如果 Winsock 异常，可以在管理员 PowerShell 中尝试：

```powershell
netsh winsock reset
```

执行后通常需要重启电脑。

如果浏览器或代理软件可用，但程序直连 WebSocket 失败，可以用本地 HTTP 代理：

```powershell
python -m funding_arb_monitor doctor --proxy http://127.0.0.1:7897
python -m funding_arb_monitor collect --proxy http://127.0.0.1:7897
```

也可以先单独测试代理端口：

```powershell
curl.exe -x http://127.0.0.1:7897 "https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT"
```

## Git 版本管理

当前目录已经初始化 Git 仓库，初始提交为：

```text
f9ac014 Initial read-only arbitrage monitor
```

查看当前状态：

```powershell
git status
```

修改后提交：

```powershell
git add .
git commit -m "Update README usage guide"
```

查看提交历史：

```powershell
git log --oneline
```

如果只是想临时查看某个文件在初始提交时的内容：

```powershell
git show f9ac014:README.md
```

回滚命令具有破坏性，执行前应先确认当前改动是否需要保留。

## 推荐日常流程

每次开始前：

```powershell
cd E:\Aaaovo\Documents\studydoc\gzq\funding-arb-monitor
git status
python -m unittest discover
python -m funding_arb_monitor safety-scan
python -m funding_arb_monitor doctor
```

开始采集：

```powershell
python -m funding_arb_monitor collect
```

查看机会：

```powershell
python -m funding_arb_monitor opportunities
```

生成日报：

```powershell
python -m funding_arb_monitor daily-report
```

模拟验证：

```powershell
python -m funding_arb_monitor simulate
```

提交当前阶段成果：

```powershell
git add .
git commit -m "Describe current change"
```

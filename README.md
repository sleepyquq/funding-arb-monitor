# funding-arb-monitor

这是一个只读的加密货币期现套利验证工具。第一阶段只监控 Binance 和 OKX 的公开行情与资金费率，不接入任何私钥，不实现真实下单；第二阶段基于已采集数据做保守模拟交易。

## 功能

- 监控币种：BTC、ETH、SOL、BNB、XRP
- 交易所：Binance、OKX
- 机会方向：同所买现货 + 空 USDT 永续，优先评估正资金费率机会
- 数据存储：SQLite
- 命令：
  - `python -m funding_arb_monitor doctor`
  - `python -m funding_arb_monitor collect --duration-seconds 600`
  - `python -m funding_arb_monitor opportunities`
  - `python -m funding_arb_monitor simulate`
  - `python -m funding_arb_monitor safety-scan`

## 安全边界

- 不读取环境变量里的交易密钥。
- 不实现私有签名请求。
- 不包含真实交易执行模块。
- 所有交易相关输出都只是监控或模拟结果。

## 快速验证

```powershell
python -m unittest discover
python -m funding_arb_monitor safety-scan
python -m funding_arb_monitor doctor
```

如果 `doctor` 报告 DNS、代理或 API 访问失败，请先修复本机命令行网络环境，再启动长时间采集。

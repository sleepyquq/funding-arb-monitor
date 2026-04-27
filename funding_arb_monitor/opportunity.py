from __future__ import annotations

from .config import FeeConfig, RiskConfig
from .models import InstrumentSpec, MarketTick, OpportunitySnapshot
from .timeutil import now_ms


def estimate_depth_usdt(
    tick: MarketTick,
    side: str,
    spec: InstrumentSpec | None = None,
) -> float:
    price = tick.ask_price if side == "ask" else tick.bid_price
    qty = tick.ask_qty if side == "ask" else tick.bid_qty
    if tick.exchange == "okx" and tick.market_type == "perp" and spec and spec.contract_value:
        ccy = (spec.contract_value_currency or "").upper()
        if ccy == "USDT":
            return qty * spec.contract_value
        return qty * spec.contract_value * price
    return qty * price


def calculate_opportunity(
    exchange: str,
    symbol: str,
    spot_tick: MarketTick,
    perp_tick: MarketTick,
    funding_rate: float,
    fees: FeeConfig,
    risk: RiskConfig,
    perp_spec: InstrumentSpec | None = None,
    observed_ts_ms: int | None = None,
) -> OpportunitySnapshot:
    observed = observed_ts_ms or now_ms()
    spot_depth = estimate_depth_usdt(spot_tick, "ask")
    perp_depth = estimate_depth_usdt(perp_tick, "bid", perp_spec)
    gross_basis_bps = (perp_tick.bid_price - spot_tick.ask_price) / spot_tick.ask_price * 10000
    funding_bps = funding_rate * 10000
    # 保守起见，第一版按开仓和平仓都用 taker 费用估算。
    fee_bps = (fees.spot_taker + fees.perp_taker) * 2 * 10000
    net_bps = gross_basis_bps + funding_bps - fee_bps - risk.slippage_buffer_bps

    reasons: list[str] = []
    if funding_rate <= 0:
        reasons.append("资金费率非正，只观察不执行")
    if spot_depth < risk.notional_usdt:
        reasons.append("现货最优卖盘深度不足")
    if perp_depth < risk.notional_usdt:
        reasons.append("永续最优买盘深度不足")
    if net_bps <= risk.min_net_bps:
        reasons.append("扣除费用和滑点后的净收益未达阈值")

    return OpportunitySnapshot(
        exchange=exchange,
        symbol=symbol,
        observed_ts_ms=observed,
        spot_ask=spot_tick.ask_price,
        spot_ask_qty=spot_tick.ask_qty,
        perp_bid=perp_tick.bid_price,
        perp_bid_qty=perp_tick.bid_qty,
        funding_rate=funding_rate,
        gross_basis_bps=gross_basis_bps,
        funding_bps=funding_bps,
        fee_bps=fee_bps,
        slippage_bps=risk.slippage_buffer_bps,
        net_bps=net_bps,
        notional_usdt=risk.notional_usdt,
        spot_depth_usdt=spot_depth,
        perp_depth_usdt=perp_depth,
        is_executable=not reasons,
        reason="; ".join(reasons) if reasons else "满足保守净收益条件",
    )

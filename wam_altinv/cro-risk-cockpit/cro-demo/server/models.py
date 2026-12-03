"""Pydantic response models for the Risk Cockpit API."""
from pydantic import BaseModel
from typing import Optional
from datetime import datetime, date


class FundSummary(BaseModel):
    fund_id: str
    fund_name: str
    total_nav: float
    daily_pnl: float
    daily_pnl_pct: float
    mtd_pnl: float
    ytd_pnl: float
    var_95_1d: float
    var_99_1d: float
    sharpe_ratio: float
    max_drawdown: float
    gross_exposure: float
    net_exposure: float
    long_short_ratio: float


class Position(BaseModel):
    id: int
    fund_id: str
    ticker: str
    asset_name: str
    asset_class: str
    sector: Optional[str]
    region: Optional[str]
    quantity: float
    avg_cost: float
    latest_price: float
    market_value: float
    weight_pct: float
    daily_pnl: float
    unrealized_pnl: float
    var_contribution: float
    beta: float


class RiskLimit(BaseModel):
    id: int
    fund_id: str
    limit_type: str
    limit_name: str
    limit_value: float
    current_value: float
    utilization_pct: float
    status: str


class RiskBreach(BaseModel):
    id: int
    fund_id: str
    limit_type: str
    limit_name: str
    breach_value: float
    limit_value: float
    excess_amount: float
    severity: str
    explanation: Optional[str]
    acknowledged: bool
    acknowledged_by: Optional[str]
    acknowledged_at: Optional[datetime]
    breach_ts: datetime


class VarHistoryPoint(BaseModel):
    calc_date: date
    var_95_1d: float
    var_99_1d: float
    cvar_95: float
    portfolio_value: float


class NewsItem(BaseModel):
    id: int
    headline: str
    source: Optional[str]
    published_at: Optional[datetime]
    sentiment_score: float
    sentiment_label: str
    magnitude: float
    affected_tickers: list[str]
    affected_sectors: list[str]
    summary: Optional[str]
    category: Optional[str]


class StressScenario(BaseModel):
    name: str
    description: str
    shocks: dict[str, float]  # asset_class -> pct_change


class StressTestRequest(BaseModel):
    scenario_name: Optional[str] = None
    custom_shocks: Optional[dict[str, float]] = None
    fund_id: str
    simulations: int = 10_000


class StressTestResult(BaseModel):
    scenario_name: str
    fund_id: str
    current_nav: float
    projected_nav: float
    nav_change: float
    nav_change_pct: float
    impact_by_asset_class: dict[str, float]
    worst_positions: list[dict]

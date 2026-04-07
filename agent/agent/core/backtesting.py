# backtesting framework for kaovault
# simulates historical market conditions to validate strategies before deployment
# no live testing with real funds — use backtesting first
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from agent.core.ml_model_v2 import ProductionPredictor, get_predictor
from agent.core.market_analyzer import MarketAnalyzer, AllocationSignal
from agent.core.yield_fetcher import YieldFetcher

log = logging.getLogger(__name__)


@dataclass
class BacktestTrade:
    # record of a simulated trade
    timestamp: datetime
    action: str  # "enter_staking", "exit_staking", "enter_lending", etc.
    amount_sol: float
    price_usd: float
    expected_apy: float
    protocol: str  # "marinade", "marginfi", "kamino", "jupiter"
    tx_cost_sol: float = 0.000005  # ~0.005 SOL per tx


@dataclass
class BacktestResult:
    # results of a backtest run
    start_date: datetime
    end_date: datetime
    initial_deposit_sol: float
    final_value_sol: float
    total_return_pct: float
    annualized_return_pct: float
    sharpe_ratio: float
    max_drawdown_pct: float
    volatility_annualized: float
    num_trades: int
    win_rate_pct: float
    avg_trade_duration_hours: float
    total_fees_sol: float
    
    # Risk metrics
    var_95: float  # Value at Risk (95%)
    cvar_95: float  # Conditional VaR
    
    # Allocation history
    allocation_history: List[Dict] = field(default_factory=list)
    trades: List[BacktestTrade] = field(default_factory=list)
    equity_curve: List[Tuple[datetime, float]] = field(default_factory=list)


class HistoricalDataLoader:
    # load and prepare historical market data for backtesting
    
    def __init__(self, data_dir: Path = Path("data/historical")):
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
    
    def load_yield_history(self, days: int = 90) -> pd.DataFrame:
        # load historical yield data
        # falls back to generated synthetic data if real data unavailable
        history_file = self.data_dir / "yield_history.csv"
        if history_file.exists():
            df = pd.read_csv(history_file, parse_dates=["datetime"])
            cutoff = datetime.now() - timedelta(days=days)
            return df[df["datetime"] >= cutoff]
        
        # Generate synthetic historical data for backtesting
        return self._generate_synthetic_history(days)
    
    def _generate_synthetic_history(self, days: int) -> pd.DataFrame:
        # generate realistic synthetic yield history for testing
        log.warning("backtest.using_synthetic_data")
        
        dates = pd.date_range(
            end=datetime.now(),
            periods=days * 24,  # Hourly data
            freq="H",
        )
        
        np.random.seed(42)
        
        # Generate realistic yields with trends and cycles
        base_staking = 7.0
        base_lending = 6.0
        base_trading = 5.0
        
        data = {
            "datetime": dates,
            "marinade_apy": base_staking + np.sin(np.arange(len(dates)) * 0.1) * 1.5 + np.random.normal(0, 0.5, len(dates)),
            "marginfi_sol_supply_apy": base_lending + np.sin(np.arange(len(dates)) * 0.15 + 1) * 2.0 + np.random.normal(0, 0.8, len(dates)),
            "kamino_sol_supply_apy": base_lending + np.sin(np.arange(len(dates)) * 0.12 + 2) * 1.8 + np.random.normal(0, 0.6, len(dates)),
            "jupiter_24h_volume_usd": 500_000_000 + np.sin(np.arange(len(dates)) * 0.05) * 200_000_000 + np.random.normal(0, 50_000_000, len(dates)),
            "sol_price_usd": 150 + np.sin(np.arange(len(dates)) * 0.08) * 30 + np.random.normal(0, 5, len(dates)),
            "volatility": 60 + np.sin(np.arange(len(dates)) * 0.2) * 20 + np.random.normal(0, 5, len(dates)),
            "momentum": np.sin(np.arange(len(dates)) * 0.1) * 0.1 + np.random.normal(0, 0.02, len(dates)),
        }
        
        df = pd.DataFrame(data)
        df["marinade_apy"] = df["marinade_apy"].clip(2, 15)
        df["marginfi_sol_supply_apy"] = df["marginfi_sol_supply_apy"].clip(1, 20)
        df["kamino_sol_supply_apy"] = df["kamino_sol_supply_apy"].clip(1, 18)
        
        return df
    
    def save_yield_history(self, yields_df: pd.DataFrame):
        # save yield history for future backtests
        yields_df.to_csv(self.data_dir / "yield_history.csv", index=False)


class BacktestEngine:
    # main backtesting engine
    # simulates agent decisions on historical data without real transactions
    
    def __init__(
        self,
        initial_deposit_sol: float = 100.0,
        risk_profile: str = "balanced",
        decision_interval_hours: int = 1,  # Faster for backtesting
    ):
        self.initial_deposit = initial_deposit_sol
        self.risk_profile = risk_profile
        self.decision_interval = timedelta(hours=decision_interval_hours)
        
        self.ml_predictor = get_predictor()
        self.market_analyzer = MarketAnalyzer()
        self.data_loader = HistoricalDataLoader()
        
        # State tracking
        self.current_positions = {
            "staking_sol": 0.0,
            "lending_sol": 0.0,
            "trading_sol": 0.0,
            "cash_sol": initial_deposit_sol,
        }
        self.position_entry_prices = {
            "staking": 0.0,
            "lending": 0.0,
            "trading": 0.0,
        }
        self.trades: List[BacktestTrade] = []
        self.equity_curve: List[Tuple[datetime, float]] = []
        
    def run_backtest(self, days: int = 30) -> BacktestResult:
        # run backtest over specified period
        # returns backtestresult with performance metrics
        log.info("backtest.start", days=days, deposit=self.initial_deposit, profile=self.risk_profile)
        
        # Load historical data
        history = self.data_loader.load_yield_history(days)
        
        if len(history) == 0:
            raise ValueError("No historical data available for backtesting")
        
        start_date = history["datetime"].min()
        end_date = history["datetime"].max()
        
        # Reset state
        self.current_positions = {
            "staking_sol": 0.0,
            "lending_sol": 0.0,
            "trading_sol": 0.0,
            "cash_sol": self.initial_deposit,
        }
        self.trades = []
        self.equity_curve = [(start_date, self.initial_deposit)]
        
        # Run simulation
        last_decision_time = start_date - self.decision_interval
        
        for idx, row in history.iterrows():
            current_time = row["datetime"]
            
            # Check if it's time for a decision
            if current_time - last_decision_time >= self.decision_interval:
                self._make_decision(row, current_time)
                last_decision_time = current_time
            
            # Update positions with yield accrual
            self._accrue_yields(row)
            
            # Record equity
            total_value = self._calculate_total_value(row)
            self.equity_curve.append((current_time, total_value))
        
        # Calculate results
        return self._calculate_results(start_date, end_date)
    
    def _make_decision(self, market_data: pd.Series, timestamp: datetime):
        # simulate agent decision at a point in time
        # build feature set
        features = {
            "volatility": market_data.get("volatility", 60),
            "momentum": market_data.get("momentum", 0),
            "sol_price": market_data.get("sol_price_usd", 150),
            "marinade_apy": market_data.get("marinade_apy", 7),
            "marginfi_sol_supply_apy": market_data.get("marginfi_sol_supply_apy", 6),
            "kamino_sol_supply_apy": market_data.get("kamino_sol_supply_apy", 6),
            "jupiter_24h_volume_usd": market_data.get("jupiter_24h_volume_usd", 500_000_000),
        }
        
        # Fill missing features
        for col in self.ml_predictor.FEATURE_COLS:
            if col not in features:
                features[col] = 50.0
        
        # Get ML prediction
        prediction = self.ml_predictor.predict(features)
        
        # Apply risk profile adjustments
        if self.risk_profile == "conservative":
            target_staking = 8000
            target_lending = 1500
            target_trading = 500
        elif self.risk_profile == "aggressive":
            target_staking = 4000
            target_lending = 3000
            target_trading = 3000
        else:  # balanced
            target_staking = 6000
            target_lending = 2500
            target_trading = 1500
        
        # Adjust based on ML confidence
        if prediction.confidence < 50:
            # Low confidence = more conservative
            target_staking = min(9000, target_staking + 2000)
            target_trading = max(0, target_trading - 1000)
        
        # Calculate rebalancing
        total_value = sum(self.current_positions.values())
        if total_value == 0:
            return
        
        target_staking_sol = total_value * target_staking / 10000
        target_lending_sol = total_value * target_lending / 10000
        target_trading_sol = total_value * target_trading / 10000
        
        # Execute rebalancing trades
        self._rebalance_position(
            "staking", target_staking_sol, market_data["marinade_apy"], timestamp
        )
        self._rebalance_position(
            "lending", target_lending_sol, market_data["marginfi_sol_supply_apy"], timestamp
        )
        self._rebalance_position(
            "trading", target_trading_sol, market_data.get("trading_apy", 0), timestamp
        )
    
    def _rebalance_position(
        self,
        position_type: str,
        target_pct: float,
        current_apy: float,
        timestamp: datetime,
    ):
        # rebalance a single position type
        key = f"{position_type}_sol"
        current = self.current_positions[key]
        delta = target_pct - current
        
        if abs(delta) < 0.01:  # Min trade size
            return
        
        if delta > 0:
            # Enter position
            cash_available = self.current_positions["cash_sol"]
            enter_amount = min(delta, cash_available)
            
            if enter_amount > 0:
                self.current_positions["cash_sol"] -= enter_amount
                self.current_positions[key] += enter_amount
                self.position_entry_prices[position_type] = current_apy
                
                self.trades.append(BacktestTrade(
                    timestamp=timestamp,
                    action=f"enter_{position_type}",
                    amount_sol=enter_amount,
                    price_usd=150.0,
                    expected_apy=current_apy,
                    protocol=position_type,
                ))
        else:
            # Exit position
            exit_amount = min(abs(delta), current)
            
            if exit_amount > 0:
                self.current_positions[key] -= exit_amount
                self.current_positions["cash_sol"] += exit_amount
                
                self.trades.append(BacktestTrade(
                    timestamp=timestamp,
                    action=f"exit_{position_type}",
                    amount_sol=exit_amount,
                    price_usd=150.0,
                    expected_apy=current_apy,
                    protocol=position_type,
                ))
    
    def _accrue_yields(self, market_data: pd.Series):
        # accrue yields to positions based on hourly rates
        hour_fraction = 1 / 24 / 365  # hour as fraction of year
        
        # Staking yield (e.g., 7% APY)
        staking_apy = market_data.get("marinade_apy", 7.0) / 100
        staking_yield = self.current_positions["staking_sol"] * staking_apy * hour_fraction
        self.current_positions["staking_sol"] += staking_yield
        
        # Lending yield (use best available rate)
        lending_apy = max(
            market_data.get("marginfi_sol_supply_apy", 6.0),
            market_data.get("kamino_sol_supply_apy", 6.0),
        ) / 100
        lending_yield = self.current_positions["lending_sol"] * lending_apy * hour_fraction
        self.current_positions["lending_sol"] += lending_yield
        
        # Trading P&L (simplified - random walk with drift)
        trading_volatility = 0.02  # 2% hourly volatility
        trading_return = np.random.normal(0.001, trading_volatility)  # Small positive drift
        trading_pnl = self.current_positions["trading_sol"] * trading_return
        self.current_positions["trading_sol"] += trading_pnl
    
    def _calculate_total_value(self, market_data: pd.Series) -> float:
        # calculate total portfolio value in sol
        return sum(self.current_positions.values())
    
    def _calculate_results(
        self,
        start_date: datetime,
        end_date: datetime,
    ) -> BacktestResult:
        # calculate performance metrics from simulation
        # extract equity curve
        times, values = zip(*self.equity_curve) if self.equity_curve else ([], [])
        values = np.array(values)
        
        if len(values) < 2:
            raise ValueError("Insufficient data for metrics calculation")
        
        initial = values[0]
        final = values[-1]
        
        # Returns
        total_return = (final - initial) / initial * 100
        
        # Annualized return
        days = (end_date - start_date).days
        if days > 0:
            annualized_return = ((final / initial) ** (365 / days) - 1) * 100
        else:
            annualized_return = 0
        
        # Calculate returns series for metrics
        returns = np.diff(values) / values[:-1]
        
        # Volatility (annualized)
        volatility = np.std(returns) * np.sqrt(24 * 365) * 100 if len(returns) > 0 else 0
        
        # Sharpe ratio (assuming 0% risk-free rate for simplicity)
        avg_return = np.mean(returns) * 24 * 365 if len(returns) > 0 else 0
        sharpe = avg_return / (volatility / 100) if volatility > 0 else 0
        
        # Max drawdown
        peak = np.maximum.accumulate(values)
        drawdowns = (values - peak) / peak * 100
        max_drawdown = np.min(drawdowns)
        
        # VaR and CVaR
        var_95 = np.percentile(returns, 5) * 100 if len(returns) > 0 else 0
        cvar_95 = np.mean(returns[returns <= np.percentile(returns, 5)]) * 100 if len(returns) > 0 else 0
        
        # Win rate
        winning_trades = sum(1 for t in self.trades if "enter" in t.action)
        
        return BacktestResult(
            start_date=start_date,
            end_date=end_date,
            initial_deposit_sol=initial,
            final_value_sol=final,
            total_return_pct=total_return,
            annualized_return_pct=annualized_return,
            sharpe_ratio=sharpe,
            max_drawdown_pct=max_drawdown,
            volatility_annualized=volatility,
            num_trades=len(self.trades),
            win_rate_pct=0,  # Would need P&L tracking per trade
            avg_trade_duration_hours=0,
            total_fees_sol=sum(t.tx_cost_sol for t in self.trades),
            var_95=var_95,
            cvar_95=cvar_95,
            allocation_history=[],  # Would track over time
            trades=self.trades,
            equity_curve=self.equity_curve,
        )


class PaperTradingMode:
    # paper trading mode for live testing without real funds
    # uses real market data but simulates transactions
    
    def __init__(self, initial_deposit_sol: float = 100.0):
        self.engine = BacktestEngine(
            initial_deposit_sol=initial_deposit_sol,
            decision_interval_hours=1,  # Real-time decisions
        )
        self.is_running = False
        self.results: Optional[BacktestResult] = None
    
    async def start(self, duration_days: int = 7):
        # start paper trading for specified duration
        log.info("paper_trading.start", duration_days=duration_days)
        self.is_running = True
        
        # In real implementation, this would run continuously
        # For now, run as backtest with recent data
        self.results = self.engine.run_backtest(days=duration_days)
        
        self.is_running = False
        log.info("paper_trading.complete", result=self.results)
        
        return self.results
    
    def get_status(self) -> Dict:
        # get current paper trading status
        if not self.results:
            return {"status": "not_started"}
        
        return {
            "status": "running" if self.is_running else "completed",
            "current_value_sol": self.results.final_value_sol,
            "total_return_pct": self.results.total_return_pct,
            "days_running": (self.results.end_date - self.results.start_date).days,
        }


def run_strategy_comparison(
    days: int = 30,
    profiles: List[str] = ["conservative", "balanced", "aggressive"],
) -> Dict[str, BacktestResult]:
    # compare performance across different risk profiles
    # useful for strategy selection
    results = {}
    
    for profile in profiles:
        log.info("backtest.comparing_profile", profile=profile)
        engine = BacktestEngine(
            initial_deposit_sol=100.0,
            risk_profile=profile,
        )
        results[profile] = engine.run_backtest(days=days)
    
    # Print comparison
    print("\n" + "=" * 80)
    print(f"STRATEGY COMPARISON ({days} days)")
    print("=" * 80)
    print(f"{'Profile':<15} {'Return %':<12} {'Sharpe':<10} {'Max DD %':<12} {'Vol %':<10}")
    print("-" * 80)
    
    for profile, result in results.items():
        print(f"{profile:<15} "
              f"{result.total_return_pct:>10.2f}% "
              f"{result.sharpe_ratio:>8.2f} "
              f"{result.max_drawdown_pct:>10.2f}% "
              f"{result.volatility_annualized:>8.2f}%")
    
    print("=" * 80)
    
    return results


# CLI entry point
if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "compare":
        # Run comparison
        days = int(sys.argv[2]) if len(sys.argv) > 2 else 30
        results = run_strategy_comparison(days=days)
    else:
        # Single backtest
        days = int(sys.argv[1]) if len(sys.argv) > 1 else 30
        profile = sys.argv[2] if len(sys.argv) > 2 else "balanced"
        
        engine = BacktestEngine(
            initial_deposit_sol=100.0,
            risk_profile=profile,
        )
        result = engine.run_backtest(days=days)
        
        print(f"\nBacktest Results ({profile}, {days} days):")
        print(f"  Total Return: {result.total_return_pct:.2f}%")
        print(f"  Annualized: {result.annualized_return_pct:.2f}%")
        print(f"  Sharpe Ratio: {result.sharpe_ratio:.2f}")
        print(f"  Max Drawdown: {result.max_drawdown_pct:.2f}%")
        print(f"  Volatility: {result.volatility_annualized:.2f}%")
        print(f"  Trades: {result.num_trades}")

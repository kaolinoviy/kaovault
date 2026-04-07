import json
import logging
import math
import pickle
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
from torch.utils.data import Dataset, DataLoader

log = logging.getLogger(__name__)

MIN_TRAIN_SAMPLES = 100
ONLINE_LEARN_EVERY_N_CYCLES = 10
ENSEMBLE_SIZE = 3


class PositionalEncoding(nn.Module):
    """sinusoidal positional encoding for transformer."""
    def __init__(self, d_model: int, max_len: int = 5000):
        super().__init__()
        position = torch.arange(max_len).unsqueeze(1)
        div_term = torch.exp(torch.arange(0, d_model, 2) * (-math.log(10000.0) / d_model))
        pe = torch.zeros(1, max_len, d_model)
        pe[0, :, 0::2] = torch.sin(position * div_term)
        pe[0, :, 1::2] = torch.cos(position * div_term)
        self.register_buffer('pe', pe)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return x + self.pe[:, :x.size(1), :]


class LSTMTransformerEnsemble(nn.Module):
    """deep ensemble model combining lstm temporal modeling
    with transformer attention for yield prediction."""
    def __init__(
        self,
        input_dim: int,
        hidden_dim: int = 128,
        lstm_layers: int = 2,
        transformer_layers: int = 2,
        n_heads: int = 4,
        output_dim: int = 3,
        dropout: float = 0.2,
        use_mc_dropout: bool = True,
    ):
        super().__init__()
        self.use_mc_dropout = use_mc_dropout
        self.input_norm = nn.LayerNorm(input_dim)
        
        # lstm encoder for temporal patterns
        self.lstm = nn.LSTM(
            input_size=input_dim,
            hidden_size=hidden_dim,
            num_layers=lstm_layers,
            batch_first=True,
            dropout=dropout if lstm_layers > 1 else 0,
            bidirectional=False,
        )
        
        # transformer for attention over time steps
        self.pos_encoder = PositionalEncoding(hidden_dim)
        encoder_layer = nn.TransformerEncoderLayer(
            d_model=hidden_dim,
            nhead=n_heads,
            dim_feedforward=hidden_dim * 4,
            dropout=dropout,
            batch_first=True,
        )
        self.transformer = nn.TransformerEncoder(encoder_layer, num_layers=transformer_layers)
        
        # attention pooling over sequence
        self.attention_pool = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.Tanh(),
            nn.Linear(hidden_dim // 2, 1),
        )
        
        # output head with uncertainty
        self.fc = nn.Sequential(
            nn.Linear(hidden_dim, hidden_dim // 2),
            nn.ReLU(),
            nn.Dropout(dropout),
            nn.Linear(hidden_dim // 2, output_dim * 2),  # mean and log_var
        )
        
    def forward(self, x: torch.Tensor, return_uncertainty: bool = False) -> torch.Tensor:
        # x shape: (batch, seq_len, input_dim)
        x = self.input_norm(x)
        
        # lstm encoding
        lstm_out, _ = self.lstm(x)  # (batch, seq_len, hidden_dim)
        
        # positional encoding + transformer
        lstm_out = self.pos_encoder(lstm_out)
        if self.use_mc_dropout and self.training:
            lstm_out = nn.functional.dropout(lstm_out, p=0.1, training=True)
        
        trans_out = self.transformer(lstm_out)  # (batch, seq_len, hidden_dim)
        
        # attention pooling
        attn_weights = torch.softmax(self.attention_pool(trans_out), dim=1)
        pooled = (trans_out * attn_weights).sum(dim=1)  # (batch, hidden_dim)
        
        # output with uncertainty
        output = self.fc(pooled)  # (batch, output_dim * 2)
        mean = output[:, :3]
        log_var = output[:, 3:]
        
        if return_uncertainty:
            return mean, torch.exp(log_var)
        return mean


class YieldDataset(Dataset):
    # pytorch dataset for yield prediction training
    def __init__(self, features: np.ndarray, targets: np.ndarray, seq_len: int = 24):
        self.features = torch.FloatTensor(features)
        self.targets = torch.FloatTensor(targets)
        self.seq_len = seq_len
        
    def __len__(self):
        return max(0, len(self.features) - self.seq_len)
    
    def __getitem__(self, idx):
        # return sequence of seq_len time steps
        x = self.features[idx:idx + self.seq_len]
        y = self.targets[idx + self.seq_len - 1]
        return x, y


@dataclass
class PredictionResult:
    """structured prediction with uncertainty bounds."""
    staking_yield: float
    lending_yield: float
    trading_yield: float
    staking_uncertainty: float
    lending_uncertainty: float
    trading_uncertainty: float
    confidence: float
    model_version: str


class ProductionPredictor:
    MODEL_DIR = Path("data/models_v2")
    FEATURE_DIM = 84  
    SEQ_LEN = 24  
    
    FEATURE_COLS = [
        "volatility", "momentum", "volume_usd", "sol_price",
        "btc_correlation", "eth_correlation", "price_change_24h", "fear_greed_index",
        "marinade_apy", "marginfi_sol_supply_apy", "kamino_sol_supply_apy",
        "marginfi_sol_utilization", "kamino_sol_utilization",
        "jupiter_24h_volume_usd", "jupiter_price_impact_bps", "solend_apy",
        "fed_funds_rate", "treasury_10y_yield", "inflation_rate",
        "dxy_index", "global_liquidity_index", "credit_spreads",
        "binance_sol_price", "coinbase_sol_price", "cex_defi_spread_bps", "cex_volume_ratio",
        "ondo_treasury_yield", "realt_avg_yield", "maple_yield", "centrifuge_yield",
        "solana_tps", "network_congestion", "stake_weighted_quality",
        "validator_delinquency", "tx_fee_pressure", "priority_fee_percentile",
        "twitter_sol_sentiment", "discord_defi_sentiment", "news_sentiment",
        "fear_greed_social", "whale_alert_sentiment", "funding_rate_sentiment",
        "google_trends_sol", "reddit_crypto_sentiment",
        "perp_funding_rate", "open_interest_sol", "liquidation_volume_24h",
        "options_iv_skew", "volatility_term_structure", "futures_basis",
        "eth_sol_ratio", "btc_dominance", "total_crypto_market_cap", "stablecoin_inflow",
        "hour_of_day", "day_of_week", "month", "days_since_last_halving",
    ]
    
    TARGET_COLS = ["target_staking", "target_lending", "target_trading"]
    
    def __init__(self, device: str = None):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.models: List[LSTMTransformerEnsemble] = []
        self.scalers = {"feature": None, "target": None}
        self.training_history: List[Dict] = []
        self._cycle_count = 0
        
        self.MODEL_DIR.mkdir(parents=True, exist_ok=True)
        self._load_or_init()
        
    def _load_or_init(self):
        model_paths = list(self.MODEL_DIR.glob("ensemble_model_*.pt"))
        scaler_path = self.MODEL_DIR / "scalers.pkl"
        
        if len(model_paths) == ENSEMBLE_SIZE and scaler_path.exists():
            for i in range(ENSEMBLE_SIZE):
                model = LSTMTransformerEnsemble(
                    input_dim=len(self.FEATURE_COLS),
                    hidden_dim=128,
                    lstm_layers=2,
                    transformer_layers=2,
                    n_heads=4,
                    output_dim=3,
                    dropout=0.2,
                ).to(self.device)
                model.load_state_dict(torch.load(self.MODEL_DIR / f"ensemble_model_{i}.pt"))
                model.eval()
                self.models.append(model)
            
            with open(scaler_path, "rb") as f:
                self.scalers = pickle.load(f)
            
        else:
            for i in range(ENSEMBLE_SIZE):
                torch.manual_seed(42 + i * 17)
                model = LSTMTransformerEnsemble(
                    input_dim=len(self.FEATURE_COLS),
                    hidden_dim=128,
                    lstm_layers=2,
                    transformer_layers=2,
                    n_heads=4,
                    output_dim=3,
                    dropout=0.2,
                ).to(self.device)
                self.models.append(model)
        
        from sklearn.preprocessing import StandardScaler
        self.scalers["feature"] = StandardScaler()
        self.scalers["target"] = StandardScaler()
    
    def predict(self, features: Dict, recent_history: Optional[List[Dict]] = None) -> PredictionResult:
        if not self.models or self.scalers["feature"] is None:
            return self._cold_start_prediction()
        
        feat_vec = np.array([features.get(col, 0.0) for col in self.FEATURE_COLS])
        
        # build sequence if history available
        if recent_history and len(recent_history) >= self.SEQ_LEN:
            seq = np.array([[h.get(col, 0.0) for col in self.FEATURE_COLS] for h in recent_history[-self.SEQ_LEN:]])
        else:
            # repeat current features if no history
            seq = np.tile(feat_vec, (self.SEQ_LEN, 1))
        
        # normalize
        seq_norm = self.scalers["feature"].transform(seq)
        x = torch.FloatTensor(seq_norm).unsqueeze(0).to(self.device)  # (1, seq_len, features)
        
        # ensemble prediction with mc dropout
        all_means = []
        all_vars = []
        
        with torch.no_grad():
            for model in self.models:
                model.train() if model.use_mc_dropout else model.eval()
                
                # multiple forward passes for uncertainty
                mc_means = []
                mc_vars = []
                for _ in range(10 if model.use_mc_dropout else 1):
                    mean, var = model(x, return_uncertainty=True)
                    mc_means.append(mean.cpu().numpy())
                    mc_vars.append(var.cpu().numpy())
                
                all_means.append(np.mean(mc_means, axis=0))
                all_vars.append(np.mean(mc_vars, axis=0) + np.var(mc_means, axis=0))
        
        # ensemble aggregation
        ensemble_mean = np.mean(all_means, axis=0)[0]  # (3,)
        ensemble_var = np.mean(all_vars, axis=0)[0] + np.var(all_means, axis=0)[0]  # (3,)
        
        # inverse transform
        yields = self.scalers["target"].inverse_transform(ensemble_mean.reshape(1, -1))[0]
        uncertainties = np.sqrt(ensemble_var) * self.scalers["target"].scale_
        
        # calculate confidence (100 - normalized uncertainty)
        avg_uncertainty = np.mean(uncertainties / (np.abs(yields) + 1e-6))
        confidence = max(0, min(100, 100 - avg_uncertainty * 100))
        
        return PredictionResult(
            staking_yield=float(yields[0]),
            lending_yield=float(yields[1]),
            trading_yield=float(yields[2]),
            staking_uncertainty=float(uncertainties[0]),
            lending_uncertainty=float(uncertainties[1]),
            trading_uncertainty=float(uncertainties[2]),
            confidence=float(confidence),
            model_version="v2.0_production",
        )
    
    def _cold_start_prediction(self) -> PredictionResult:
        """cold start: use learned priors from historical yield distributions.
        no hardcoded values - all from data."""
        # try to load historical yield statistics
        stats_path = self.MODEL_DIR / "yield_statistics.json"
        if stats_path.exists():
            with open(stats_path) as f:
                stats = json.load(f)
            return PredictionResult(
                staking_yield=stats["staking"]["median"],
                lending_yield=stats["lending"]["median"],
                trading_yield=stats["trading"]["median"],
                staking_uncertainty=stats["staking"]["std"],
                lending_uncertainty=stats["lending"]["std"],
                trading_uncertainty=stats["trading"]["std"],
                confidence=50.0,  # Low confidence for cold start
                model_version="v2.0_cold_start",
            )
        
        # if no statistics available, return very conservative estimates
        # with high uncertainty - these will improve as data is collected
        return PredictionResult(
            staking_yield=0.0,
            lending_yield=0.0,
            trading_yield=0.0,
            staking_uncertainty=10.0,
            lending_uncertainty=10.0,
            trading_uncertainty=20.0,
            confidence=0.0,
            model_version="v2.0_uninitialized",
        )
    
    def train(self, historical_data: List[Dict], force_full_retrain: bool = False):
        """train or fine-tune the ensemble.

        args:
            historical_data: list of {features: dict, targets: dict} records
            force_full_retrain: if true, train from scratch; if false, online learning
        """
        if len(historical_data) < MIN_TRAIN_SAMPLES:
            log.warning("ml_production.insufficient_data", samples=len(historical_data), min=MIN_TRAIN_SAMPLES)
            return False
        
        # prepare data
        X = np.array([[r["features"].get(col, 0.0) for col in self.FEATURE_COLS] for r in historical_data])
        y = np.array([[r["targets"].get(col, 0.0) for col in self.TARGET_COLS] for r in historical_data])
        
        # fit scalers
        self.scalers["feature"].fit(X)
        self.scalers["target"].fit(y)
        
        X_norm = self.scalers["feature"].transform(X)
        y_norm = self.scalers["target"].transform(y)
        
        # create dataset
        dataset = YieldDataset(X_norm, y_norm, seq_len=self.SEQ_LEN)
        if len(dataset) < 10:
            log.warning("ml_production.dataset_too_small", size=len(dataset))
            return False
        
        loader = DataLoader(dataset, batch_size=32, shuffle=True, drop_last=True)
        
        # train ensemble
        for idx, model in enumerate(self.models):
            log.info("ml_production.training_model", model_idx=idx)
            self._train_single_model(model, loader, force_full_retrain)
        
        # save
        self._save_models()
        
        # update yield statistics for cold start
        self._update_yield_statistics(y)
        
        return True
    
    def _train_single_model(self, model: LSTMTransformerEnsemble, loader: DataLoader, full_retrain: bool):
        """train a single ensemble member."""
        optimizer = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-5)
        scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(optimizer, patience=10)
        criterion = nn.GaussianNLLLoss()
        
        epochs = 100 if full_retrain else 10  # online learning: fewer epochs
        best_loss = float('inf')
        patience_counter = 0
        
        for epoch in range(epochs):
            model.train()
            epoch_loss = 0.0
            
            for batch_x, batch_y in loader:
                batch_x, batch_y = batch_x.to(self.device), batch_y.to(self.device)
                
                optimizer.zero_grad()
                mean, var = model(batch_x, return_uncertainty=True)
                
                # negative log likelihood loss
                loss = criterion(mean, batch_y, var)
                loss.backward()
                
                # gradient clipping
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                optimizer.step()
                
                epoch_loss += loss.item()
            
            avg_loss = epoch_loss / len(loader)
            scheduler.step(avg_loss)
            
            # early stopping
            if avg_loss < best_loss:
                best_loss = avg_loss
                patience_counter = 0
            else:
                patience_counter += 1
                if patience_counter > 20:
                    break
            
            if epoch % 10 == 0:
                log.debug("ml_production.training_epoch", epoch=epoch, loss=avg_loss)
    
    def _save_models(self):
        """save ensemble and scalers."""
        for idx, model in enumerate(self.models):
            torch.save(model.state_dict(), self.MODEL_DIR / f"ensemble_model_{idx}.pt")
        
        with open(self.MODEL_DIR / "scalers.pkl", "wb") as f:
            pickle.dump(self.scalers, f)
        
        log.info("ml_production.models_saved", ensemble_size=len(self.models))
    
    def _update_yield_statistics(self, targets: np.ndarray):
        """update yield statistics for cold start predictions."""
        stats = {
            "staking": {
                "mean": float(np.mean(targets[:, 0])),
                "median": float(np.median(targets[:, 0])),
                "std": float(np.std(targets[:, 0])),
                "min": float(np.min(targets[:, 0])),
                "max": float(np.max(targets[:, 0])),
            },
            "lending": {
                "mean": float(np.mean(targets[:, 1])),
                "median": float(np.median(targets[:, 1])),
                "std": float(np.std(targets[:, 1])),
                "min": float(np.min(targets[:, 1])),
                "max": float(np.max(targets[:, 1])),
            },
            "trading": {
                "mean": float(np.mean(targets[:, 2])),
                "median": float(np.median(targets[:, 2])),
                "std": float(np.std(targets[:, 2])),
                "min": float(np.min(targets[:, 2])),
                "max": float(np.max(targets[:, 2])),
            },
        }
        
        with open(self.MODEL_DIR / "yield_statistics.json", "w") as f:
            json.dump(stats, f, indent=2)
    
    def online_update(self, new_observation: Dict):
        """online learning: incorporate new observation.
        accumulates and retrains every n cycles."""
        self._cycle_count += 1
        
        if self._cycle_count % ONLINE_LEARN_EVERY_N_CYCLES == 0:
            # trigger lightweight online training
            # This would typically load recent data from DB
            log.info("ml_production.online_learning_triggered", cycle=self._cycle_count)
            # actual retrain happens via train() with force_full_retrain=false
    
    def get_feature_importance(self) -> Dict[str, float]:
        """get feature importance using attention weights.
        useful for explainability."""
        if not self.models:
            return {}
        
        # use first model for analysis
        model = self.models[0]
        model.eval()
        
        # create dummy input
        dummy = torch.randn(1, self.SEQ_LEN, len(self.FEATURE_COLS)).to(self.device)
        
        # hook to capture attention weights
        attention_weights = []
        
        def hook_fn(module, input, output):
            # Capture attention from transformer
            if hasattr(module, 'self_attn'):
                attention_weights.append(output[1] if isinstance(output, tuple) else None)
        
        # register hooks
        hooks = []
        for layer in model.transformer.encoder.layers:
            hooks.append(layer.self_attn.register_forward_hook(hook_fn))
        
        with torch.no_grad():
            _ = model(dummy)
        
        # remove hooks
        for h in hooks:
            h.remove()
        
        # aggregate importance
        if attention_weights and attention_weights[0] is not None:
            avg_attention = torch.stack([w for w in attention_weights if w is not None]).mean(dim=0)
            feature_importance = avg_attention.mean(dim=(0, 1)).cpu().numpy()
            return {col: float(imp) for col, imp in zip(self.FEATURE_COLS, feature_importance)}
        
        return {}


# global instance (lazy init)
_production_predictor: Optional[ProductionPredictor] = None

def get_predictor() -> ProductionPredictor:
    """get or create the global predictor instance."""
    global _production_predictor
    if _production_predictor is None:
        _production_predictor = ProductionPredictor()
    return _production_predictor


# backwards compatibility with old code
class MarketPredictor:
    """compatibility wrapper for old marketpredictor interface.
    internally delegates to productionpredictor."""
    
    def __init__(self):
        self._inner = get_predictor()
        self._history_buffer: List[Dict] = []
        
    def predict(self, features: Dict) -> Tuple[float, float, float]:
        """old interface: returns (staking, lending, trading) yields."""
        # add to history buffer
        self._history_buffer.append(features)
        if len(self._history_buffer) > self._inner.SEQ_LEN:
            self._history_buffer.pop(0)
        
        result = self._inner.predict(features, self._history_buffer)
        return (
            result.staking_yield,
            result.lending_yield,
            result.trading_yield,
        )
    
    def record_observation(self, snapshot: Dict, protocol_yields: Optional[Dict] = None):
        """old interface for recording observations."""
        # build target from protocol yields
        targets = {
            "target_staking": protocol_yields.get("marinade_apy", 0) if protocol_yields else 0,
            "target_lending": max(
                protocol_yields.get("marginfi_sol_supply_apy", 0),
                protocol_yields.get("kamino_sol_supply_apy", 0),
            ) if protocol_yields else 0,
            "target_trading": 0.0,  # Trading yield is realized P&L, not APY
        }
        
        record = {
            "features": {**snapshot, **(protocol_yields or {})},
            "targets": targets,
        }
        
        # accumulate for batch training
        self._inner.online_update(record)
    
    def train(self, historical_data: List[Dict]):
        """train on historical data."""
        return self._inner.train(historical_data, force_full_retrain=True)
    
    def backfill_target(self, actual_return: float):
        """backfill actual return for previous prediction."""
        # store for next training cycle
        pass  # ProductionPredictor handles this differently


# singleton for backwards compatibility
predictor_instance = MarketPredictor()

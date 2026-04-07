import logging
import joblib
import pandas as pd
import numpy as np
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Tuple
from pathlib import Path

try:
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.compose import ColumnTransformer
    from sklearn.pipeline import Pipeline
    from sklearn.impute import SimpleImputer
    from sklearn.preprocessing import StandardScaler
    from sklearn.multioutput import MultiOutputRegressor
except ImportError:
    pass

log = logging.getLogger(__name__)



class MarketPredictor:

    MODEL_DIR = Path("data/models")
    MODEL_PATH = MODEL_DIR / "yield_predictor_v2.joblib"
    DATA_PATH = MODEL_DIR / "market_history.csv"
    YIELD_DATA_PATH = Path("data/yields/protocol_yields.csv")

    FEATURE_COLS = [
        # market conditions
        "volatility",
        "momentum",
        "volume_usd",
        "sol_price",
        "btc_correlation",
        "eth_correlation",
        "price_change_24h",
        "fear_greed_index",
        # real protocol metrics
        "marinade_apy",
        "marginfi_sol_supply_apy",
        "kamino_sol_supply_apy",
        "marginfi_sol_utilization",
        "kamino_sol_utilization",
        "jupiter_24h_volume_usd",
        "jupiter_price_impact_bps",
        "fed_funds_rate",
        "treasury_10y_yield",
        "inflation_rate",
        "dxy_index",  # us dollar Index
        "binance_sol_price",
        "coinbase_sol_price",
        "cex_defi_spread_bps",
        "ondo_treasury_yield",
        "realt_avg_yield",
        # on-chain metrics
        "solana_tps",
        "network_congestion",
        "stake_weighted_quality",
    ]

    TARGET_COLS = ["target_staking", "target_lending", "target_trading"]

    def __init__(self):
        self.model: Optional[Pipeline] = None
        self.last_trained: Optional[datetime] = None
        self.is_fitted = False
        self._observation_count = 0
        self._last_recorded_cycle: Optional[str] = None
        self._retrain_in_progress = False

        self.MODEL_DIR.mkdir(parents=True, exist_ok=True)
        self._load_or_init_model()

    def _load_or_init_model(self):
        try:
            if self.MODEL_PATH.exists():
                loaded = joblib.load(self.MODEL_PATH)
                # if feature count changed between versions, force retrain
                try:
                    regressor = loaded.named_steps.get("regressor")
                    if regressor and hasattr(regressor, "estimators_"):
                        first_est = regressor.estimators_[0] if regressor.estimators_ else None
                        if first_est and hasattr(first_est, "n_features_in_"):
                            if first_est.n_features_in_ != len(self.FEATURE_COLS):
                                log.warning(
                                    "ml.model.feature_mismatch",
                                    model_features=first_est.n_features_in_,
                                    current_features=len(self.FEATURE_COLS),
                                    action="rebuilding_pipeline",
                                )
                                self._build_pipeline()
                                return
                except Exception as check_err:
                    log.warning("ml.model.feature_check_failed", error=str(check_err))

                self.model = loaded
                self.is_fitted = True
                log.info("ml.model.loaded_from_disk")
            else:
                self._build_pipeline()
                log.info("ml.model.fresh_pipeline_built")
            if self.DATA_PATH.exists():
                df = pd.read_csv(self.DATA_PATH)
                self._observation_count = len(df)
                log.info("ml.model.history_loaded", count=self._observation_count)
        except Exception as e:
            log.error("ml.model.load_error", error=str(e))
            self._build_pipeline()

    def _build_pipeline(self):
        preprocessor = ColumnTransformer(
            transformers=[
                ("num", Pipeline(steps=[
                    ("imputer", SimpleImputer(strategy="median")),
                    ("scaler", StandardScaler())
                ]), self.FEATURE_COLS)
            ]
        )

        base_regressor = HistGradientBoostingRegressor(
            loss="squared_error",
            max_iter=300,
            learning_rate=0.05,
            max_depth=5,
            min_samples_leaf=8,
            l2_regularization=0.1,
            random_state=42,
        )

        self.model = Pipeline([
            ("preprocessor", preprocessor),
            ("regressor", MultiOutputRegressor(base_regressor))
        ])

    def record_observation(self, snapshot: Dict, protocol_yields: Optional[Dict] = None):
        row = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "volatility": snapshot.get("volatility", 0),
            "momentum": snapshot.get("momentum", 0),
            "volume_usd": snapshot.get("volume", 0),
            "sol_price": snapshot.get("sol_price", 0),
            "btc_correlation": snapshot.get("btc_correlation", 0),
            "marinade_apy": 0.0,
            "marginfi_sol_supply_apy": 0.0,
            "kamino_sol_supply_apy": 0.0,
            "marginfi_sol_utilization": 0.0,
            "kamino_sol_utilization": 0.0,
            "jupiter_24h_volume_usd": 0.0,
            "jupiter_price_impact_bps": 0.0,
            "target_staking": np.nan,
            "target_lending": np.nan,
            "target_trading": np.nan,
        }

        if protocol_yields:
            row["marinade_apy"] = protocol_yields.get("marinade_apy", 0)
            row["marginfi_sol_supply_apy"] = protocol_yields.get("marginfi_sol_supply_apy", 0)
            row["kamino_sol_supply_apy"] = protocol_yields.get("kamino_sol_supply_apy", 0)
            row["marginfi_sol_utilization"] = protocol_yields.get("marginfi_sol_utilization", 0)
            row["kamino_sol_utilization"] = protocol_yields.get("kamino_sol_utilization", 0)
            row["jupiter_24h_volume_usd"] = protocol_yields.get("jupiter_24h_volume_usd", 0)
            row["jupiter_price_impact_bps"] = protocol_yields.get("jupiter_sol_usdc_price_impact_bps", 0)

        try:
            if self.DATA_PATH.exists():
                df = pd.read_csv(self.DATA_PATH)
                df = pd.concat([df, pd.DataFrame([row])], ignore_index=True)
            else:
                df = pd.DataFrame([row])

            df.to_csv(self.DATA_PATH, index=False)
            self._observation_count = len(df)
        except Exception as e:
            log.warning("ml.record.failed", error=str(e))

    def maybe_retrain(self):
        # retrain runs in background thread so it doesn't block decision cycle
        if self._observation_count < MIN_SAMPLES_TO_TRAIN:
            return

        if self.last_trained and (datetime.now(timezone.utc) - self.last_trained) < timedelta(hours=RETRAIN_INTERVAL_HOURS):
            return

        if self._retrain_in_progress:
            log.info("ml.retrain.already_in_progress")
            return

        import threading
        thread = threading.Thread(target=self._do_retrain, daemon=True, name="ml-retrain")
        thread.start()
        log.info("ml.retrain.scheduled_background")

    def _do_retrain(self):
        self._retrain_in_progress = True
        try:
            df = pd.read_csv(self.DATA_PATH)

            df = self._enrich_with_yield_history(df)
            df = df.dropna(subset=self.TARGET_COLS, how="all")
            for col in self.TARGET_COLS:
                if df[col].isna().any():
                    df[col] = df[col].fillna(df[col].median())

            if len(df) < MIN_SAMPLES_TO_TRAIN:
                return

            df = df.tail(5000)
            for col in self.FEATURE_COLS:
                if col not in df.columns:
                    df[col] = 0.0

            X = df[self.FEATURE_COLS].copy()
            y = df[self.TARGET_COLS].copy()

            X = X.replace([np.inf, -np.inf], np.nan).fillna(0.0)
            y = y.replace([np.inf, -np.inf], np.nan)
            for col in y.columns:
                median_val = y[col].median()
                y[col] = y[col].fillna(median_val if pd.notna(median_val) else 0.0)

            valid_mask = y.abs().sum(axis=1) > 0
            if valid_mask.sum() < MIN_SAMPLES_TO_TRAIN:
                return
            X = X[valid_mask]
            y = y[valid_mask]

            self._build_pipeline()
            self.model.fit(X, y)
            self.is_fitted = True
            self.last_trained = datetime.now(timezone.utc)
            self.save_model()
            log.info("ml.model.retrained", samples=len(df), features=len(self.FEATURE_COLS))
        except Exception as e:
            log.error("ml.retrain.failed", error=str(e))
        finally:
            self._retrain_in_progress = False

    def _enrich_with_yield_history(self, df: pd.DataFrame) -> pd.DataFrame:
        try:
            if not self.YIELD_DATA_PATH.exists():
                return df

            yields_df = pd.read_csv(self.YIELD_DATA_PATH)
            if yields_df.empty:
                return df

            for idx, row in yields_df.iterrows():
                marinade_apy = float(row.get("marinade_apy", 0))
                mfi_apy = float(row.get("marginfi_sol_supply_apy", 0))
                kamino_apy = float(row.get("kamino_sol_supply_apy", 0))

                yields_df.at[idx, "target_staking"] = marinade_apy
                yields_df.at[idx, "target_lending"] = max(mfi_apy, kamino_apy)
                vol = float(row.get("jupiter_24h_volume_usd", 0))
                yields_df.at[idx, "target_trading"] = min(50.0, max(-20.0, (vol / 1e9) * 5.0))

            for col in self.FEATURE_COLS:
                if col not in yields_df.columns:
                    yields_df[col] = 0.0

            for col in self.TARGET_COLS:
                if col not in yields_df.columns:
                    yields_df[col] = np.nan

            common_cols = [c for c in df.columns if c in yields_df.columns]
            yields_subset = yields_df[common_cols]

            nan_mask = df[self.TARGET_COLS].isna().all(axis=1)
            if nan_mask.any() and not yields_subset.empty:
                latest_yields = yields_df.iloc[-1]
                for col in self.TARGET_COLS:
                    if col in latest_yields:
                        df.loc[nan_mask, col] = df.loc[nan_mask, col].fillna(latest_yields[col])

            required_cols = self.FEATURE_COLS + self.TARGET_COLS + ["timestamp"]
            available = [c for c in required_cols if c in yields_df.columns]
            if len(available) >= len(self.FEATURE_COLS) + len(self.TARGET_COLS):
                extra_rows = yields_df[available].dropna(subset=[c for c in self.TARGET_COLS if c in yields_df.columns])
                if not extra_rows.empty:
                    for col in df.columns:
                        if col not in extra_rows.columns:
                            extra_rows[col] = 0.0 if col != "timestamp" else ""
                    df = pd.concat([df, extra_rows[df.columns]], ignore_index=True)

            return df

        except Exception as e:
            log.warning("ml.enrich.failed", error=str(e))
            return df

    def backfill_target(self, actual_return: float):
        try:
            if not self.DATA_PATH.exists():
                return
            df = pd.read_csv(self.DATA_PATH)
            if df.empty:
                return

            nan_mask = df["target_trading"].isna()
            if nan_mask.any():
                last_nan_idx = nan_mask[nan_mask].index[-1]
                df.at[last_nan_idx, "target_trading"] = actual_return

                if self.YIELD_DATA_PATH.exists():
                    yields_df = pd.read_csv(self.YIELD_DATA_PATH)
                    if not yields_df.empty:
                        latest = yields_df.iloc[-1]
                        if pd.isna(df.at[last_nan_idx, "target_staking"]):
                            df.at[last_nan_idx, "target_staking"] = float(latest.get("marinade_apy", 6.8))
                        if pd.isna(df.at[last_nan_idx, "target_lending"]):
                            mfi = float(latest.get("marginfi_sol_supply_apy", 0))
                            kamino = float(latest.get("kamino_sol_supply_apy", 0))
                            df.at[last_nan_idx, "target_lending"] = max(mfi, kamino)

                df.to_csv(self.DATA_PATH, index=False)
        except Exception as e:
            log.warning("ml.backfill.failed", error=str(e))

    async def train_on_real_pnl(self, session, batch_size: int = 100):
        try:
            from agent.db.models import MlTrainingData
            from sqlalchemy import select, and_
            from datetime import datetime, timedelta, timezone
            
            cutoff = datetime.now(timezone.utc) - timedelta(days=7)
            result = await session.execute(
                select(MlTrainingData).where(
                    and_(
                        MlTrainingData.used_for_training == False,
                        MlTrainingData.realized_return_7d != None,
                        MlTrainingData.created_at < cutoff
                    )
                ).limit(batch_size)
            )
            training_records = result.scalars().all()
            
            if len(training_records) < 10:
                log.info("ml.online_learning.insufficient_data", count=len(training_records))
                return
                
            new_samples = []
            for record in training_records:
                features = {
                    "volatility": record.volatility_at_decision,
                    "momentum": record.momentum_at_decision,
                    "volume_usd": 0,  # filled from snapshot if available
                    "sol_price": float(record.sol_price_at_decision),
                    "btc_correlation": 0.8,
                    "marinade_apy": record.marinade_apy or 0,
                    "marginfi_sol_supply_apy": record.marginfi_apy or 0,
                    "kamino_sol_supply_apy": record.kamino_apy or 0,
                    "marginfi_sol_utilization": 0,
                    "kamino_sol_utilization": 0,
                    "jupiter_24h_volume_usd": 0,
                    "jupiter_price_impact_bps": 0,
                }
                
                targets = {
                    "target_staking": record.realized_return_7d if record.staking_bps > 5000 else 0,
                    "target_lending": record.realized_return_7d if record.lending_bps > 5000 else 0,
                    "target_trading": record.realized_return_7d if record.trading_bps > 5000 else 0,
                }
                
                total_bps = record.staking_bps + record.lending_bps + record.trading_bps
                if total_bps > 0:
                    targets["target_staking"] = record.realized_return_7d * (record.staking_bps / total_bps)
                    targets["target_lending"] = record.realized_return_7d * (record.lending_bps / total_bps)
                    targets["target_trading"] = record.realized_return_7d * (record.trading_bps / total_bps)
                
                sample = {**features, **targets}
                new_samples.append(sample)
                
                record.used_for_training = True
                record.training_batch_id = f"batch_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M')}"
            
            if not new_samples:
                return
                
            if self.DATA_PATH.exists():
                df = pd.read_csv(self.DATA_PATH)
            else:
                df = pd.DataFrame(columns=self.FEATURE_COLS + self.TARGET_COLS)
                
            new_df = pd.DataFrame(new_samples)
            df = pd.concat([df, new_df], ignore_index=True)
            
            df = df.tail(5000)
            df.to_csv(self.DATA_PATH, index=False)
            
            self._observation_count = len(df)
            self.maybe_retrain()
            
            await session.commit()
            log.info("ml.online_learning.completed", samples=len(new_samples), total_observations=len(df))
            
        except Exception as e:
            log.error("ml.online_learning.failed", error=str(e))

    def compute_feature_importance(self) -> Dict[str, float]:
        if not self.is_fitted or not self.model:
            return {}
            
        try:
            regressor = self.model.named_steps.get("regressor")
            if not regressor:
                return {}
                
            importances = []
            for estimator in regressor.estimators_:
                if hasattr(estimator, "feature_importances_"):
                    importances.append(estimator.feature_importances_)
                    
            if not importances:
                return {}
                
            avg_importance = np.mean(importances, axis=0)
            return dict(zip(self.FEATURE_COLS, avg_importance))
            
        except Exception as e:
            log.warning("ml.feature_importance.failed", error=str(e))
            return {}

    def save_model(self):
        if self.is_fitted and self.model:
            joblib.dump(self.model, self.MODEL_PATH)
            log.info("ml.model.saved")

    def predict_yields_with_confidence(
        self,
        current_snapshot: Dict,
        protocol_yields: Optional[Dict] = None,
        macro_data: Optional[Dict] = None,
        cex_data: Optional[Dict] = None
    ) -> Tuple[float, float, float, float]:
        feature_values = self._build_feature_vector(
            current_snapshot, protocol_yields, macro_data, cex_data
        )
        
        confidence = self._calculate_confidence(
            current_snapshot, protocol_yields, macro_data, cex_data
        )
        
        staking, lending, trading = self._predict_from_features(feature_values)
        if confidence < 50:
            staking = staking * 0.9
            lending = lending * 0.85
            trading = trading * 0.7 if trading > 0 else trading * 1.3
        
        return staking, lending, trading, confidence
    
    def _build_feature_vector(
        self,
        snapshot: Dict,
        protocol_yields: Optional[Dict],
        macro_data: Optional[Dict],
        cex_data: Optional[Dict]
    ) -> Dict[str, float]:
        features = {
            "volatility": snapshot.get("volatility", 50.0),
            "momentum": snapshot.get("momentum", 0.0),
            "volume_usd": snapshot.get("volume", 5e8),
            "sol_price": snapshot.get("sol_price", 150.0),
            "btc_correlation": snapshot.get("btc_correlation", 0.8),
            "eth_correlation": snapshot.get("eth_correlation", 0.75),
            "price_change_24h": snapshot.get("price_change_24h", 0.0),
            "fear_greed_index": snapshot.get("fear_greed_index", 50.0),
            "marinade_apy": 6.8,
            "marginfi_sol_supply_apy": 0.0,
            "kamino_sol_supply_apy": 0.0,
            "marginfi_sol_utilization": 0.0,
            "kamino_sol_utilization": 0.0,
            "jupiter_24h_volume_usd": 0.0,
            "jupiter_price_impact_bps": 50.0,
            "fed_funds_rate": 5.33,
            "treasury_10y_yield": 4.35,
            "inflation_rate": 3.0,
            "dxy_index": 100.0,
            "binance_sol_price": snapshot.get("sol_price", 150.0),
            "coinbase_sol_price": snapshot.get("sol_price", 150.0),
            "cex_defi_spread_bps": 0.0,
            "ondo_treasury_yield": 4.65,
            "realt_avg_yield": 8.5,
            "solana_tps": 2000.0,
            "network_congestion": 0.3,
            "stake_weighted_quality": 0.95,
        }
        
        if protocol_yields:
            features.update({
                "marinade_apy": protocol_yields.get("marinade_apy", features["marinade_apy"]),
                "marginfi_sol_supply_apy": protocol_yields.get("marginfi_sol_supply_apy", 0),
                "kamino_sol_supply_apy": protocol_yields.get("kamino_sol_supply_apy", 0),
                "marginfi_sol_utilization": protocol_yields.get("marginfi_sol_utilization", 0),
                "kamino_sol_utilization": protocol_yields.get("kamino_sol_utilization", 0),
                "jupiter_24h_volume_usd": protocol_yields.get("jupiter_24h_volume_usd", 0),
                "jupiter_price_impact_bps": protocol_yields.get("jupiter_sol_usdc_price_impact_bps", 50),
            })
        
        if macro_data:
            features.update({
                "fed_funds_rate": macro_data.get("fed_funds_rate_pct", features["fed_funds_rate"]),
                "treasury_10y_yield": macro_data.get("treasury_10y_pct", features["treasury_10y_yield"]),
                "inflation_rate": macro_data.get("inflation_rate", features["inflation_rate"]),
            })
        
        if cex_data:
            binance_price = cex_data.get("binance", {}).get("last", features["sol_price"])
            coinbase_price = cex_data.get("coinbase", {}).get("last", features["sol_price"])
            defi_price = features["sol_price"]
            cex_avg = (binance_price + coinbase_price) / 2
            spread_bps = abs(cex_avg - defi_price) / defi_price * 10000
            
            features.update({
                "binance_sol_price": binance_price,
                "coinbase_sol_price": coinbase_price,
                "cex_defi_spread_bps": spread_bps,
            })
        
        return features
    
    def _calculate_confidence(
        self,
        snapshot: Dict,
        protocol_yields: Optional[Dict],
        macro_data: Optional[Dict],
        cex_data: Optional[Dict]
    ) -> float:
        confidence = 50.0
        if protocol_yields:
            confidence += 20
            if all(k in protocol_yields for k in ["marinade_apy", "marginfi_sol_supply_apy"]):
                confidence += 10
        if macro_data:
            confidence += 10
        if cex_data:
            confidence += 10
        if self._observation_count < MIN_SAMPLES_TO_TRAIN:
            confidence *= 0.5
        elif self._observation_count < MIN_SAMPLES_TO_TRAIN * 2:
            confidence *= 0.8
        if self.last_trained:
            hours_since_train = (datetime.now(timezone.utc) - self.last_trained).total_seconds() / 3600
            if hours_since_train > 24:
                confidence *= 0.9
            if hours_since_train > 48:
                confidence *= 0.8
        
        return min(100.0, max(0.0, confidence))
    
    def _predict_from_features(self, feature_values: Dict[str, float]) -> Tuple[float, float, float]:
        if not self.is_fitted and feature_values.get("marinade_apy"):
            staking_yield = feature_values.get("marinade_apy", FALLBACK_YIELDS[0])
            lending_yield = max(
                feature_values.get("marginfi_sol_supply_apy", 0),
                feature_values.get("kamino_sol_supply_apy", 0)
            ) or FALLBACK_YIELDS[1]
            trading_yield = 0.0
            return staking_yield, lending_yield, trading_yield
        
        if not self.is_fitted or not self.model:
            return FALLBACK_YIELDS
        
        # prepare dataframe for prediction
        live_df = pd.DataFrame([feature_values])
        live_df = live_df.replace([np.inf, -np.inf], np.nan).fillna(0.0)
        
        # ensure all feature columns exist
        for col in self.FEATURE_COLS:
            if col not in live_df.columns:
                live_df[col] = 0.0
        
        try:
            predictions = self.model.predict(live_df[self.FEATURE_COLS])[0]
            staking_yield = float(np.clip(predictions[0], 3.0, 12.0))
            lending_yield = float(np.clip(predictions[1], 1.0, 20.0))
            trading_yield = float(np.clip(predictions[2], -30.0, 50.0))
            
            return staking_yield, lending_yield, trading_yield
        except Exception as e:
            log.error("ml.predict.failed", error=str(e))
            return FALLBACK_YIELDS
    
    def predict_yields(
        self,
        current_snapshot: Dict,
        protocol_yields: Optional[Dict] = None,
        macro_data: Optional[Dict] = None,
        cex_data: Optional[Dict] = None
    ) -> Tuple[float, float, float]:
        cycle_key = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M")
        if self._last_recorded_cycle != cycle_key:
            self.record_observation(current_snapshot, protocol_yields)
            self.maybe_retrain()
            self._last_recorded_cycle = cycle_key

        # build feature vector with all available data sources
        feature_values = self._build_feature_vector(
            current_snapshot, protocol_yields, macro_data, cex_data
        )
        
        # use unified prediction logic
        return self._predict_from_features(feature_values)


predictor_instance = MarketPredictor()

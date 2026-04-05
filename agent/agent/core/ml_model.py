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

# Conservative fallback yields when model has no real data
FALLBACK_YIELDS = (6.8, 5.0, 0.0)  # staking, lending, trading (0% trading = safe)

MIN_SAMPLES_TO_TRAIN = 50   # need at least 50 data points before training
RETRAIN_INTERVAL_HOURS = 6  # re-train every 6 hours if new data available


class MarketPredictor:
    """
    Scikit-Learn powered ML model for predicting DeFi protocol yields.

    Trained on REAL historical protocol data:
    - Marinade staking APY
    - marginfi / Kamino lending rates
    - Jupiter trading volume (opportunity proxy)

    Uses MultiOutputRegressor with HistGradientBoostingRegressor to predict
    three targets simultaneously: staking_yield, lending_yield, trading_yield.

    Features include both market conditions (volatility, momentum, SOL price)
    and protocol-specific metrics (utilization rates, TVL, spreads).
    """

    MODEL_DIR = Path("data/models")
    MODEL_PATH = MODEL_DIR / "yield_predictor_v2.joblib"
    DATA_PATH = MODEL_DIR / "market_history.csv"
    YIELD_DATA_PATH = Path("data/yields/protocol_yields.csv")

    # Extended feature set including real protocol data
    FEATURE_COLS = [
        # Market conditions
        "volatility",
        "momentum",
        "volume_usd",
        "sol_price",
        "btc_correlation",
        # Real protocol metrics
        "marinade_apy",
        "marginfi_sol_supply_apy",
        "kamino_sol_supply_apy",
        "marginfi_sol_utilization",
        "kamino_sol_utilization",
        "jupiter_24h_volume_usd",
        "jupiter_price_impact_bps",
    ]

    # Three target columns — real protocol yields
    TARGET_COLS = ["target_staking", "target_lending", "target_trading"]

    def __init__(self):
        self.model: Optional[Pipeline] = None
        self.last_trained: Optional[datetime] = None
        self.is_fitted = False
        self._observation_count = 0
        self._last_recorded_cycle: Optional[str] = None
        self._retrain_in_progress = False  # A-1: guard for background retrain thread

        self.MODEL_DIR.mkdir(parents=True, exist_ok=True)
        self._load_or_init_model()

    def _load_or_init_model(self):
        try:
            if self.MODEL_PATH.exists():
                loaded = joblib.load(self.MODEL_PATH)
                # L-4 FIX: Validate feature count of loaded model against current FEATURE_COLS.
                # If features changed between versions, force a retrain instead of using a stale model.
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
            # Count existing history
            if self.DATA_PATH.exists():
                df = pd.read_csv(self.DATA_PATH)
                self._observation_count = len(df)
                log.info("ml.model.history_loaded", count=self._observation_count)
        except Exception as e:
            log.error("ml.model.load_error", error=str(e))
            self._build_pipeline()

    def _build_pipeline(self):
        """
        Build Scikit-Learn Pipeline with MultiOutputRegressor.
        Predicts three targets: staking, lending, and trading yields.
        """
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
        """
        Record a real market observation with protocol yield data for training.
        Called after each decision cycle with actual market + protocol data.

        Args:
            snapshot: Market conditions (volatility, momentum, sol_price, etc.)
            protocol_yields: Real protocol yield data from YieldFetcher
        """
        row = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            # Market features
            "volatility": snapshot.get("volatility", 0),
            "momentum": snapshot.get("momentum", 0),
            "volume_usd": snapshot.get("volume", 0),
            "sol_price": snapshot.get("sol_price", 0),
            "btc_correlation": snapshot.get("btc_correlation", 0),
            # Protocol features (from YieldFetcher)
            "marinade_apy": 0.0,
            "marginfi_sol_supply_apy": 0.0,
            "kamino_sol_supply_apy": 0.0,
            "marginfi_sol_utilization": 0.0,
            "kamino_sol_utilization": 0.0,
            "jupiter_24h_volume_usd": 0.0,
            "jupiter_price_impact_bps": 0.0,
            # Targets: real protocol yields (filled from protocol_yields or backfilled)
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
        """
        A-1 FIX: Schedule retrain in a background thread instead of blocking the decision cycle.
        On a 1-core/2GB VPS, scikit-learn training on growing CSV data can block for seconds to minutes.
        The prediction path uses the already-fitted model; retraining updates it asynchronously.
        """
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
        """Actual retraining logic, runs in a background thread."""
        self._retrain_in_progress = True
        try:
            df = pd.read_csv(self.DATA_PATH)

            # Also merge in yield history from YieldFetcher if available
            df = self._enrich_with_yield_history(df)

            # Drop rows without all three targets
            df = df.dropna(subset=self.TARGET_COLS, how="all")
            # Fill remaining NaNs in targets with column median
            for col in self.TARGET_COLS:
                if df[col].isna().any():
                    df[col] = df[col].fillna(df[col].median())

            if len(df) < MIN_SAMPLES_TO_TRAIN:
                return

            # Keep only the last 5000 observations for training
            df = df.tail(5000)

            # Ensure feature columns exist with defaults
            for col in self.FEATURE_COLS:
                if col not in df.columns:
                    df[col] = 0.0

            X = df[self.FEATURE_COLS].copy()
            y = df[self.TARGET_COLS].copy()

            # Sanitize: replace Inf with NaN, then fill NaN
            X = X.replace([np.inf, -np.inf], np.nan).fillna(0.0)
            y = y.replace([np.inf, -np.inf], np.nan)
            for col in y.columns:
                median_val = y[col].median()
                y[col] = y[col].fillna(median_val if pd.notna(median_val) else 0.0)

            # Drop rows where all targets are zero (no useful signal)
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
        """
        Merge protocol yield history from YieldFetcher CSV into training data.
        Uses the yield data as both features and targets.
        """
        try:
            if not self.YIELD_DATA_PATH.exists():
                return df

            yields_df = pd.read_csv(self.YIELD_DATA_PATH)
            if yields_df.empty:
                return df

            # Use real protocol yields as training targets where available
            # Staking target = Marinade APY (the real, observed staking yield)
            # Lending target = best of marginfi/Kamino SOL supply APY
            # Trading target = derived from volume momentum and price changes
            for idx, row in yields_df.iterrows():
                marinade_apy = float(row.get("marinade_apy", 0))
                mfi_apy = float(row.get("marginfi_sol_supply_apy", 0))
                kamino_apy = float(row.get("kamino_sol_supply_apy", 0))

                yields_df.at[idx, "target_staking"] = marinade_apy
                yields_df.at[idx, "target_lending"] = max(mfi_apy, kamino_apy)
                # Trading target: use volume-based momentum proxy
                vol = float(row.get("jupiter_24h_volume_usd", 0))
                yields_df.at[idx, "target_trading"] = min(50.0, max(-20.0, (vol / 1e9) * 5.0))

            # Ensure feature columns exist in yield data
            for col in self.FEATURE_COLS:
                if col not in yields_df.columns:
                    yields_df[col] = 0.0

            for col in self.TARGET_COLS:
                if col not in yields_df.columns:
                    yields_df[col] = np.nan

            # Select only columns that exist in both DataFrames
            common_cols = [c for c in df.columns if c in yields_df.columns]
            yields_subset = yields_df[common_cols]

            # Backfill targets in main df from yield history where missing
            nan_mask = df[self.TARGET_COLS].isna().all(axis=1)
            if nan_mask.any() and not yields_subset.empty:
                # Use latest yield observation as target for unfilled rows
                latest_yields = yields_df.iloc[-1]
                for col in self.TARGET_COLS:
                    if col in latest_yields:
                        df.loc[nan_mask, col] = df.loc[nan_mask, col].fillna(latest_yields[col])

            # Append yield history rows that have complete feature+target data
            required_cols = self.FEATURE_COLS + self.TARGET_COLS + ["timestamp"]
            available = [c for c in required_cols if c in yields_df.columns]
            if len(available) >= len(self.FEATURE_COLS) + len(self.TARGET_COLS):
                extra_rows = yields_df[available].dropna(subset=[c for c in self.TARGET_COLS if c in yields_df.columns])
                if not extra_rows.empty:
                    # Add missing columns with defaults
                    for col in df.columns:
                        if col not in extra_rows.columns:
                            extra_rows[col] = 0.0 if col != "timestamp" else ""
                    df = pd.concat([df, extra_rows[df.columns]], ignore_index=True)

            return df

        except Exception as e:
            log.warning("ml.enrich.failed", error=str(e))
            return df

    def backfill_target(self, actual_return: float):
        """
        Fill the most recent observation's targets with real protocol yields.
        Called at the start of each cycle with the observed returns from the previous cycle.

        For backward compatibility, actual_return is used as the trading target.
        Staking and lending targets are pulled from the latest yield history.
        """
        try:
            if not self.DATA_PATH.exists():
                return
            df = pd.read_csv(self.DATA_PATH)
            if df.empty:
                return

            # Fill the last row that has NaN targets
            nan_mask = df["target_trading"].isna()
            if nan_mask.any():
                last_nan_idx = nan_mask[nan_mask].index[-1]
                df.at[last_nan_idx, "target_trading"] = actual_return

                # Also backfill staking/lending from real protocol data if available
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

    def save_model(self):
        if self.is_fitted and self.model:
            joblib.dump(self.model, self.MODEL_PATH)
            log.info("ml.model.saved")

    def predict_yields(self, current_snapshot: Dict, protocol_yields: Optional[Dict] = None) -> Tuple[float, float, float]:
        """
        Predict optimal yields for (Staking, Lending, Trading).
        Uses real protocol data as features when available.
        Returns conservative fallback if model is not trained on real data.
        """
        # Record observation only once per cycle (deduplicate across risk profiles)
        cycle_key = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M")
        if self._last_recorded_cycle != cycle_key:
            self.record_observation(current_snapshot, protocol_yields)
            self.maybe_retrain()
            self._last_recorded_cycle = cycle_key

        # Build feature vector with real protocol data
        feature_values = {
            "volatility": current_snapshot.get("volatility", 50.0),
            "momentum": current_snapshot.get("momentum", 0.0),
            "volume_usd": current_snapshot.get("volume", 5e8),
            "sol_price": current_snapshot.get("sol_price", 150.0),
            "btc_correlation": current_snapshot.get("btc_correlation", 0.8),
            "marinade_apy": 0.0,
            "marginfi_sol_supply_apy": 0.0,
            "kamino_sol_supply_apy": 0.0,
            "marginfi_sol_utilization": 0.0,
            "kamino_sol_utilization": 0.0,
            "jupiter_24h_volume_usd": 0.0,
            "jupiter_price_impact_bps": 0.0,
        }

        if protocol_yields:
            feature_values["marinade_apy"] = protocol_yields.get("marinade_apy", 0)
            feature_values["marginfi_sol_supply_apy"] = protocol_yields.get("marginfi_sol_supply_apy", 0)
            feature_values["kamino_sol_supply_apy"] = protocol_yields.get("kamino_sol_supply_apy", 0)
            feature_values["marginfi_sol_utilization"] = protocol_yields.get("marginfi_sol_utilization", 0)
            feature_values["kamino_sol_utilization"] = protocol_yields.get("kamino_sol_utilization", 0)
            feature_values["jupiter_24h_volume_usd"] = protocol_yields.get("jupiter_24h_volume_usd", 0)
            feature_values["jupiter_price_impact_bps"] = protocol_yields.get("jupiter_sol_usdc_price_impact_bps", 0)

        # If we have real protocol yields but model isn't fitted, use them directly
        if (not self.is_fitted or not self.model) and protocol_yields:
            staking_yield = protocol_yields.get("marinade_apy", FALLBACK_YIELDS[0])
            mfi = protocol_yields.get("marginfi_sol_supply_apy", 0)
            kamino = protocol_yields.get("kamino_sol_supply_apy", 0)
            lending_yield = max(mfi, kamino) if max(mfi, kamino) > 0 else FALLBACK_YIELDS[1]
            # Trading yield: conservative without ML model
            trading_yield = 0.0
            log.info("ml.predict.protocol_direct", staking=staking_yield, lending=lending_yield)
            return staking_yield, lending_yield, trading_yield

        if not self.is_fitted or not self.model:
            log.info("ml.predict.fallback", reason="model_not_fitted")
            return FALLBACK_YIELDS

        live_df = pd.DataFrame([feature_values])
        # Sanitize input: replace Inf/NaN to prevent garbage predictions
        live_df = live_df.replace([np.inf, -np.inf], np.nan).fillna(0.0)

        try:
            predictions = self.model.predict(live_df)[0]
            staking_yield = float(np.clip(predictions[0], 3.0, 12.0))
            lending_yield = float(np.clip(predictions[1], 1.0, 20.0))
            trading_yield = float(np.clip(predictions[2], -30.0, 50.0))

            log.info(
                "ml.predict.ok",
                staking=round(staking_yield, 2),
                lending=round(lending_yield, 2),
                trading=round(trading_yield, 2),
            )

            return staking_yield, lending_yield, trading_yield

        except Exception as e:
            log.error("ml.predict.failed", error=str(e))
            return FALLBACK_YIELDS


predictor_instance = MarketPredictor()

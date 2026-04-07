"""
unit tests for kaovault ai agent.
"""
import asyncio
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import numpy as np

# add parent to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from agent.core.ml_model_v2 import ProductionPredictor, PredictionResult
from agent.core.nlp_sentiment import SentimentAnalyzer, NLPDataCollector, SentimentSnapshot
from agent.core.market_analyzer import MarketAnalyzer
from agent.core.yield_fetcher import YieldFetcher, ProtocolYields


# ─────────────────────────────────────────────────────────────────────────────
# ml model tests
# ─────────────────────────────────────────────────────────────────────────────

class TestProductionPredictor:
    """tests for the pytorch ml model."""
    
    @pytest.fixture
    def predictor(self):
        """Create predictor with temp directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            predictor = ProductionPredictor(device="cpu")
            predictor.MODEL_DIR = Path(tmpdir)
            yield predictor
    
    def test_cold_start_prediction(self, predictor):
        """Test that cold start returns valid prediction without hardcoded yields."""
        result = predictor._cold_start_prediction()
        
        assert isinstance(result, PredictionResult)
        # should not have hardcoded yields like (6.8, 5.0, 0.0)
        # should be 0 or from learned statistics
        assert 0 <= result.confidence <= 100
        assert isinstance(result.staking_yield, float)
        assert isinstance(result.lending_yield, float)
        assert isinstance(result.trading_yield, float)
    
    def test_predict_without_training(self, predictor):
        """Test prediction on fresh model without training."""
        features = {
            "volatility": 50.0,
            "momentum": 0.5,
            "volume_usd": 1000000,
            "sol_price": 150.0,
            "marinade_apy": 7.0,
            "marginfi_sol_supply_apy": 8.0,
            "kamino_sol_supply_apy": 7.5,
        }
        
        # fill remaining features
        for col in predictor.FEATURE_COLS:
            if col not in features:
                features[col] = 0.0
        
        result = predictor.predict(features)
        
        assert isinstance(result, PredictionResult)
        assert 0 <= result.confidence <= 100
        assert result.staking_uncertainty >= 0
        assert result.lending_uncertainty >= 0
        assert result.trading_uncertainty >= 0
    
    def test_prediction_confidence_bounds(self, predictor):
        """Test that confidence is properly bounded."""
        features = {col: 50.0 for col in predictor.FEATURE_COLS}
        
        result = predictor.predict(features)
        
        assert 0 <= result.confidence <= 100
        # high uncertainty should lead to low confidence
        if result.staking_uncertainty > 5:
            assert result.confidence < 80
    
    def test_feature_importance_shape(self, predictor):
        """Test feature importance has correct shape."""
        # need trained models for this
        predictor._init_fresh_ensemble()
        
        importance = predictor.get_feature_importance()
        
        # should have entry for each feature
        assert len(importance) == len(predictor.FEATURE_COLS) or len(importance) == 0
        
        if importance:
            for col in predictor.FEATURE_COLS:
                assert col in importance
                assert isinstance(importance[col], float)
    
    def test_save_and_load_models(self, predictor):
        """Test model persistence."""
        predictor._init_fresh_ensemble()
        
        # save
        predictor._save_models()
        
        # check files exist
        for i in range(3):  # ENSEMBLE_SIZE
            assert (predictor.MODEL_DIR / f"ensemble_model_{i}.pt").exists()
        assert (predictor.MODEL_DIR / "scalers.pkl").exists()
    
    def test_yield_statistics_update(self, predictor):
        """Test yield statistics are calculated correctly."""
        # fake target data
        targets = np.array([
            [6.0, 5.0, 10.0],
            [7.0, 6.0, -5.0],
            [6.5, 5.5, 15.0],
            [7.5, 6.5, 20.0],
        ])
        
        predictor._update_yield_statistics(targets)
        
        stats_path = predictor.MODEL_DIR / "yield_statistics.json"
        assert stats_path.exists()
        
        with open(stats_path) as f:
            stats = json.load(f)
        
        assert "staking" in stats
        assert "lending" in stats
        assert "trading" in stats
        
        # Check stats are reasonable
        assert stats["staking"]["mean"] > 0
        assert stats["staking"]["std"] >= 0


# ─────────────────────────────────────────────────────────────────────────────
# NLP Sentiment Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestSentimentAnalyzer:
    """Test NLP sentiment analysis."""
    
    @pytest.fixture
    def analyzer(self):
        return SentimentAnalyzer()
    
    def test_positive_sentiment(self, analyzer):
        """Test bullish text detection."""
        text = "SOL is breaking out to new ATH! Bullish momentum with massive institutional adoption."
        score = analyzer.analyze(text)
        assert score > 0.3  # Clearly positive
    
    def test_negative_sentiment(self, analyzer):
        """Test bearish text detection."""
        text = "SOL dumping hard, bear market continues. Major exploit feared, panic selling everywhere."
        score = analyzer.analyze(text)
        assert score < -0.3  # Clearly negative
    
    def test_neutral_sentiment(self, analyzer):
        """Test neutral text."""
        text = "The price of SOL is currently trading at $150. The market cap is $60 billion."
        score = analyzer.analyze(text)
        assert -0.3 < score < 0.3  # Neutral
    
    def test_crypto_specific_terms(self, analyzer):
        """Test crypto-specific vocabulary."""
        # Bullish crypto terms
        bullish = analyzer.analyze("Staking rewards are mooning, best APY in DeFi!")
        assert bullish > 0.2
        
        # Bearish crypto terms
        bearish = analyzer.analyze("Rug pull detected, protocol drained, stay away!")
        assert bearish < -0.2
    
    def test_negation_handling(self, analyzer):
        """Test that negation is handled."""
        positive = analyzer.analyze("SOL is bullish")
        negated = analyzer.analyze("SOL is not bullish")
        
        # Negated should be less positive or negative
        assert negated < positive
    
    def test_empty_text(self, analyzer):
        """Test empty text handling."""
        score = analyzer.analyze("")
        assert score == 0.0


class TestNLPDataCollector:
    """Test NLP data collection."""
    
    @pytest.fixture
    def collector(self):
        return NLPDataCollector()
    
    @pytest.mark.asyncio
    async def test_fetch_all_sentiment_structure(self, collector):
        """Test sentiment snapshot has correct structure."""
        snapshot = await collector.fetch_all_sentiment()
        
        assert isinstance(snapshot, SentimentSnapshot)
        assert -1.0 <= snapshot.twitter_sol_sentiment <= 1.0
        assert -1.0 <= snapshot.news_sentiment <= 1.0
        assert -1.0 <= snapshot.reddit_crypto_sentiment <= 1.0
        assert 0 <= snapshot.fear_greed_social <= 100
        assert 0 <= snapshot.google_trends_sol <= 100
    
    def test_social_fear_greed_calculation(self, collector):
        """Test fear/greed index calculation."""
        # All positive = high greed
        greed = collector._calculate_social_fear_greed(0.8, 0.7, 0.6)
        assert greed > 70
        
        # All negative = high fear
        fear = collector._calculate_social_fear_greed(-0.8, -0.7, -0.6)
        assert fear < 30
        
        # Neutral = middle
        neutral = collector._calculate_social_fear_greed(0, 0, 0)
        assert 45 <= neutral <= 55
    
    def test_to_features(self, collector):
        """Test conversion to ML features."""
        snapshot = SentimentSnapshot(
            timestamp=datetime.now(timezone.utc),
            twitter_sol_sentiment=0.5,
            discord_defi_sentiment=0.3,
            news_sentiment=0.4,
            fear_greed_social=70.0,
            whale_alert_sentiment=0.2,
            funding_rate_sentiment=-0.1,
            google_trends_sol=80.0,
            reddit_crypto_sentiment=0.6,
        )
        
        features = snapshot.to_features()
        
        assert "twitter_sol_sentiment" in features
        assert "discord_defi_sentiment" in features
        assert "fear_greed_social" in features
        assert features["twitter_sol_sentiment"] == 0.5


# ─────────────────────────────────────────────────────────────────────────────
# Market Analyzer Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestMarketAnalyzer:
    """Test market analysis logic."""
    
    @pytest.fixture
    def analyzer(self):
        return MarketAnalyzer()
    
    def test_compute_dynamic_returns(self, analyzer):
        """Test dynamic return computation."""
        protocol_yields = {
            "marinade_apy": 7.0,
            "marginfi_sol_supply_apy": 8.0,
            "kamino_sol_supply_apy": 7.5,
            "jupiter_24h_volume_usd": 500_000_000,
        }
        snapshot_data = {
            "momentum": 0.1,
            "volatility": 50,
        }
        
        returns = analyzer.compute_dynamic_returns(protocol_yields, snapshot_data)
        
        assert len(returns) == 3  # staking, lending, trading
        assert returns[0] > 0  # Staking should be positive
        assert returns[1] > 0  # Lending should be positive
    
    def test_compute_dynamic_covariance(self, analyzer):
        """Test covariance matrix computation."""
        vol = 0.6
        momentum = 0.05
        
        cov = analyzer.compute_dynamic_covariance(vol, momentum)
        
        assert cov.shape == (3, 3)
        # Diagonal should be positive (variances)
        assert cov[0, 0] > 0
        assert cov[1, 1] > 0
        assert cov[2, 2] > 0
        # Should be symmetric
        assert np.allclose(cov, cov.T)


# ─────────────────────────────────────────────────────────────────────────────
# Yield Fetcher Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestYieldFetcher:
    """Test yield fetching."""
    
    @pytest.fixture
    def fetcher(self):
        return YieldFetcher()
    
    @pytest.mark.asyncio
    async def test_fetch_all_yields_structure(self, fetcher):
        """Test that fetch_all_yields returns proper structure."""
        # This might fail without network, so mock it
        with patch.object(fetcher, '_http') as mock_http:
            mock_response = MagicMock()
            mock_response.json = AsyncMock(return_value=0.072)
            mock_response.raise_for_status = MagicMock()
            mock_http.get = AsyncMock(return_value=mock_response)
            
            yields = await fetcher.fetch_all_yields()
            
            assert isinstance(yields, ProtocolYields)
            assert yields.timestamp > 0
    
    def test_persist_yields(self, fetcher):
        """Test yield persistence."""
        with tempfile.TemporaryDirectory() as tmpdir:
            fetcher.YIELD_HISTORY_DIR = Path(tmpdir)
            fetcher.YIELD_HISTORY_PATH = fetcher.YIELD_HISTORY_DIR / "yields.csv"
            
            yields = ProtocolYields(
                timestamp=1234567890,
                marinade_apy=7.0,
                marinade_tvl_sol=1000000,
                marinade_msol_price=1.1,
                marginfi_sol_supply_apy=8.0,
                marginfi_usdc_supply_apy=5.0,
                marginfi_sol_borrow_apy=10.0,
                marginfi_sol_utilization=0.7,
                kamino_sol_supply_apy=7.5,
                kamino_usdc_supply_apy=4.5,
                kamino_sol_utilization=0.6,
                jupiter_24h_volume_usd=1000000000,
                jupiter_sol_usdc_price_impact_bps=10,
            )
            
            fetcher.persist_yields(yields)
            
            assert fetcher.YIELD_HISTORY_PATH.exists()


# ─────────────────────────────────────────────────────────────────────────────
# Integration Tests
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_end_to_end_prediction_flow():
    """Test complete prediction flow from data to signal."""
    # This is a high-level integration test
    
    # 1. Create sentiment
    collector = NLPDataCollector()
    sentiment = await collector.fetch_all_sentiment()
    sentiment_features = sentiment.to_features()
    
    # 2. Create predictor and predict
    predictor = ProductionPredictor(device="cpu")
    
    # Build full feature set
    features = {col: 50.0 for col in predictor.FEATURE_COLS}
    features.update(sentiment_features)
    
    prediction = predictor.predict(features)
    
    # 3. Verify prediction can be used for allocation
    assert prediction.confidence >= 0
    assert prediction.confidence <= 100
    
    # Verify yields are reasonable numbers
    assert -50 < prediction.staking_yield < 100  # -50% to 100%
    assert -50 < prediction.lending_yield < 100
    assert -100 < prediction.trading_yield < 200  # Trading can have higher variance


def test_no_hardcoded_yields():
    """
    verify the model doesn't fall back to hardcoded yield values like (6.8, 5.0, 0.0)
    """
    predictor = ProductionPredictor(device="cpu")
    
    # Check that cold start doesn't return hardcoded values
    result = predictor._cold_start_prediction()
    
    # Hardcoded values from old model were (6.8, 5.0, 0.0)
    # New model should NOT return exactly these
    assert not (abs(result.staking_yield - 6.8) < 0.1 and 
                abs(result.lending_yield - 5.0) < 0.1 and
                abs(result.trading_yield - 0.0) < 0.1)


# ─────────────────────────────────────────────────────────────────────────────
# Run tests
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    pytest.main([__file__, "-v"])

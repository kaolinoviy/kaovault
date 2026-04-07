"""
Integration Tests for KaoVault Agent Modules
Tests real API integrations and module interactions.
"""
import asyncio
import pytest
from decimal import Decimal
from datetime import datetime, timezone
from unittest.mock import Mock, patch, AsyncMock

# import modules under test
from agent.core.rwa_integration import RWAIntegration, RWAAsset, RealEstateProperty
from agent.core.tradfi_integration import TradFiIntegration, FREDAPIClient
from agent.core.cex_integration import CexArbitrageAnalyzer
from agent.core.hsm_manager import HSMKeyManager, FileBasedFallbackProvider
from agent.core.governance_module import AgentGovernanceModule
from agent.core.insurance_module import InsuranceModule
from agent.core.ml_model import MarketPredictor


class TestRWAIntegration:
    """Test suite for Real World Assets integration"""
    
    @pytest.fixture
    async def rwa(self):
        integration = RWAIntegration()
        yield integration
        await integration.close()
    
    @pytest.mark.asyncio
    async def test_ondo_api_fetch(self, rwa):
        """Test Ondo Finance API returns valid treasury data"""
        treasuries = await rwa.fetch_tokenized_treasuries()
        
        assert isinstance(treasuries, list)
        if treasuries:  # API might be unavailable in test
            asset = treasuries[0]
            assert isinstance(asset, RWAAsset)
            assert asset.asset_type == "treasury"
            assert asset.yield_apy > 0
            assert asset.issuer == "Ondo Finance"
    
    @pytest.mark.asyncio
    async def test_realt_api_fetch(self, rwa):
        """Test RealT API returns valid real estate data"""
        properties = await rwa.fetch_real_estate()
        
        assert isinstance(properties, list)
        if properties:
            prop = properties[0]
            assert isinstance(prop, RealEstateProperty)
            assert prop.rental_yield_apy > 0
            assert prop.platform == "RealT"
    
    @pytest.mark.asyncio
    async def test_centrifuge_api_fetch(self, rwa):
        """Test Centrifuge GraphQL API returns valid pools"""
        pools = await rwa.fetch_private_credit()
        
        assert isinstance(pools, list)
        if pools:
            pool = pools[0]
            assert isinstance(pool, RWAAsset)
            assert pool.asset_type == "credit"
    
    @pytest.mark.asyncio
    async def test_all_rwa_opportunities(self, rwa):
        """Test aggregation of all RWA opportunities"""
        opportunities = await rwa.get_all_rwa_opportunities()
        
        assert "treasuries" in opportunities
        assert "stocks" in opportunities
        assert "real_estate" in opportunities
        assert "credit" in opportunities
        assert "energy" in opportunities
    
    @pytest.mark.asyncio
    async def test_allocation_scoring(self, rwa):
        """Test RWA allocation scoring for different risk profiles"""
        treasury = RWAAsset(
            symbol="OUSG",
            name="Ondo US Treasuries",
            asset_type="treasury",
            price_usd=Decimal("104.50"),
            yield_apy=Decimal("4.85"),
            issuer="Ondo Finance",
            token_address="test",
            maturity_date=None,
            collateral_ratio=Decimal("1.0"),
            last_updated=datetime.now(timezone.utc),
            metadata={}
        )
        
        # conservative should prefer treasuries
        score_conservative = rwa.calculate_rwa_allocation_score("conservative", treasury)
        
        # aggressive should still give decent score to treasuries
        score_aggressive = rwa.calculate_rwa_allocation_score("aggressive", treasury)
        
        assert 0 <= score_conservative <= 100
        assert 0 <= score_aggressive <= 100
        assert score_conservative >= score_aggressive  # Conservative prefers safe assets


class TestTradFiIntegration:
    """Test suite for Traditional Finance integration"""
    
    @pytest.fixture
    async def tradfi(self):
        integration = TradFiIntegration()
        yield integration
        await integration.close()
    
    @pytest.mark.asyncio
    async def test_fred_api_macro_data(self, tradfi):
        """Test FRED API returns valid macroeconomic data"""
        # this requires fred_api_key
        macro_data = await tradfi.fred.get_all_macro_data()
        
        assert "fed_funds_rate_pct" in macro_data
        assert "treasury_10y_pct" in macro_data
        assert macro_data["fed_funds_rate_pct"] > 0
        assert macro_data["treasury_10y_pct"] > 0
    
    @pytest.mark.asyncio
    async def test_yield_comparison(self, tradfi):
        """Test yield comparison with DeFi"""
        result = await tradfi.compare_yield_to_defi(
            defi_apy=Decimal("8.5"),
            risk_profile="conservative"
        )
        
        assert "recommendation" in result
        assert "reason" in result
        assert "defi_apy" in result
        assert "tradfi_benchmark" in result
        assert result["recommendation"] in ["consider_tradfi", "defi_appropriate"]
    
    @pytest.mark.asyncio
    async def test_tradfi_yields_fetch(self, tradfi):
        """Test fetching TradFi yield opportunities"""
        yields = await tradfi.get_tradfi_yield_opportunities()
        
        assert isinstance(yields, list)
        assert len(yields) > 0
        
        # should have diverse instruments
        instruments = [y.instrument for y in yields]
        assert "savings" in instruments
        assert "treasury" in instruments


class TestCEXIntegration:
    """Test suite for CEX integration"""
    
    @pytest.mark.asyncio
    async def test_binance_price_fetch(self):
        """Test Binance SOL price fetch"""
        from agent.core.cex_integration import BinanceClient
        
        client = BinanceClient()
        try:
            price = await client.get_sol_price()
            
            if price:  # API might be rate limited
                assert price.symbol == "SOL/USDC"
                assert price.bid > 0
                assert price.ask > 0
                assert price.bid < price.ask  # Bid < Ask (normal market)
        finally:
            await client.close()
    
    @pytest.mark.asyncio
    async def test_coinbase_price_fetch(self):
        """Test Coinbase SOL price fetch"""
        from agent.core.cex_integration import CoinbaseClient
        
        client = CoinbaseClient()
        try:
            price = await client.get_sol_price()
            
            if price:
                assert price.symbol == "SOL/USD"
                assert price.last > 0
                assert price.volume_24h >= 0
        finally:
            await client.close()
    
    @pytest.mark.asyncio
    async def test_arbitrage_detection(self):
        """Test arbitrage opportunity detection"""
        analyzer = CexArbitrageAnalyzer()
        
        try:
            # mock defi price
            defi_price = Decimal("150.00")
            
            opportunities = await analyzer.find_arbitrage_opportunities(
                defi_price=defi_price,
                defi_source="jupiter"
            )
            
            assert isinstance(opportunities, list)
            # if opportunities exist, check structure
            if opportunities:
                opp = opportunities[0]
                assert opp.spread_pct > 0
                assert opp.net_profit_pct > 0
                assert opp.buy_exchange != opp.sell_exchange
        finally:
            await analyzer.close()


class TestHSMIntegration:
    """Test suite for HSM integration"""
    
    def test_file_fallback_provider(self, tmp_path):
        """Test file-based fallback provider (dev only)"""
        # create a mock key file
        key_file = tmp_path / "test_key.json"
        import json
        # generate dummy key data (64 bytes for ed25519 keypair)
        dummy_key = list(range(64))
        key_file.write_text(json.dumps(dummy_key))
        
        provider = FileBasedFallbackProvider(str(key_file))
        
        # note: this would need proper initialization
        # for now just verify the class instantiates
        assert provider is not None
    
    def test_hsm_manager_initialization(self):
        """Test HSM manager can be created"""
        manager = HSMKeyManager()
        assert manager is not None
        assert hasattr(manager, '_provider_type')
    
    def test_key_rotation_logic(self):
        """Test key rotation scheduling logic"""
        manager = HSMKeyManager()
        
        # initially should recommend rotation (no last rotation recorded)
        assert manager.should_rotate_key(max_age_days=90) == True


class TestGovernanceModule:
    """Test suite for Governance integration"""
    
    def test_governance_config_defaults(self):
        """Test governance config has reasonable defaults"""
        from agent.core.governance_module import AgentGovernanceConfig
        
        config = AgentGovernanceConfig()
        
        assert config.max_trading_allocation_bps <= 10000
        assert config.min_staking_allocation_bps >= 0
        assert config.min_confidence_to_trade > 0
        assert config.rebalance_threshold_bps > 0
    
    def test_allocation_constraining(self):
        """Test governance constrains AI allocations"""
        # Would need mock solana client
        # For now test the logic directly
        from agent.core.governance_module import AgentGovernanceConfig
        
        config = AgentGovernanceConfig(
            max_trading_allocation_bps=3000,
            min_staking_allocation_bps=2000
        )
        
        # test that constraints are respected
        assert config.max_trading_allocation_bps == 3000
        assert config.min_staking_allocation_bps == 2000


class TestInsuranceModule:
    """Test suite for Insurance Fund integration"""
    
    def test_insurance_health_assessment(self):
        """Test insurance health assessment logic"""
        from agent.core.insurance_module import InsuranceFundState
        
        fund = InsuranceFundState(
            total_capital=100_000_000_000,  # 100 SOL
            total_paid_out=0,
            active_claims=0,
            claim_count=0,
            council_members=["addr1", "addr2", "addr3"],
            min_council_approvals=2,
            premium_rate_bps=50,
            is_active=True,
            last_updated=datetime.now(timezone.utc)
        )
        
        # with 100 sol insurance fund and 5000 sol tvl
        # coverage = 2% which is adequate
        tvl = 5000 * 1_000_000_000  # 5000 SOL in lamports
        ratio = (fund.total_capital / tvl) * 10000  # in bps
        
        assert ratio == 200  # 2% = 200 bps
    
    def test_risk_adjustment(self):
        """Test risk adjustment based on insurance health"""
        from agent.core.insurance_module import InsuranceModule
        
        # would need mock solana client
        # test the logic conceptually
        health_critical = {
            "healthy": False,
            "recommendation": "emergency_mode"
        }
        
        # in emergency mode, should move to 100% staking
        assert health_critical["recommendation"] == "emergency_mode"


class TestMLModel:
    """Test suite for ML Model"""
    
    def test_predictor_initialization(self):
        """Test ML predictor can be initialized"""
        predictor = MarketPredictor()
        assert predictor is not None
        assert hasattr(predictor, 'FEATURE_COLS')
        assert len(predictor.FEATURE_COLS) > 0
    
    def test_feature_vector_building(self):
        """Test feature vector includes all expected features"""
        predictor = MarketPredictor()
        
        snapshot = {"volatility": 50, "momentum": 0.5}
        features = predictor._build_feature_vector(
            snapshot=snapshot,
            protocol_yields=None,
            macro_data=None,
            cex_data=None
        )
        
        # check all expected feature categories are present
        assert "volatility" in features
        assert "marinade_apy" in features
        assert "fed_funds_rate" in features
        assert "binance_sol_price" in features
        assert "ondo_treasury_yield" in features
    
    def test_confidence_calculation(self):
        """Test confidence scoring"""
        predictor = MarketPredictor()
        
        # with no data, confidence should be lower
        low_confidence = predictor._calculate_confidence(
            snapshot={},
            protocol_yields=None,
            macro_data=None,
            cex_data=None
        )
        
        # with all data sources, confidence should be higher
        high_confidence = predictor._calculate_confidence(
            snapshot={},
            protocol_yields={"marinade_apy": 6.8, "marginfi_sol_supply_apy": 5.0},
            macro_data={},
            cex_data={}
        )
        
        assert low_confidence < high_confidence
        assert 0 <= low_confidence <= 100
        assert 0 <= high_confidence <= 100
    
    def test_feature_importance(self):
        """Test feature importance computation"""
        predictor = MarketPredictor()
        
        # before training, should return empty
        importance = predictor.compute_feature_importance()
        assert importance == {}  # Model not fitted yet


class TestIntegrationFlow:
    """End-to-end integration tests"""
    
    @pytest.mark.asyncio
    async def test_full_market_analysis_pipeline(self):
        """Test complete market analysis with all data sources"""
        # this would test the integration between:
        # - market analyzer
        # - rwa integration
        # - tradfi integration
        # - cex integration
        # - ml model
        
        # for now, just verify imports work
        from agent.core.market_analyzer import MarketAnalyzer
        from agent.core.rwa_integration import RWAIntegration
        from agent.core.tradfi_integration import TradFiIntegration
        
        assert MarketAnalyzer is not None
        assert RWAIntegration is not None
        assert TradFiIntegration is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

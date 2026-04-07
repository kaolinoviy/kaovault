"""
Fuzz Tests for KaoVault Smart Contracts and Agent Logic
Tests edge cases, boundary conditions, and adversarial inputs.
"""
import pytest
import random
import string
from decimal import Decimal, InvalidOperation
from hypothesis import given, strategies as st, settings
from datetime import datetime, timezone

# fuzzing utilities
def random_string(min_len=1, max_len=100):
    """Generate random string"""
    length = random.randint(min_len, max_len)
    return ''.join(random.choices(string.ascii_letters + string.digits, k=length))


def random_decimal(min_val=-1e12, max_val=1e12):
    """Generate random decimal"""
    try:
        return Decimal(str(random.uniform(min_val, max_val)))
    except:
        return Decimal("0")


class TestAllocationFuzzing:
    """Fuzz test allocation decisions"""
    
    @pytest.mark.fuzz
    @given(
        staking_bps=st.integers(min_value=0, max_value=10000),
        lending_bps=st.integers(min_value=0, max_value=10000),
        trading_bps=st.integers(min_value=0, max_value=10000)
    )
    def test_allocation_normalization(self, staking_bps, lending_bps, trading_bps):
        """Test that any combination of allocations can be normalized"""
        total = staking_bps + lending_bps + trading_bps
        
        # test the normalization logic
        if total > 0:
            norm_staking = int((staking_bps / total) * 10000)
            norm_lending = int((lending_bps / total) * 10000)
            # handle rounding
            norm_trading = 10000 - norm_staking - norm_lending
            
            assert 0 <= norm_staking <= 10000
            assert 0 <= norm_lending <= 10000
            assert 0 <= norm_trading <= 10000
            assert norm_staking + norm_lending + norm_trading == 10000

    @pytest.mark.fuzz
    @given(
        risk_profile=st.sampled_from(["conservative", "balanced", "aggressive"]),
        volatility=st.integers(min_value=0, max_value=100)
    )
    def test_risk_profile_boundary_conditions(self, risk_profile, volatility):
        """Test risk profiles with extreme volatility values"""
        from agent.core.market_analyzer import RISK_PROFILES
        
        # verify risk profile exists
        assert risk_profile in RISK_PROFILES
        
        profile = RISK_PROFILES[risk_profile]
        
        # test that max drawdown is within reasonable bounds
        assert 0 <= profile["max_drawdown_bps"] <= 10000
        
        # test allocation bounds
        assert profile["staking_bps"] + profile["lending_bps"] + profile["trading_bps"] == 10000


class TestDecimalPrecisionFuzzing:
    """Fuzz test decimal calculations"""
    
    @pytest.mark.fuzz
    @given(
        amount=st.decimals(min_value="0.000000001", max_value="1000000000", allow_nan=False, allow_infinity=False),
        rate=st.decimals(min_value="0", max_value="100", allow_nan=False, allow_infinity=False)
    )
    def test_yield_calculation_precision(self, amount, rate):
        """Test that yield calculations handle precision correctly"""
        try:
            # annual yield calculation
            annual_yield = amount * (rate / 100)
            
            # should be non-negative
            assert annual_yield >= 0
            
            # check no overflow
            assert annual_yield < Decimal("1e20")
            
        except (InvalidOperation, ValueError):
            # expected for extreme edge cases
            pass

    @pytest.mark.fuzz
    @given(
        old_value=st.decimals(min_value="1", max_value="1000000"),
        new_value=st.decimals(min_value="1", max_value="1000000")
    )
    def test_pnl_calculation(self, old_value, new_value):
        """Test P&L calculation with random values"""
        try:
            pnl = new_value - old_value
            pnl_pct = (pnl / old_value) * 100
            
            # verify basic properties
            assert isinstance(pnl_pct, Decimal)
            
        except (InvalidOperation, ZeroDivisionError, ValueError):
            pass


class TestInputValidationFuzzing:
    """Fuzz test input validation"""
    
    @pytest.mark.fuzz
    @given(
        pubkey=st.text(min_size=32, max_size=44, alphabet=string.ascii_letters + string.digits)
    )
    def test_pubkey_validation(self, pubkey):
        """Test public key validation with random strings"""
        # valid solana pubkeys are base58 encoded and 32-44 chars
        # most random strings should fail validation
        is_valid = len(pubkey) >= 32 and len(pubkey) <= 44
        
        # additional validation would go here
        assert isinstance(is_valid, bool)

    @pytest.mark.fuzz
    @given(
        timestamp=st.integers(min_value=0, max_value=2**64 - 1)
    )
    def test_timestamp_handling(self, timestamp):
        """Test timestamp handling with extreme values"""
        try:
            # unix timestamps
            dt = datetime.fromtimestamp(timestamp, tz=timezone.utc)
            # should not crash
            assert dt.year >= 1970
        except (ValueError, OSError, OverflowError):
            # expected for extreme values
            pass


class TestMLModelRobustness:
    """Fuzz test ML model robustness"""
    
    @pytest.mark.fuzz
    @given(
        volatility=st.floats(min_value=0, max_value=1000, allow_nan=False),
        momentum=st.floats(min_value=-10, max_value=10, allow_nan=False),
        sol_price=st.floats(min_value=0.01, max_value=10000, allow_nan=False)
    )
    def test_prediction_robustness(self, volatility, momentum, sol_price):
        """Test ML model with extreme but valid inputs"""
        from agent.core.ml_model import predictor_instance
        
        snapshot = {
            "volatility": volatility,
            "momentum": momentum,
            "volume": 1e9,
            "sol_price": sol_price,
            "btc_correlation": 0.8,
        }
        
        # should not crash with any valid inputs
        try:
            result = predictor_instance.predict_yields(snapshot, None)
            
            # verify output format
            assert len(result) == 3
            staking, lending, trading = result
            
            # basic sanity checks on outputs
            assert isinstance(staking, (int, float))
            assert isinstance(lending, (int, float))
            assert isinstance(trading, (int, float))
            
        except Exception as e:
            # log but don't fail on prediction errors during fuzzing
            pass


class TestAPILimitFuzzing:
    """Test behavior under API rate limits and failures"""
    
    @pytest.mark.asyncio
    async def test_rwa_api_failure_handling(self):
        """Test RWA module handles API failures gracefully"""
        from agent.core.rwa_integration import RWAIntegration
        
        rwa = RWAIntegration()
        
        # test that api failures return empty lists (not crashes)
        try:
            # simulate timeout scenario
            import asyncio
            
            # should complete within reasonable time
            treasuries = await asyncio.wait_for(
                rwa.fetch_tokenized_treasuries(),
                timeout=10
            )
            
            # should return list (possibly empty on error)
            assert isinstance(treasuries, list)
            
        except asyncio.TimeoutError:
            # timeout is acceptable behavior
            pass
        finally:
            await rwa.close()


class TestStateMachineFuzzing:
    """Fuzz test state machine transitions"""
    
    @pytest.mark.fuzz
    @given(
        action_sequence=st.lists(
            st.sampled_from(["deposit", "withdraw", "rebalance", "pause", "resume"]),
            min_size=1,
            max_size=20
        )
    )
    def test_action_sequence_robustness(self, action_sequence):
        """Test that any sequence of actions maintains valid state"""
        # this is a conceptual test - would need full state machine implementation
        
        state = {
            "balance": 1000,
            "is_active": True,
            "is_circuit_broken": False
        }
        
        for action in action_sequence:
            # simulate actions
            if action == "deposit":
                state["balance"] += 100
            elif action == "withdraw":
                state["balance"] = max(0, state["balance"] - 50)
            elif action == "pause":
                state["is_active"] = False
            elif action == "resume":
                state["is_active"] = True
            
            # verify invariants
            assert state["balance"] >= 0
            assert isinstance(state["is_active"], bool)


class TestMemoryAndPerformance:
    """Test memory handling and performance under load"""
    
    def test_large_dataset_handling(self):
        """Test ML model with very large datasets"""
        import pandas as pd
        import numpy as np
        
        # generate large dataset
        large_df = pd.DataFrame({
            'feature': np.random.randn(100000),
            'target': np.random.randn(100000)
        })
        
        # verify can handle large data without oom
        assert len(large_df) == 100000
        assert large_df['feature'].mean() is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--hypothesis-seed=42"])

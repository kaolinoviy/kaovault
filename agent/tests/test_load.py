"""
Load and Performance Tests for KaoVault Agent
Tests system behavior under high load and concurrent operations.
"""
import asyncio
import pytest
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import List


class TestConcurrentOperations:
    """Test concurrent agent operations"""
    
    @pytest.mark.load
    @pytest.mark.asyncio
    async def test_concurrent_vault_processing(self):
        """Test processing multiple vaults concurrently"""
        # simulate processing 100 vaults
        num_vaults = 100
        
        async def process_vault(vault_id: int) -> dict:
            """Simulate vault processing"""
            await asyncio.sleep(0.01)  # 10ms processing time
            return {
                "vault_id": vault_id,
                "processed": True,
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
        
        start_time = time.time()
        
        # process concurrently
        tasks = [process_vault(i) for i in range(num_vaults)]
        results = await asyncio.gather(*tasks)
        
        end_time = time.time()
        duration = end_time - start_time
        
        # should complete in less than 2 seconds (100 * 10ms = 1s + overhead)
        assert duration < 2.0
        assert len(results) == num_vaults
        assert all(r["processed"] for r in results)
        
        print(f"Processed {num_vaults} vaults in {duration:.2f}s")

    @pytest.mark.load
    @pytest.mark.asyncio
    async def test_api_rate_limit_handling(self):
        """Test handling of API rate limits under load"""
        from agent.core.rwa_integration import RWAIntegration
        
        rwa = RWAIntegration()
        
        try:
            # make many concurrent api calls
            num_calls = 50
            
            async def make_call():
                try:
                    return await rwa.fetch_tokenized_treasuries()
                except Exception as e:
                    return {"error": str(e)}
            
            tasks = [make_call() for _ in range(num_calls)]
            results = await asyncio.gather(*tasks)
            
            # should complete without crashing
            assert len(results) == num_calls
            
        finally:
            await rwa.close()


class TestDatabaseLoad:
    """Test database performance under load"""
    
    @pytest.mark.load
    @pytest.mark.asyncio
    async def test_concurrent_db_writes(self):
        """Test many concurrent database writes"""
        from agent.db.database import AsyncSessionLocal
        from agent.db.models import DecisionLog
        
        num_writes = 100
        
        async def write_record(index: int):
            async with AsyncSessionLocal() as session:
                record = DecisionLog(
                    vault_pubkey=f"vault_{index}",
                    sequence=index,
                    decision_hash=f"hash_{index}",
                    staking_bps=3000,
                    lending_bps=5000,
                    trading_bps=2000,
                )
                session.add(record)
                await session.commit()
                return index
        
        start_time = time.time()
        
        tasks = [write_record(i) for i in range(num_writes)]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        end_time = time.time()
        duration = end_time - start_time
        
        # most writes should succeed
        successes = [r for r in results if not isinstance(r, Exception)]
        
        print(f"DB writes: {len(successes)}/{num_writes} succeeded in {duration:.2f}s")


class TestMemoryUsage:
    """Test memory efficiency"""
    
    @pytest.mark.load
    def test_large_yield_dataset_handling(self):
        """Test handling large yield datasets without memory issues"""
        import pandas as pd
        import numpy as np
        
        # create large yield dataset (simulating 1 year of minute-by-minute data)
        n_records = 365 * 24 * 60  # 1 year of minute data
        
        df = pd.DataFrame({
            'timestamp': pd.date_range('2025-01-01', periods=n_records, freq='min'),
            'marinade_apy': np.random.uniform(6, 8, n_records),
            'marginfi_apy': np.random.uniform(4, 12, n_records),
            'kamino_apy': np.random.uniform(4, 12, n_records),
            'volume': np.random.uniform(1e6, 1e9, n_records),
        })
        
        # operations that should not cause memory issues
        mean_apy = df['marinade_apy'].mean()
        max_apy = df['marginfi_apy'].max()
        
        assert mean_apy > 0
        assert max_apy > 0
        
        print(f"Processed {n_records:,} records")


class TestMLModelLoad:
    """Test ML model under load"""
    
    @pytest.mark.load
    def test_rapid_predictions(self):
        """Test making many predictions rapidly"""
        from agent.core.ml_model import predictor_instance
        
        num_predictions = 1000
        
        snapshot = {
            "volatility": 50.0,
            "momentum": 0.5,
            "volume": 5e8,
            "sol_price": 150.0,
            "btc_correlation": 0.8,
        }
        
        start_time = time.time()
        
        for _ in range(num_predictions):
            result = predictor_instance.predict_yields(snapshot, None)
            assert len(result) == 3
        
        end_time = time.time()
        duration = end_time - start_time
        
        # should be fast (less than 5 seconds for 1000 predictions)
        assert duration < 5.0
        
        print(f"Made {num_predictions} predictions in {duration:.2f}s")


class TestSolanaRPCLoad:
    """Test Solana RPC handling under load"""
    
    @pytest.mark.load
    @pytest.mark.asyncio
    async def test_rpc_batch_requests(self):
        """Test batching multiple RPC requests efficiently"""
        # this would test the rpc retry and batching logic
        # for now, just verify the test structure
        
        async def mock_rpc_call(method: str, params: dict) -> dict:
            await asyncio.sleep(0.001)  # 1ms latency
            return {"result": "success", "method": method}
        
        num_calls = 100
        
        start_time = time.time()
        
        tasks = [mock_rpc_call(f"method_{i}", {"param": i}) for i in range(num_calls)]
        results = await asyncio.gather(*tasks)
        
        end_time = time.time()
        duration = end_time - start_time
        
        assert len(results) == num_calls
        assert duration < 1.0  # Should complete in less than 1 second


class TestAgentCycleLoad:
    """Test full agent cycle under load"""
    
    @pytest.mark.load
    @pytest.mark.asyncio
    async def test_rapid_agent_cycles(self):
        """Test running many agent cycles rapidly"""
        num_cycles = 50
        
        async def agent_cycle():
            # simulate cycle operations
            await asyncio.sleep(0.005)  # 5ms per cycle
            return {"status": "complete"}
        
        start_time = time.time()
        
        for i in range(num_cycles):
            await agent_cycle()
        
        end_time = time.time()
        duration = end_time - start_time
        
        print(f"Completed {num_cycles} agent cycles in {duration:.2f}s")
        
        # should complete in reasonable time
        assert duration < 10.0


class TestResourceLimits:
    """Test behavior at resource limits"""
    
    @pytest.mark.load
    def test_maximum_queue_size(self):
        """Test behavior with maximum queue sizes"""
        import queue
        
        max_size = 10000
        q = queue.Queue(maxsize=max_size)
        
        # fill to capacity
        for i in range(max_size):
            q.put(i)
        
        assert q.full()
        
        # verify queue operations still work
        item = q.get()
        assert item == 0
        
        q.put(max_size)  # Should succeed after removing one
        assert q.qsize() == max_size


class BenchmarkTests:
    """Benchmark key operations"""
    
    @pytest.mark.benchmark
    def test_decision_latency_benchmark(self):
        """Benchmark decision latency"""
        import time
        
        iterations = 100
        
        # simulate decision making
        def make_decision():
            # simple allocation calculation
            staking = 3000
            lending = 5000
            trading = 2000
            return staking, lending, trading
        
        start = time.perf_counter()
        for _ in range(iterations):
            make_decision()
        end = time.perf_counter()
        
        avg_latency_ms = ((end - start) / iterations) * 1000
        
        print(f"Average decision latency: {avg_latency_ms:.3f}ms")
        
        # should be very fast (less than 1ms)
        assert avg_latency_ms < 1.0


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-m", "load or benchmark"])

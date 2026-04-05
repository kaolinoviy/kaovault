"""
Prometheus metrics — extracted into a standalone module to avoid circular imports
between agent.main and agent.core.agent_loop.
"""
from prometheus_client import Counter, Gauge, Histogram

DECISIONS_TOTAL = Counter(
    "kaovault_decisions_total",
    "Total AI decisions made",
    ["status"],
)
CYCLE_DURATION = Histogram(
    "kaovault_cycle_duration_seconds",
    "Time spent per decision cycle",
    buckets=[1, 5, 15, 30, 60, 120],
)
ACTIVE_VAULTS = Gauge(
    "kaovault_active_vaults",
    "Number of active vaults being managed",
)
TX_ERRORS = Counter(
    "kaovault_tx_errors_total",
    "Transaction errors by stage",
    ["stage"],
)

"""
Protocol integration modules for real DeFi CPI execution.
Each module builds the correct instruction data and account lists
for forwarding through the kaovault execute_cpi instruction.
"""
from agent.core.protocols.marinade import MarinadeProtocol
from agent.core.protocols.jupiter import JupiterProtocol
from agent.core.protocols.marginfi import MarginfiProtocol

__all__ = ["MarinadeProtocol", "JupiterProtocol", "MarginfiProtocol"]

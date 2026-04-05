"""
Shared types for protocol CPI instruction builders.
"""
from dataclasses import dataclass

from solders.pubkey import Pubkey


@dataclass
class CpiInstruction:
    """Instruction data + accounts for execute_cpi forwarding."""
    program_id: Pubkey
    data: bytes
    accounts: list[tuple[Pubkey, bool, bool]]  # (pubkey, is_signer, is_writable)

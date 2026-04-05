"""
Marinade Finance liquid staking integration.
Builds instruction data for deposit (SOL → mSOL) and unstake operations
that are forwarded through the kaovault execute_cpi instruction.

Marinade program: MarBmsSgKXdrN1egZf5sqe1TMai9K1rChYNDJgjq7aD
Docs: https://docs.marinade.finance/developers/contract-architecture
"""
import struct
from typing import Optional

import structlog
from solders.pubkey import Pubkey
from solders.system_program import ID as SYS_PROGRAM_ID

from agent.core.protocols.types import CpiInstruction

log = structlog.get_logger()

MARINADE_PROGRAM_ID = Pubkey.from_string("MarBmsSgKXdrN1egZf5sqe1TMai9K1rChYNDJgjq7aD")

# ── Mainnet state accounts (canonical Marinade deployment) ────────
_MAINNET_MARINADE_STATE = Pubkey.from_string("8szGkuLTAux9XMgZ2vtY39jVSowEcpBfFfD8hXSEqdGC")
_MAINNET_MSOL_MINT = Pubkey.from_string("mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So")
_MAINNET_MSOL_MINT_AUTH = Pubkey.from_string("3JLPCS1qM2zRw3Dp6V4hZnYHd4toMNPkNesXdX9tg6KM")
_MAINNET_RESERVE = Pubkey.from_string("Du3Ysj1wKbxPKkuPEJvzAq13hYFkLnvqcY5FCrPwVVT7")
_MAINNET_SOL_LEG = Pubkey.from_string("UefNb6z6EoqFn8FWBrAMPtqtZzac1GTQVM8BxRTiwe4")
_MAINNET_MSOL_LEG = Pubkey.from_string("7GgPYjS5Dza89wV6FpZ23kUJRG5vbQ1GM25ezspYFSoE")
_MAINNET_MSOL_LEG_AUTH = Pubkey.from_string("EyaSjUtSgo9aRD1f26LQYmcBN4dWbscsTh6MU5PLAXLJ")

# ── Devnet state accounts (Marinade devnet deployment) ────────────
# Marinade does NOT have a standard devnet deployment.
# On devnet we use the same program ID but the state accounts differ.
# If Marinade devnet is available, set these via env vars; otherwise we
# fall back to mainnet addresses (CPI will fail gracefully on devnet).
_DEVNET_MARINADE_STATE = _MAINNET_MARINADE_STATE
_DEVNET_MSOL_MINT = _MAINNET_MSOL_MINT
_DEVNET_MSOL_MINT_AUTH = _MAINNET_MSOL_MINT_AUTH
_DEVNET_RESERVE = _MAINNET_RESERVE
_DEVNET_SOL_LEG = _MAINNET_SOL_LEG
_DEVNET_MSOL_LEG = _MAINNET_MSOL_LEG
_DEVNET_MSOL_LEG_AUTH = _MAINNET_MSOL_LEG_AUTH


def _get_network() -> str:
    """Read network from config (avoids circular import at module level)."""
    try:
        from agent.config import settings
        return settings.SOLANA_NETWORK
    except Exception:
        return "devnet"


def _is_mainnet() -> bool:
    return _get_network() == "mainnet-beta"


# Dynamic state accessors — return correct addresses for current network
MSOL_MINT = _MAINNET_MSOL_MINT                 # mint is the same on all networks
MARINADE_STATE = property(lambda _: _MAINNET_MARINADE_STATE if _is_mainnet() else _DEVNET_MARINADE_STATE)

# For direct use in build_deposit_ix we expose module-level functions
def get_marinade_state() -> Pubkey:
    return _MAINNET_MARINADE_STATE if _is_mainnet() else _DEVNET_MARINADE_STATE

def get_msol_mint_authority() -> Pubkey:
    return _MAINNET_MSOL_MINT_AUTH if _is_mainnet() else _DEVNET_MSOL_MINT_AUTH

def get_reserve() -> Pubkey:
    return _MAINNET_RESERVE if _is_mainnet() else _DEVNET_RESERVE

def get_sol_leg() -> Pubkey:
    return _MAINNET_SOL_LEG if _is_mainnet() else _DEVNET_SOL_LEG

def get_msol_leg() -> Pubkey:
    return _MAINNET_MSOL_LEG if _is_mainnet() else _DEVNET_MSOL_LEG

def get_msol_leg_auth() -> Pubkey:
    return _MAINNET_MSOL_LEG_AUTH if _is_mainnet() else _DEVNET_MSOL_LEG_AUTH


# SPL Token program
TOKEN_PROGRAM_ID = Pubkey.from_string("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA")
ASSOCIATED_TOKEN_PROGRAM_ID = Pubkey.from_string("ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL")


def get_associated_token_address(owner: Pubkey, mint: Pubkey) -> Pubkey:
    """Derive the Associated Token Account address for a given owner and mint."""
    seeds = [bytes(owner), bytes(TOKEN_PROGRAM_ID), bytes(mint)]
    ata, _ = Pubkey.find_program_address(seeds, ASSOCIATED_TOKEN_PROGRAM_ID)
    return ata


class MarinadeProtocol:
    """
    Builds CPI instructions for Marinade liquid staking.

    Supported operations:
    - deposit: SOL → mSOL (liquid staking)
    - order_unstake: mSOL → unstake ticket (delayed unstake)
    """

    # Marinade instruction discriminators (Anchor-style sha256("global:<name>")[0..8])
    # Pre-computed for the Marinade program instructions.
    # Deposit discriminator: sha256("global:deposit")[0..8]
    DEPOSIT_DISCRIMINATOR = bytes([242, 35, 198, 137, 82, 225, 242, 182])
    # OrderUnstake discriminator
    ORDER_UNSTAKE_DISCRIMINATOR = bytes([97, 167, 144, 107, 117, 190, 128, 36])

    @staticmethod
    def build_deposit_ix(
        vault_pda: Pubkey,
        amount_lamports: int,
    ) -> CpiInstruction:
        """
        Build a Marinade Deposit instruction.
        The vault PDA deposits SOL and receives mSOL.

        Marinade Deposit accounts (from IDL):
        0. state (marinade state account)
        1. msol_mint (mSOL mint)
        2. liq_pool_sol_leg_pda
        3. liq_pool_msol_leg
        4. liq_pool_msol_leg_authority
        5. reserve_pda
        6. transfer_from (the SOL source = vault PDA)
        7. mint_to (mSOL destination = vault's mSOL ATA)
        8. msol_mint_authority
        9. system_program
        10. token_program
        """
        vault_msol_ata = get_associated_token_address(vault_pda, MSOL_MINT)

        # Instruction data: discriminator + amount (u64 LE)
        data = MarinadeProtocol.DEPOSIT_DISCRIMINATOR + struct.pack("<Q", amount_lamports)

        accounts = [
            (get_marinade_state(), False, True),       # state
            (MSOL_MINT, False, True),                  # msol_mint
            (get_sol_leg(), False, True),               # liq_pool_sol_leg_pda
            (get_msol_leg(), False, True),              # liq_pool_msol_leg
            (get_msol_leg_auth(), False, False),        # liq_pool_msol_leg_authority
            (get_reserve(), False, True),               # reserve_pda
            (vault_pda, True, True),                   # transfer_from (signer = vault PDA via CPI)
            (vault_msol_ata, False, True),             # mint_to (vault's mSOL ATA)
            (get_msol_mint_authority(), False, False),  # msol_mint_authority
            (SYS_PROGRAM_ID, False, False),            # system_program
            (TOKEN_PROGRAM_ID, False, False),          # token_program
        ]

        log.info(
            "marinade.deposit.built",
            vault=str(vault_pda),
            amount_lamports=amount_lamports,
            msol_ata=str(vault_msol_ata),
        )

        return CpiInstruction(
            program_id=MARINADE_PROGRAM_ID,
            data=data,
            accounts=accounts,
        )

    @staticmethod
    def build_create_msol_ata_ix(vault_pda: Pubkey, payer: Pubkey) -> CpiInstruction:
        """
        Build a CreateAssociatedTokenAccount instruction for the vault's mSOL ATA.
        This must be called before the first deposit if the ATA doesn't exist.
        The payer (agent) pays for the ATA rent.
        """
        vault_msol_ata = get_associated_token_address(vault_pda, MSOL_MINT)

        # ATA program create instruction: no explicit data needed,
        # just the accounts in the correct order.
        # CreateAssociatedTokenAccount has no instruction data (empty).
        data = b""

        accounts = [
            (payer, True, True),                         # funding_address (signer)
            (vault_msol_ata, False, True),               # associated_token_address
            (vault_pda, False, False),                   # wallet_address (owner of the ATA)
            (MSOL_MINT, False, False),                   # token_mint
            (SYS_PROGRAM_ID, False, False),              # system_program
            (TOKEN_PROGRAM_ID, False, False),            # token_program
        ]

        return CpiInstruction(
            program_id=ASSOCIATED_TOKEN_PROGRAM_ID,
            data=data,
            accounts=accounts,
        )

    @staticmethod
    def estimate_msol_received(sol_amount_lamports: int, msol_price: float) -> int:
        """Estimate mSOL lamports received for a given SOL deposit."""
        if msol_price <= 0:
            return 0
        return int(sol_amount_lamports / msol_price)

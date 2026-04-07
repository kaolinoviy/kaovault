"""
Kamino Lend protocol integration.
Builds instruction data for deposit (lend) and withdraw operations
that are forwarded through the kaovault execute_cpi instruction.

Kamino Lend program: KLend2g3cP87zes8Gm2bRjtjNk84CBhMkXKp9eU1vLX
Docs: https://docs.kamino.finance/
"""
import struct
from typing import Optional

import structlog
from solders.pubkey import Pubkey
from solders.system_program import ID as SYS_PROGRAM_ID

from agent.core.protocols.types import CpiInstruction

log = structlog.get_logger()

KAMINO_LEND_PROGRAM_ID = Pubkey.from_string("KLend2g3cP87zes8Gm2bRjtjNk84CBhMkXKp9eU1vLX")

# ── Mainnet Kamino Lend accounts ──────────────────────────────────
# Kamino Lend main market (SOL lending)
_MAINNET_LENDING_MARKET = Pubkey.from_string("7u3HeHxYDLhnCoErrtycNokbQYbWGzLs6JSDqGAv5PfF")
_MAINNET_SOL_RESERVE = Pubkey.from_string("d4A2prbA2nCUQkWDkfP8hyg3D3GFXmUsbcESRBTnaY1")

# ── Devnet Kamino Lend accounts ───────────────────────────────────
# Kamino does NOT have an official devnet deployment.
# Fall back to mainnet addresses (CPI will fail gracefully on devnet).
_DEVNET_LENDING_MARKET = _MAINNET_LENDING_MARKET
_DEVNET_SOL_RESERVE = _MAINNET_SOL_RESERVE

# Token programs
TOKEN_PROGRAM_ID = Pubkey.from_string("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA")
ASSOCIATED_TOKEN_PROGRAM_ID = Pubkey.from_string("ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL")

# Wrapped SOL mint
WSOL_MINT = Pubkey.from_string("So11111111111111111111111111111111111111112")


def _get_network() -> str:
    try:
        from agent.config import settings
        return settings.SOLANA_NETWORK
    except Exception:
        return "devnet"


def _is_mainnet() -> bool:
    return _get_network() == "mainnet-beta"


def get_lending_market() -> Pubkey:
    return _MAINNET_LENDING_MARKET if _is_mainnet() else _DEVNET_LENDING_MARKET


def get_sol_reserve() -> Pubkey:
    return _MAINNET_SOL_RESERVE if _is_mainnet() else _DEVNET_SOL_RESERVE


def get_associated_token_address(owner: Pubkey, mint: Pubkey) -> Pubkey:
    """Derive the Associated Token Account address for a given owner and mint."""
    seeds = [bytes(owner), bytes(TOKEN_PROGRAM_ID), bytes(mint)]
    ata, _ = Pubkey.find_program_address(seeds, ASSOCIATED_TOKEN_PROGRAM_ID)
    return ata


class KaminoProtocol:
    """
    Builds CPI instructions for Kamino Lend.

    Supported operations:
    - deposit: Lend SOL to Kamino reserve (earn interest)
    - withdraw: Withdraw lent SOL from Kamino reserve
    """

    # Kamino Lend instruction discriminators (Anchor-style sha256("global:<name>")[0..8])
    # deposit_reserve_liquidity
    DEPOSIT_DISCRIMINATOR = bytes([169, 186, 140, 55, 30, 147, 230, 181])
    # withdraw_reserve_liquidity (redeem)
    WITHDRAW_DISCRIMINATOR = bytes([181, 78, 9, 196, 113, 18, 248, 170])

    @staticmethod
    def build_deposit_ix(
        vault_pda: Pubkey,
        amount_lamports: int,
    ) -> CpiInstruction:
        """
        Build a Kamino Lend deposit instruction.
        The vault PDA deposits SOL into the Kamino SOL reserve.

        Accounts (Kamino deposit_reserve_liquidity):
        0. owner (signer = vault PDA)
        1. lending_market
        2. reserve (SOL reserve)
        3. reserve_liquidity_supply (reserve's token vault — PDA)
        4. reserve_collateral_mint (kToken mint — PDA)
        5. user_source_liquidity (vault's wSOL ATA)
        6. user_destination_collateral (vault's kToken ATA)
        7. token_program
        """
        reserve = get_sol_reserve()
        lending_market = get_lending_market()

        # Derive reserve PDAs
        reserve_liquidity_supply, _ = Pubkey.find_program_address(
            [b"reserve_liq_supply", bytes(lending_market), bytes(reserve)],
            KAMINO_LEND_PROGRAM_ID,
        )
        reserve_collateral_mint, _ = Pubkey.find_program_address(
            [b"reserve_coll_mint", bytes(lending_market), bytes(reserve)],
            KAMINO_LEND_PROGRAM_ID,
        )

        vault_wsol_ata = get_associated_token_address(vault_pda, WSOL_MINT)
        vault_collateral_ata = get_associated_token_address(vault_pda, reserve_collateral_mint)

        # Instruction data: discriminator + amount (u64 LE)
        data = KaminoProtocol.DEPOSIT_DISCRIMINATOR + struct.pack("<Q", amount_lamports)

        accounts = [
            (vault_pda, True, True),                    # owner / signer
            (lending_market, False, False),              # lending_market
            (reserve, False, True),                      # reserve
            (reserve_liquidity_supply, False, True),     # reserve_liquidity_supply
            (reserve_collateral_mint, False, True),      # reserve_collateral_mint
            (vault_wsol_ata, False, True),               # user_source_liquidity
            (vault_collateral_ata, False, True),         # user_destination_collateral
            (TOKEN_PROGRAM_ID, False, False),            # token_program
        ]

        log.info(
            "kamino.deposit.built",
            vault=str(vault_pda),
            amount_lamports=amount_lamports,
            reserve=str(reserve),
        )

        return CpiInstruction(
            program_id=KAMINO_LEND_PROGRAM_ID,
            data=data,
            accounts=accounts,
        )

    @staticmethod
    def build_withdraw_ix(
        vault_pda: Pubkey,
        amount_lamports: int,
    ) -> CpiInstruction:
        """
        Build a Kamino Lend withdraw instruction.
        The vault PDA redeems kTokens for SOL from the Kamino reserve.

        Accounts (Kamino withdraw/redeem):
        0. owner (signer = vault PDA)
        1. lending_market
        2. reserve
        3. reserve_liquidity_supply
        4. reserve_collateral_mint
        5. user_source_collateral (vault's kToken ATA)
        6. user_destination_liquidity (vault's wSOL ATA)
        7. reserve_liquidity_fee_receiver
        8. token_program
        """
        reserve = get_sol_reserve()
        lending_market = get_lending_market()

        reserve_liquidity_supply, _ = Pubkey.find_program_address(
            [b"reserve_liq_supply", bytes(lending_market), bytes(reserve)],
            KAMINO_LEND_PROGRAM_ID,
        )
        reserve_collateral_mint, _ = Pubkey.find_program_address(
            [b"reserve_coll_mint", bytes(lending_market), bytes(reserve)],
            KAMINO_LEND_PROGRAM_ID,
        )
        reserve_fee_receiver, _ = Pubkey.find_program_address(
            [b"fee_receiver", bytes(lending_market), bytes(reserve)],
            KAMINO_LEND_PROGRAM_ID,
        )

        vault_wsol_ata = get_associated_token_address(vault_pda, WSOL_MINT)
        vault_collateral_ata = get_associated_token_address(vault_pda, reserve_collateral_mint)

        data = KaminoProtocol.WITHDRAW_DISCRIMINATOR + struct.pack("<Q", amount_lamports)

        accounts = [
            (vault_pda, True, True),                    # owner / signer
            (lending_market, False, False),              # lending_market
            (reserve, False, True),                      # reserve
            (reserve_liquidity_supply, False, True),     # reserve_liquidity_supply
            (reserve_collateral_mint, False, True),      # reserve_collateral_mint
            (vault_collateral_ata, False, True),         # user_source_collateral
            (vault_wsol_ata, False, True),               # user_destination_liquidity
            (reserve_fee_receiver, False, True),         # reserve_liquidity_fee_receiver
            (TOKEN_PROGRAM_ID, False, False),            # token_program
        ]

        log.info(
            "kamino.withdraw.built",
            vault=str(vault_pda),
            amount_lamports=amount_lamports,
        )

        return CpiInstruction(
            program_id=KAMINO_LEND_PROGRAM_ID,
            data=data,
            accounts=accounts,
        )

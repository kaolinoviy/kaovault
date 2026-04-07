"""
marginfi v2 lending protocol integration.
Builds instruction data for deposit (lend) and withdraw operations
that are forwarded through the kaovault execute_cpi instruction.

marginfi program: MFv2hWf31Z9kbCa1snEPYctwafyhdKBPbZR5RGLP7aS
Docs: https://docs.marginfi.com/
"""
import struct
from typing import Optional

import httpx
import structlog
from solders.pubkey import Pubkey
from solders.system_program import ID as SYS_PROGRAM_ID

from agent.core.protocols.types import CpiInstruction

log = structlog.get_logger()

MARGINFI_PROGRAM_ID = Pubkey.from_string("MFv2hWf31Z9kbCa1snEPYctwafyhdKBPbZR5RGLP7aS")

# ── Mainnet marginfi accounts ─────────────────────────────────────
_MAINNET_GROUP = Pubkey.from_string("4qp6Fx6tnZkY5Wropq9wUYgtFxXKwE6viZxFHg3rdAG8")
_MAINNET_SOL_BANK = Pubkey.from_string("CCKtUs6Cgwo4aaQUmBPmyoApH2gUDErxNZCAoD2sYNst")

# ── Devnet marginfi accounts ──────────────────────────────────────
# marginfi does NOT have an official devnet deployment.
# Fall back to mainnet addresses (CPI will fail gracefully on devnet).
_DEVNET_GROUP = _MAINNET_GROUP
_DEVNET_SOL_BANK = _MAINNET_SOL_BANK


def _get_network() -> str:
    try:
        from agent.config import settings
        return settings.SOLANA_NETWORK
    except Exception:
        return "devnet"


def _is_mainnet() -> bool:
    return _get_network() == "mainnet-beta"


def get_marginfi_group() -> Pubkey:
    return _MAINNET_GROUP if _is_mainnet() else _DEVNET_GROUP


def get_sol_bank() -> Pubkey:
    return _MAINNET_SOL_BANK if _is_mainnet() else _DEVNET_SOL_BANK


# Keep module-level aliases for backwards compatibility
MARGINFI_GROUP = _MAINNET_GROUP
MARGINFI_SOL_BANK = _MAINNET_SOL_BANK

# Token programs
TOKEN_PROGRAM_ID = Pubkey.from_string("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA")
ASSOCIATED_TOKEN_PROGRAM_ID = Pubkey.from_string("ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL")

# Wrapped SOL mint
WSOL_MINT = Pubkey.from_string("So11111111111111111111111111111111111111112")


def get_associated_token_address(owner: Pubkey, mint: Pubkey) -> Pubkey:
    """Derive ATA address."""
    seeds = [bytes(owner), bytes(TOKEN_PROGRAM_ID), bytes(mint)]
    ata, _ = Pubkey.find_program_address(seeds, ASSOCIATED_TOKEN_PROGRAM_ID)
    return ata


def find_marginfi_account_pda(authority: Pubkey, group: Pubkey) -> Pubkey:
    """
    Derive the marginfi account PDA for a given authority (vault PDA).
    marginfi accounts are PDAs seeded with the group and authority.
    """
    seeds = [bytes(group), bytes(authority)]
    pda, _ = Pubkey.find_program_address(seeds, MARGINFI_PROGRAM_ID)
    return pda


class MarginfiProtocol:
    """
    Builds CPI instructions for marginfi v2 lending.

    Supported operations:
    - init_account: Create a marginfi account for the vault PDA
    - deposit: Lend tokens to a marginfi bank (earn interest)
    - withdraw: Withdraw lent tokens from a marginfi bank
    """

    # marginfi v2 instruction discriminators (Anchor sha256("global:<name>")[0..8])
    # These are pre-computed from the marginfi IDL.
    INIT_ACCOUNT_DISCRIMINATOR = bytes([18, 73, 48, 40, 228, 243, 69, 69])
    DEPOSIT_DISCRIMINATOR = bytes([242, 35, 198, 137, 82, 225, 242, 182])
    WITHDRAW_DISCRIMINATOR = bytes([183, 18, 70, 156, 148, 109, 161, 34])

    # Lending account deposit discriminator from marginfi v2:
    # sha256("global:lending_account_deposit")[0..8]
    LENDING_DEPOSIT_DISC = bytes([171, 94, 235, 103, 82, 64, 212, 140])
    # sha256("global:lending_account_withdraw")[0..8]
    LENDING_WITHDRAW_DISC = bytes([36, 72, 74, 19, 210, 210, 192, 192])
    # sha256("global:marginfi_account_initialize")[0..8]
    ACCOUNT_INIT_DISC = bytes([43, 78, 61, 255, 148, 52, 249, 154])

    @staticmethod
    def build_init_account_ix(
        vault_pda: Pubkey,
        payer: Pubkey,
    ) -> CpiInstruction:
        """
        Build a marginfi account initialization instruction.
        Must be called once before the vault PDA can deposit into marginfi.

        Accounts:
        0. marginfi_group
        1. marginfi_account (PDA derived from group + authority)
        2. authority (vault PDA — the owner of the marginfi account)
        3. payer (fee payer = agent)
        4. system_program
        """
        marginfi_account = find_marginfi_account_pda(vault_pda, MARGINFI_GROUP)

        data = MarginfiProtocol.ACCOUNT_INIT_DISC

        accounts = [
            (MARGINFI_GROUP, False, False),       # marginfi_group
            (marginfi_account, False, True),      # marginfi_account (new, writable)
            (vault_pda, True, True),              # authority (signer via CPI)
            (payer, True, True),                  # fee_payer
            (SYS_PROGRAM_ID, False, False),       # system_program
        ]

        log.info(
            "marginfi.init_account.built",
            vault=str(vault_pda),
            marginfi_account=str(marginfi_account),
        )

        return CpiInstruction(
            program_id=MARGINFI_PROGRAM_ID,
            data=data,
            accounts=accounts,
        )

    @staticmethod
    def build_deposit_ix(
        vault_pda: Pubkey,
        amount_lamports: int,
        bank: Pubkey = MARGINFI_SOL_BANK,
    ) -> CpiInstruction:
        """
        Build a marginfi lending deposit instruction.
        The vault PDA deposits SOL into the marginfi SOL bank.

        Accounts (marginfi lending_account_deposit):
        0. marginfi_group
        1. marginfi_account (vault's marginfi account PDA)
        2. signer (authority = vault PDA)
        3. bank (the lending bank, e.g. SOL bank)
        4. signer_token_account (vault's wSOL ATA)
        5. bank_liquidity_vault (bank's token vault)
        6. token_program
        """
        marginfi_account = find_marginfi_account_pda(vault_pda, MARGINFI_GROUP)
        vault_wsol_ata = get_associated_token_address(vault_pda, WSOL_MINT)

        # L-2 FIX: Derive bank liquidity vault PDA instead of using Pubkey.default() placeholder.
        # Uses the same derivation as resolve_bank_accounts().
        bank_liquidity_vault, _ = Pubkey.find_program_address(
            [b"liquidity_vault", bytes(bank)],
            MARGINFI_PROGRAM_ID,
        )

        # Instruction data: discriminator + amount (u64 LE)
        data = MarginfiProtocol.LENDING_DEPOSIT_DISC + struct.pack("<Q", amount_lamports)

        accounts = [
            (MARGINFI_GROUP, False, False),        # marginfi_group
            (marginfi_account, False, True),       # marginfi_account
            (vault_pda, True, True),               # signer (authority)
            (bank, False, True),                   # bank
            (vault_wsol_ata, False, True),         # signer_token_account
            (bank_liquidity_vault, False, True),   # bank_liquidity_vault
            (TOKEN_PROGRAM_ID, False, False),      # token_program
        ]

        log.info(
            "marginfi.deposit.built",
            vault=str(vault_pda),
            amount_lamports=amount_lamports,
            bank=str(bank),
        )

        return CpiInstruction(
            program_id=MARGINFI_PROGRAM_ID,
            data=data,
            accounts=accounts,
        )

    @staticmethod
    def build_withdraw_ix(
        vault_pda: Pubkey,
        amount_lamports: int,
        withdraw_all: bool = False,
        bank: Pubkey = MARGINFI_SOL_BANK,
    ) -> CpiInstruction:
        """
        Build a marginfi lending withdraw instruction.

        Accounts (marginfi lending_account_withdraw):
        0. marginfi_group
        1. marginfi_account
        2. signer (authority = vault PDA)
        3. bank
        4. destination_token_account (vault's wSOL ATA)
        5. bank_liquidity_vault_authority
        6. bank_liquidity_vault
        7. token_program
        """
        marginfi_account = find_marginfi_account_pda(vault_pda, MARGINFI_GROUP)
        vault_wsol_ata = get_associated_token_address(vault_pda, WSOL_MINT)

        # L-2 FIX: Derive bank liquidity vault PDAs instead of using Pubkey.default() placeholders.
        bank_liquidity_vault, _ = Pubkey.find_program_address(
            [b"liquidity_vault", bytes(bank)],
            MARGINFI_PROGRAM_ID,
        )
        bank_liquidity_vault_auth, _ = Pubkey.find_program_address(
            [b"liquidity_vault_auth", bytes(bank)],
            MARGINFI_PROGRAM_ID,
        )

        # Data: discriminator + amount (u64 LE) + withdraw_all (bool)
        data = (
            MarginfiProtocol.LENDING_WITHDRAW_DISC
            + struct.pack("<Q", amount_lamports)
            + struct.pack("<?", withdraw_all)
        )

        accounts = [
            (MARGINFI_GROUP, False, False),
            (marginfi_account, False, True),
            (vault_pda, True, True),
            (bank, False, True),
            (vault_wsol_ata, False, True),
            (bank_liquidity_vault_auth, False, False),
            (bank_liquidity_vault, False, True),
            (TOKEN_PROGRAM_ID, False, False),
        ]

        log.info(
            "marginfi.withdraw.built",
            vault=str(vault_pda),
            amount=amount_lamports,
            withdraw_all=withdraw_all,
        )

        return CpiInstruction(
            program_id=MARGINFI_PROGRAM_ID,
            data=data,
            accounts=accounts,
        )

    @staticmethod
    def build_borrow_ix(
        vault_pda: Pubkey,
        amount_lamports: int,
        bank: Pubkey = MARGINFI_SOL_BANK,
    ) -> CpiInstruction:
        """
        Build a marginfi lending borrow instruction (Yield Looping).
        """
        marginfi_account = find_marginfi_account_pda(vault_pda, MARGINFI_GROUP)
        vault_wsol_ata = get_associated_token_address(vault_pda, WSOL_MINT)

        bank_liquidity_vault, _ = Pubkey.find_program_address(
            [b"liquidity_vault", bytes(bank)],
            MARGINFI_PROGRAM_ID,
        )
        bank_liquidity_vault_auth, _ = Pubkey.find_program_address(
            [b"liquidity_vault_auth", bytes(bank)],
            MARGINFI_PROGRAM_ID,
        )

        # sha256("global:lending_account_borrow")[0..8] = [220, 117, 33, 219, 111, 161, 58, 237]
        LENDING_BORROW_DISC = bytes([220, 117, 33, 219, 111, 161, 58, 237])
        data = LENDING_BORROW_DISC + struct.pack("<Q", amount_lamports)

        accounts = [
            (MARGINFI_GROUP, False, False),
            (marginfi_account, False, True),
            (vault_pda, True, True),
            (bank, False, True),
            (vault_wsol_ata, False, True),
            (bank_liquidity_vault_auth, False, False),
            (bank_liquidity_vault, False, True),
            (TOKEN_PROGRAM_ID, False, False),
        ]

        log.info("marginfi.borrow.built", vault=str(vault_pda), amount=amount_lamports)
        return CpiInstruction(
            program_id=MARGINFI_PROGRAM_ID,
            data=data,
            accounts=accounts,
        )

    @staticmethod
    async def resolve_bank_accounts(
        rpc_client,
        bank: Pubkey = MARGINFI_SOL_BANK,
    ) -> dict:
        """
        fetch bank account data from chain to resolve liquidity vault addresses.
        reads the on-chain Bank account and extracts liquidity vault PDA addresses.
        returns dict with 'liquidity_vault' and 'liquidity_vault_authority' pubkeys.
        """
        try:
            # Bank liquidity vault is a PDA: seeds = [b"liquidity_vault", bank_key]
            vault_pda, _ = Pubkey.find_program_address(
                [b"liquidity_vault", bytes(bank)],
                MARGINFI_PROGRAM_ID,
            )
            vault_auth, _ = Pubkey.find_program_address(
                [b"liquidity_vault_auth", bytes(bank)],
                MARGINFI_PROGRAM_ID,
            )
            return {
                "liquidity_vault": vault_pda,
                "liquidity_vault_authority": vault_auth,
            }
        except Exception as e:
            log.error("marginfi.resolve.failed", error=str(e))
            return {}

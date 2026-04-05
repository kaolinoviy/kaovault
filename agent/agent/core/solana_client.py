"""
Handles all Solana interactions for the AI agent.
Uses anchorpy to call the kaovault program directly.
"""
import hashlib
import json
import struct
from pathlib import Path
from typing import Optional

import structlog
from solders.keypair import Keypair
from solders.pubkey import Pubkey
from solders.system_program import ID as SYS_PROGRAM_ID
from anchorpy import Program, Provider, Wallet, Idl
from anchorpy.provider import DEFAULT_OPTIONS
from solana.rpc.async_api import AsyncClient
from solana.rpc.commitment import Confirmed

from agent.config import settings

log = structlog.get_logger()

VAULT_SEED = b"vault_v1"
AGENT_SEED = b"agent_v1"
DECISION_SEED = b"decision_v1"


def load_keypair(path: str) -> Keypair:
    raw = json.loads(Path(path).read_text())
    return Keypair.from_bytes(bytes(raw))


def find_agent_pda(program_id: Pubkey) -> tuple[Pubkey, int]:
    return Pubkey.find_program_address([AGENT_SEED], program_id)


def find_vault_pda(owner: Pubkey, program_id: Pubkey) -> tuple[Pubkey, int]:
    return Pubkey.find_program_address([VAULT_SEED, bytes(owner)], program_id)


def find_decision_pda(vault: Pubkey, sequence: int, program_id: Pubkey) -> tuple[Pubkey, int]:
    seq_bytes = struct.pack("<Q", sequence)
    return Pubkey.find_program_address([DECISION_SEED, bytes(vault), seq_bytes], program_id)


# SPL Token program for balance queries
TOKEN_PROGRAM_ID = Pubkey.from_string("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA")
ATA_PROGRAM_ID = Pubkey.from_string("ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL")


def build_decision_hash(
    vault: str,
    staking_bps: int,
    lending_bps: int,
    trading_bps: int,
    confidence: int,
    volatility: int,
    sol_price_cents: int,
    sequence: int,
    timestamp: int,
) -> bytes:
    """SHA256 of decision parameters — published on-chain before execution."""
    payload = json.dumps({
        "vault": vault,
        "staking_bps": staking_bps,
        "lending_bps": lending_bps,
        "trading_bps": trading_bps,
        "confidence": confidence,
        "volatility": volatility,
        "sol_price_cents": sol_price_cents,
        "sequence": sequence,
        "timestamp": timestamp,
    }, sort_keys=True).encode()
    return hashlib.sha256(payload).digest()


class SolanaAgentClient:
    def __init__(self):
        self.program_id = Pubkey.from_string(settings.PROGRAM_ID)
        self.agent_keypair = load_keypair(settings.AGENT_KEYPAIR_PATH)
        helius_base = (
            "https://mainnet.helius-rpc.com"
            if settings.SOLANA_NETWORK == "mainnet-beta"
            else "https://devnet.helius-rpc.com"
        )
        self._rpc_url = (
            f"{helius_base}/?api-key={settings.HELIUS_API_KEY}"
            if settings.HELIUS_API_KEY
            else settings.RPC_URL
        )
        self._client: Optional[AsyncClient] = None
        self._program: Optional[Program] = None

    async def _get_program(self) -> Program:
        if self._program is not None:
            return self._program

        # Docker: /app/agent/idl/kaovault.json  |  Local dev: <project>/target/idl/kaovault.json
        docker_idl = Path("/app/agent/idl/kaovault.json")
        local_idl = Path(__file__).resolve().parents[3] / "target" / "idl" / "kaovault.json"
        idl_path = docker_idl if docker_idl.exists() else local_idl
        if not idl_path.exists():
            raise FileNotFoundError(
                f"IDL not found at {docker_idl} or {local_idl}. "
                "Run 'anchor build' first, or ensure IDL is copied into the Docker image."
            )

        idl = Idl.from_json(idl_path.read_text())
        self._client = AsyncClient(self._rpc_url, commitment=Confirmed)
        wallet = Wallet(self.agent_keypair)
        provider = Provider(self._client, wallet, DEFAULT_OPTIONS)
        self._program = Program(idl, self.program_id, provider)
        return self._program

    async def close(self):
        if self._client:
            await self._client.close()
        if self._program:
            await self._program.close()

    async def wait_for_confirmation(self, tx_sig: str, timeout: float = 60.0):
        """Poll RPC until transaction is confirmed or timeout, with exponential backoff to avoid rate limits."""
        import asyncio
        from solders.signature import Signature

        program = await self._get_program()
        sig = Signature.from_string(tx_sig)
        deadline = asyncio.get_event_loop().time() + timeout
        
        attempt = 0
        while asyncio.get_event_loop().time() < deadline:
            try:
                resp = await self._client.get_signature_statuses([sig])
                statuses = resp.value
                if statuses and statuses[0] is not None:
                    if statuses[0].confirmation_status is not None:
                        log.info("tx.confirmed", sig=tx_sig[:16])
                        return
                    if statuses[0].err is not None:
                        log.error("tx.failed_on_chain", sig=tx_sig[:16], err=str(statuses[0].err))
                        raise Exception(f"Transaction failed: {statuses[0].err}")
            except Exception as e:
                log.warning("tx.confirm.poll_error", error=str(e))
                
            sleep_time = min(2.0, 0.5 * (1.5 ** attempt))
            await asyncio.sleep(sleep_time)
            attempt += 1

        log.warning("tx.confirm.timeout", sig=tx_sig[:16], timeout=timeout)
        raise TimeoutError(f"Transaction {tx_sig} not confirmed in {timeout}s")

    async def get_vault_state(self, owner_pubkey: str) -> Optional[dict]:
        """Fetch vault state from chain."""
        try:
            program = await self._get_program()
            owner = Pubkey.from_string(owner_pubkey)
            vault_pda, _ = find_vault_pda(owner, self.program_id)
            state = await program.account["VaultState"].fetch(vault_pda)
            return {
                "pubkey": str(vault_pda),
                "owner": str(state.owner),
                "deposited_amount": state.deposited_amount,
                "current_value": state.current_value,
                "peak_value": state.peak_value,
                "risk_profile": str(state.risk_profile),
                "drawdown_threshold_bps": state.drawdown_threshold_bps,
                "is_active": state.is_active,
                "is_circuit_broken": state.is_circuit_broken,
                "safe_mode": state.safe_mode,
                "total_decisions": state.total_decisions,
                "staking_allocation_bps": state.staking_allocation_bps,
                "lending_allocation_bps": state.lending_allocation_bps,
                "trading_allocation_bps": state.trading_allocation_bps,
                "auto_compound": state.auto_compound,
                "performance_fee_bps": state.performance_fee_bps,
                "cumulative_yield": state.cumulative_yield,
                "first_deposit_ts": state.first_deposit_ts,
            }
        except Exception as e:
            log.warning("vault.fetch.failed", error=str(e), owner=owner_pubkey)
            return None

    async def fetch_all_active_vaults(self) -> list[dict]:
        """Fetch all vault accounts from the program."""
        try:
            program = await self._get_program()
            vaults = await program.account["VaultState"].all()
            result = []
            for v in vaults:
                if v.account.is_active and not v.account.is_circuit_broken:
                    result.append({
                        "pubkey": str(v.public_key),
                        "owner": str(v.account.owner),
                        "deposited_amount": v.account.deposited_amount,
                        "current_value": v.account.current_value,
                        "total_decisions": v.account.total_decisions,
                        "risk_profile": str(v.account.risk_profile),
                        "drawdown_threshold_bps": v.account.drawdown_threshold_bps,
                    })
            return result
        except Exception as e:
            log.error("vaults.fetch.failed", error=str(e))
            return []

    async def get_current_total_decisions(self, vault_owner: str, fallback: int = 0) -> int:
        """Fetch current total_decisions from chain for the vault PDA."""
        try:
            program = await self._get_program()
            owner = Pubkey.from_string(vault_owner)
            vault_pda, _ = find_vault_pda(owner, self.program_id)
            state = await program.account["VaultState"].fetch(vault_pda)
            return int(state.total_decisions)
        except Exception as e:
            log.warning(
                "vault.sequence.fetch_failed",
                owner=vault_owner,
                fallback=fallback,
                error=str(e),
            )
            return int(fallback)

    async def try_execute_pending_decision(self, vault_owner: str) -> Optional[tuple[int, Optional[str]]]:
        """
        If a decision record exists at the current sequence and is not executed,
        execute it first to recover from submit/execute split failures.
        """
        try:
            program = await self._get_program()
            owner = Pubkey.from_string(vault_owner)
            vault_pda, _ = find_vault_pda(owner, self.program_id)
            vault_state = await program.account["VaultState"].fetch(vault_pda)
            sequence = int(vault_state.total_decisions)
            decision_pda, _ = find_decision_pda(vault_pda, sequence, self.program_id)

            try:
                decision = await program.account["DecisionRecord"].fetch(decision_pda)
            except Exception:
                return None

            if bool(decision.executed):
                return None

            try:
                tx = await self.execute_allocation_tx(vault_owner=vault_owner, sequence=sequence)
                log.warning("decision.pending_recovered", owner=vault_owner, sequence=sequence, tx=tx)
                return sequence, tx
            except Exception as e:
                log.warning(
                    "decision.pending_still_unresolved",
                    owner=vault_owner,
                    sequence=sequence,
                    error=str(e),
                )
                return sequence, None
        except Exception as e:
            log.warning("decision.pending_recover_failed", owner=vault_owner, error=str(e))
            return None

    async def submit_decision_tx(
        self,
        vault_owner: str,
        decision_hash: bytes,
        staking_bps: int,
        lending_bps: int,
        trading_bps: int,
        confidence: int,
        volatility: int,
        sequence: int,
        dynamic_drawdown_bps: int = 0,
    ) -> str:
        """Submit decision hash on-chain. Returns tx signature."""
        program = await self._get_program()
        owner = Pubkey.from_string(vault_owner)
        vault_pda, _ = find_vault_pda(owner, self.program_id)
        agent_pda, _ = find_agent_pda(self.program_id)
        decision_pda, _ = find_decision_pda(vault_pda, sequence, self.program_id)

        pyth_sol_feed = Pubkey.from_string("J83w4HKfqxwcq3BEMMkPFSppX3gqekLyLJBexebFVkix")

        hash_list = list(decision_hash)

        tx = await program.rpc["submit_decision"](
            hash_list,
            staking_bps,
            lending_bps,
            trading_bps,
            confidence,
            volatility,
            dynamic_drawdown_bps,
            ctx={"accounts": {
                "vault_state": vault_pda,
                "agent_state": agent_pda,
                "decision_record": decision_pda,
                "pyth_sol_feed": pyth_sol_feed,
                "agent": self.agent_keypair.pubkey(),
                "system_program": SYS_PROGRAM_ID,
            }},
        )
        log.info("decision.submitted", tx=str(tx), vault=vault_owner, seq=sequence)
        return str(tx)

    async def execute_allocation_tx(
        self,
        vault_owner: str,
        sequence: int,
    ) -> str:
        """Execute the allocation after decision is confirmed on-chain."""
        program = await self._get_program()
        owner = Pubkey.from_string(vault_owner)
        vault_pda, _ = find_vault_pda(owner, self.program_id)
        agent_pda, _ = find_agent_pda(self.program_id)
        decision_pda, _ = find_decision_pda(vault_pda, sequence, self.program_id)

        tx = await program.rpc["execute_allocation"](
            ctx={"accounts": {
                "vault_state": vault_pda,
                "agent_state": agent_pda,
                "decision_record": decision_pda,
                "agent": self.agent_keypair.pubkey(),
            }},
        )
        log.info("allocation.executed", tx=str(tx), vault=vault_owner, seq=sequence)
        return str(tx)

    async def update_vault_value_tx(
        self,
        vault_owner: str,
        new_value_lamports: int,
    ) -> str:
        program = await self._get_program()
        owner = Pubkey.from_string(vault_owner)
        vault_pda, _ = find_vault_pda(owner, self.program_id)
        agent_pda, _ = find_agent_pda(self.program_id)

        tx = await program.rpc["update_vault_value"](
            new_value_lamports,
            ctx={"accounts": {
                "vault_state": vault_pda,
                "agent_state": agent_pda,
                "agent": self.agent_keypair.pubkey(),
            }},
        )
        return str(tx)

    async def distribute_yield_tx(
        self,
        vault_owner: str,
    ) -> str:
        program = await self._get_program()
        owner = Pubkey.from_string(vault_owner)
        vault_pda, _ = find_vault_pda(owner, self.program_id)
        agent_pda, _ = find_agent_pda(self.program_id)

        tx = await program.rpc["distribute_yield"](
            ctx={"accounts": {
                "vault_state": vault_pda,
                "owner": owner,
                "agent_state": agent_pda,
                "agent": self.agent_keypair.pubkey(),
            }},
        )
        log.info("yield.distributed", tx=str(tx), vault_owner=vault_owner)
        return str(tx)

    async def compound_yield_tx(
        self,
        vault_owner: str,
    ) -> str:
        """Call compound_yield on-chain — agent-callable auto-compound."""
        program = await self._get_program()
        owner = Pubkey.from_string(vault_owner)
        vault_pda, _ = find_vault_pda(owner, self.program_id)
        agent_pda, _ = find_agent_pda(self.program_id)

        # Derive treasury PDA
        TREASURY_SEED = b"treasury_v1"
        treasury_pda, _ = Pubkey.find_program_address([TREASURY_SEED], self.program_id)

        tx = await program.rpc["compound_yield"](
            ctx={"accounts": {
                "vault_state": vault_pda,
                "treasury_state": treasury_pda,
                "agent_state": agent_pda,
                "agent": self.agent_keypair.pubkey(),
                "system_program": SYS_PROGRAM_ID,
            }},
        )
        log.info("yield.compounded", tx=str(tx), vault_owner=vault_owner)
        return str(tx)

    async def execute_cpi_tx(
        self,
        vault_owner: str,
        target_program_id: Pubkey,
        instruction_data: bytes,
        remaining_accounts: list[tuple[Pubkey, bool, bool]],
        decision_sequence: int,
    ) -> str:
        """
        Execute a real DeFi CPI through the kaovault contract.
        Forwards an instruction to a whitelisted protocol (Jupiter, Marinade, marginfi, Kamino).

        Args:
            vault_owner: Owner pubkey string
            target_program_id: The DeFi protocol program to call
            instruction_data: Serialized instruction data for the target program
            remaining_accounts: List of (pubkey, is_signer, is_writable) tuples
                               for the target program's accounts
            decision_sequence: Sequence number of the latest executed decision
        Returns:
            Transaction signature string
        """
        from solana.rpc.types import TxOpts
        from solders.instruction import AccountMeta, Instruction
        from solders.transaction import Transaction
        from solders.message import Message

        program = await self._get_program()
        owner = Pubkey.from_string(vault_owner)
        vault_pda, _ = find_vault_pda(owner, self.program_id)
        agent_pda, _ = find_agent_pda(self.program_id)
        decision_pda, _ = find_decision_pda(vault_pda, decision_sequence, self.program_id)

        # Build remaining account metas for CPI
        account_metas = []
        for pubkey, is_signer, is_writable in remaining_accounts:
            if is_writable:
                account_metas.append(AccountMeta(pubkey, is_signer=is_signer, is_writable=True))
            else:
                account_metas.append(AccountMeta(pubkey, is_signer=is_signer, is_writable=False))

        tx = await program.rpc["execute_cpi"](
            instruction_data,
            ctx={
                "accounts": {
                    "vault_state": vault_pda,
                    "owner": owner,
                    "agent_state": agent_pda,
                    "decision_record": decision_pda,
                    "agent": self.agent_keypair.pubkey(),
                    "target_program": target_program_id,
                },
                "remaining_accounts": account_metas,
            },
        )

        log.info(
            "cpi.executed",
            tx=str(tx),
            vault_owner=vault_owner,
            target=str(target_program_id)[:16],
            decision_seq=decision_sequence,
        )
        return str(tx)

    async def check_account_exists(self, pubkey: Pubkey) -> bool:
        """Check if an account exists on chain (non-zero lamports)."""
        try:
            program = await self._get_program()
            resp = await self._client.get_account_info(pubkey)
            return resp.value is not None
        except Exception:
            return False

    async def execute_marinade_stake(
        self,
        vault_owner: str,
        amount_lamports: int,
        decision_sequence: int,
    ) -> Optional[str]:
        """
        Execute Marinade liquid staking: deposit SOL → receive mSOL.
        Builds the instruction via MarinadeProtocol and forwards through execute_cpi.
        """
        from agent.core.protocols.marinade import MarinadeProtocol, MARINADE_PROGRAM_ID, get_associated_token_address, MSOL_MINT

        owner = Pubkey.from_string(vault_owner)
        vault_pda, _ = find_vault_pda(owner, self.program_id)

        # Ensure vault's mSOL ATA exists
        msol_ata = get_associated_token_address(vault_pda, MSOL_MINT)
        if not await self.check_account_exists(msol_ata):
            log.info("marinade.creating_ata", vault=str(vault_pda), ata=str(msol_ata))
            await self._create_ata_if_needed(vault_pda, MSOL_MINT)

        # Build Marinade deposit instruction
        cpi_ix = MarinadeProtocol.build_deposit_ix(vault_pda, amount_lamports)

        try:
            sig = await self.execute_cpi_tx(
                vault_owner=vault_owner,
                target_program_id=cpi_ix.program_id,
                instruction_data=cpi_ix.data,
                remaining_accounts=cpi_ix.accounts,
                decision_sequence=decision_sequence,
            )
            log.info("marinade.stake.success", tx=sig, amount=amount_lamports)
            return sig
        except Exception as e:
            log.error("marinade.stake.failed", error=str(e), amount=amount_lamports)
            return None

    async def execute_jupiter_swap(
        self,
        vault_owner: str,
        input_mint: str,
        output_mint: str,
        amount: int,
        decision_sequence: int,
        slippage_bps: int = 50,
    ) -> Optional[str]:
        """
        Execute a Jupiter swap for the vault.
        Gets a quote, validates price impact, then executes via CPI.
        """
        from agent.core.protocols.jupiter import JupiterProtocol, JUPITER_PROGRAM_ID

        owner = Pubkey.from_string(vault_owner)
        vault_pda, _ = find_vault_pda(owner, self.program_id)

        jupiter = JupiterProtocol()
        try:
            # Get quote
            quote = await jupiter.get_quote(input_mint, output_mint, amount, slippage_bps)
            if not quote:
                log.warning("jupiter.swap.no_quote")
                return None

            # Validate price impact
            if not JupiterProtocol.validate_price_impact(
                quote,
                max_impact_pct=settings.MAX_PRICE_IMPACT_PCT,
            ):
                return None

            # Get swap instructions
            swap_ixs = await jupiter.get_swap_instructions(quote, str(vault_pda))
            if not swap_ixs:
                log.warning("jupiter.swap.no_instructions")
                return None

            # Execute each instruction via CPI
            last_sig = None
            for ix in swap_ixs:
                if ix.program_id == JUPITER_PROGRAM_ID:
                    sig = await self.execute_cpi_tx(
                        vault_owner=vault_owner,
                        target_program_id=ix.program_id,
                        instruction_data=ix.data,
                        remaining_accounts=ix.accounts,
                        decision_sequence=decision_sequence,
                    )
                    last_sig = sig

            log.info("jupiter.swap.success", tx=last_sig)
            return last_sig
        except Exception as e:
            log.error("jupiter.swap.failed", error=str(e))
            return None
        finally:
            await jupiter.close()

    async def execute_marginfi_deposit(
        self,
        vault_owner: str,
        amount_lamports: int,
        decision_sequence: int,
    ) -> Optional[str]:
        """
        Execute marginfi lending deposit: lend SOL to earn interest.
        """
        from agent.core.protocols.marginfi import MarginfiProtocol, MARGINFI_PROGRAM_ID

        owner = Pubkey.from_string(vault_owner)
        vault_pda, _ = find_vault_pda(owner, self.program_id)

        # Resolve bank accounts from chain
        bank_accounts = await MarginfiProtocol.resolve_bank_accounts(self._client)
        if not bank_accounts:
            log.warning("marginfi.deposit.no_bank_accounts")
            return None

        # Build deposit instruction
        cpi_ix = MarginfiProtocol.build_deposit_ix(vault_pda, amount_lamports)

        # Patch resolved bank vault addresses into the accounts list
        patched_accounts = []
        for pubkey, is_signer, is_writable in cpi_ix.accounts:
            if pubkey == Pubkey.default():
                # Replace placeholder with resolved address
                if "liquidity_vault" in bank_accounts:
                    patched_accounts.append((bank_accounts["liquidity_vault"], is_signer, is_writable))
                else:
                    patched_accounts.append((pubkey, is_signer, is_writable))
            else:
                patched_accounts.append((pubkey, is_signer, is_writable))

        try:
            sig = await self.execute_cpi_tx(
                vault_owner=vault_owner,
                target_program_id=cpi_ix.program_id,
                instruction_data=cpi_ix.data,
                remaining_accounts=patched_accounts,
                decision_sequence=decision_sequence,
            )
            log.info("marginfi.deposit.success", tx=sig, amount=amount_lamports)
            return sig
        except Exception as e:
            log.error("marginfi.deposit.failed", error=str(e), amount=amount_lamports)
            return None

    async def execute_marginfi_withdraw(
        self,
        vault_owner: str,
        amount_lamports: int,
        decision_sequence: int,
        withdraw_all: bool = False,
    ) -> Optional[str]:
        """
        Execute marginfi lending withdrawal: withdraw SOL from lending position.
        Used during rebalancing when reducing lending allocation.
        """
        from agent.core.protocols.marginfi import MarginfiProtocol, MARGINFI_PROGRAM_ID

        owner = Pubkey.from_string(vault_owner)
        vault_pda, _ = find_vault_pda(owner, self.program_id)

        # Resolve bank accounts from chain
        bank_accounts = await MarginfiProtocol.resolve_bank_accounts(self._client)
        if not bank_accounts:
            log.warning("marginfi.withdraw.no_bank_accounts")
            return None

        # Build withdraw instruction
        cpi_ix = MarginfiProtocol.build_withdraw_ix(
            vault_pda, amount_lamports, withdraw_all=withdraw_all
        )

        # Patch resolved bank vault addresses into the accounts list
        patched_accounts = []
        resolved_keys = {
            "liquidity_vault": bank_accounts.get("liquidity_vault"),
            "liquidity_vault_authority": bank_accounts.get("liquidity_vault_authority"),
        }
        placeholder_idx = 0
        for pubkey, is_signer, is_writable in cpi_ix.accounts:
            if pubkey == Pubkey.default():
                # Replace placeholders in order: first = vault_auth, second = vault
                if placeholder_idx == 0 and resolved_keys["liquidity_vault_authority"]:
                    patched_accounts.append((resolved_keys["liquidity_vault_authority"], is_signer, is_writable))
                elif placeholder_idx == 1 and resolved_keys["liquidity_vault"]:
                    patched_accounts.append((resolved_keys["liquidity_vault"], is_signer, is_writable))
                else:
                    patched_accounts.append((pubkey, is_signer, is_writable))
                placeholder_idx += 1
            else:
                patched_accounts.append((pubkey, is_signer, is_writable))

        try:
            sig = await self.execute_cpi_tx(
                vault_owner=vault_owner,
                target_program_id=cpi_ix.program_id,
                instruction_data=cpi_ix.data,
                remaining_accounts=patched_accounts,
                decision_sequence=decision_sequence,
            )
            log.info("marginfi.withdraw.success", tx=sig, amount=amount_lamports)
            return sig
        except Exception as e:
            log.error("marginfi.withdraw.failed", error=str(e), amount=amount_lamports)
            return None

    async def _create_ata_if_needed(self, owner: Pubkey, mint: Pubkey):
        """Create an Associated Token Account if it doesn't exist."""
        from solders.instruction import AccountMeta, Instruction
        from solders.system_program import ID as SYS_ID

        seeds = [bytes(owner), bytes(TOKEN_PROGRAM_ID), bytes(mint)]
        ata, _ = Pubkey.find_program_address(seeds, ATA_PROGRAM_ID)

        if await self.check_account_exists(ata):
            return

        ix = Instruction(
            program_id=ATA_PROGRAM_ID,
            accounts=[
                AccountMeta(self.agent_keypair.pubkey(), is_signer=True, is_writable=True),
                AccountMeta(ata, is_signer=False, is_writable=True),
                AccountMeta(owner, is_signer=False, is_writable=False),
                AccountMeta(mint, is_signer=False, is_writable=False),
                AccountMeta(SYS_ID, is_signer=False, is_writable=False),
                AccountMeta(TOKEN_PROGRAM_ID, is_signer=False, is_writable=False),
            ],
            data=b"",
        )

        from solders.transaction import Transaction
        from solders.message import Message

        program = await self._get_program()
        blockhash_resp = await self._client.get_latest_blockhash()
        blockhash = blockhash_resp.value.blockhash

        msg = Message.new_with_blockhash([ix], self.agent_keypair.pubkey(), blockhash)
        tx = Transaction.new_unsigned(msg)
        tx.sign([self.agent_keypair], blockhash)
        resp = await self._client.send_transaction(tx)
        log.info("ata.created", ata=str(ata), owner=str(owner), mint=str(mint))

    async def get_token_balance(self, owner: Pubkey, mint: Pubkey) -> int:
        """
        Get the SPL token balance of an ATA.
        Returns balance in the token's smallest unit (lamports for SOL-like mints).
        Returns 0 if the ATA doesn't exist.
        """
        try:
            seeds = [bytes(owner), bytes(TOKEN_PROGRAM_ID), bytes(mint)]
            ata, _ = Pubkey.find_program_address(seeds, ATA_PROGRAM_ID)

            if not await self.check_account_exists(ata):
                return 0

            resp = await self._client.get_token_account_balance(ata)
            if resp.value:
                return int(resp.value.amount)
            return 0
        except Exception as e:
            log.warning("token.balance.failed", error=str(e), owner=str(owner)[:16])
            return 0

    async def get_vault_pda_balance(self, vault_owner: str) -> int:
        """Get raw SOL lamports in the vault PDA account."""
        try:
            owner = Pubkey.from_string(vault_owner)
            vault_pda, _ = find_vault_pda(owner, self.program_id)
            program = await self._get_program()
            resp = await self._client.get_balance(vault_pda)
            return resp.value if resp.value else 0
        except Exception as e:
            log.warning("vault.balance.failed", error=str(e))
            return 0

    def get_latest_decision_sequence(self, vault: dict) -> int:
        """Get the latest decision sequence number for a vault."""
        total = vault.get("total_decisions", 0)
        return max(0, total)

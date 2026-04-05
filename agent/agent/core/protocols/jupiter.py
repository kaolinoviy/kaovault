"""
Jupiter DEX aggregator integration.
Uses Jupiter v6 API to get swap quotes and build swap instructions
that are forwarded through the kaovault execute_cpi instruction.

Jupiter program: JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4
Docs: https://station.jup.ag/docs/apis/swap-api
"""
import base64
from dataclasses import dataclass
from typing import Optional

import httpx
import structlog
from solders.pubkey import Pubkey
from solders.transaction import VersionedTransaction
from solders.message import MessageV0

from agent.config import settings

log = structlog.get_logger()

JUPITER_PROGRAM_ID = Pubkey.from_string("JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4")

# Common token mints
SOL_MINT = "So11111111111111111111111111111111111111112"
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
MSOL_MINT = "mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So"


@dataclass
class SwapQuote:
    """Parsed Jupiter swap quote."""
    input_mint: str
    output_mint: str
    in_amount: int
    out_amount: int
    price_impact_pct: float
    slippage_bps: int
    raw_quote: dict  # full API response for swap request


@dataclass
class SwapInstruction:
    """Parsed swap instruction ready for CPI forwarding."""
    program_id: Pubkey
    data: bytes
    accounts: list[tuple[Pubkey, bool, bool]]  # (pubkey, is_signer, is_writable)


class JupiterProtocol:
    """
    Jupiter v6 API integration for token swaps.

    Flow:
    1. get_quote() — fetch optimal route and price
    2. get_swap_instructions() — get serialized instructions for the swap
    3. The agent forwards these through execute_cpi on the kaovault contract
    """

    QUOTE_URL = f"{settings.JUPITER_API_BASE}/quote"
    SWAP_INSTRUCTIONS_URL = f"{settings.JUPITER_API_BASE}/swap-instructions"
    SWAP_URL = f"{settings.JUPITER_API_BASE}/swap"

    def __init__(self):
        self._http = httpx.AsyncClient(timeout=30.0)

    async def close(self):
        await self._http.aclose()

    async def get_quote(
        self,
        input_mint: str,
        output_mint: str,
        amount: int,
        slippage_bps: int = 50,
        max_retries: int = 3,
    ) -> Optional[SwapQuote]:
        """
        Get a swap quote from Jupiter with retry and exponential backoff.

        Args:
            input_mint: Input token mint address
            output_mint: Output token mint address
            amount: Amount in smallest unit (lamports for SOL)
            slippage_bps: Slippage tolerance in basis points
            max_retries: Number of retries on transient failures
        """
        import asyncio

        last_error = None
        for attempt in range(max_retries):
            try:
                params = {
                    "inputMint": input_mint,
                    "outputMint": output_mint,
                    "amount": str(amount),
                    "slippageBps": str(slippage_bps),
                    "onlyDirectRoutes": "false",
                    "asLegacyTransaction": "false",
                }
                r = await self._http.get(self.QUOTE_URL, params=params)
                r.raise_for_status()
                data = r.json()

                quote = SwapQuote(
                    input_mint=data.get("inputMint", input_mint),
                    output_mint=data.get("outputMint", output_mint),
                    in_amount=int(data.get("inAmount", amount)),
                    out_amount=int(data.get("outAmount", 0)),
                    price_impact_pct=float(data.get("priceImpactPct", 0)),
                    slippage_bps=slippage_bps,
                    raw_quote=data,
                )

                log.info(
                    "jupiter.quote",
                    input=input_mint[:8],
                    output=output_mint[:8],
                    in_amount=quote.in_amount,
                    out_amount=quote.out_amount,
                    impact_pct=quote.price_impact_pct,
                    attempt=attempt + 1,
                )
                return quote

            except httpx.HTTPStatusError as e:
                last_error = e
                if e.response.status_code >= 500:
                    # Server error — retry with backoff
                    delay = 2 ** attempt
                    log.warning(
                        "jupiter.quote.retry",
                        status=e.response.status_code,
                        attempt=attempt + 1,
                        delay=delay,
                    )
                    await asyncio.sleep(delay)
                else:
                    # Client error (4xx) — don't retry
                    log.error("jupiter.quote.client_error", status=e.response.status_code, error=str(e))
                    return None

            except (httpx.ConnectError, httpx.ReadTimeout, httpx.WriteTimeout) as e:
                last_error = e
                delay = 2 ** attempt
                log.warning(
                    "jupiter.quote.retry",
                    error=type(e).__name__,
                    attempt=attempt + 1,
                    delay=delay,
                )
                await asyncio.sleep(delay)

            except Exception as e:
                log.error("jupiter.quote.failed", error=str(e))
                return None

        log.error("jupiter.quote.exhausted", retries=max_retries, last_error=str(last_error))
        return None

    async def get_swap_instructions(
        self,
        quote: SwapQuote,
        user_pubkey: str,
    ) -> Optional[list[SwapInstruction]]:
        """
        Get decomposed swap instructions from Jupiter.
        Uses /swap-instructions endpoint which returns individual instructions
        that can be forwarded through CPI.

        Args:
            quote: SwapQuote from get_quote()
            user_pubkey: The wallet executing the swap (vault PDA)
        """
        try:
            payload = {
                "quoteResponse": quote.raw_quote,
                "userPublicKey": user_pubkey,
                "wrapAndUnwrapSol": True,
                "useSharedAccounts": True,
                "asLegacyTransaction": False,
                "useTokenLedger": False,
                "dynamicComputeUnitLimit": True,
                "skipUserAccountsRpcCalls": False,
            }

            r = await self._http.post(self.SWAP_INSTRUCTIONS_URL, json=payload)
            r.raise_for_status()
            data = r.json()

            instructions = []

            # Process setup instructions (token account creation, etc.)
            for ix_data in data.get("setupInstructions", []):
                ix = self._parse_instruction(ix_data)
                if ix:
                    instructions.append(ix)

            # Main swap instruction
            swap_ix_data = data.get("swapInstruction")
            if swap_ix_data:
                ix = self._parse_instruction(swap_ix_data)
                if ix:
                    instructions.append(ix)

            # Cleanup instructions (unwrap SOL, etc.)
            for ix_data in data.get("cleanupInstruction", []):
                if isinstance(ix_data, dict):
                    ix = self._parse_instruction(ix_data)
                    if ix:
                        instructions.append(ix)

            log.info("jupiter.swap_instructions", count=len(instructions))
            return instructions

        except Exception as e:
            log.error("jupiter.swap_instructions.failed", error=str(e))
            return None

    async def get_swap_transaction(
        self,
        quote: SwapQuote,
        user_pubkey: str,
    ) -> Optional[bytes]:
        """
        Get a full serialized swap transaction from Jupiter.
        Alternative to get_swap_instructions() — returns a single transaction
        that can be deserialized and its instructions extracted.
        """
        try:
            payload = {
                "quoteResponse": quote.raw_quote,
                "userPublicKey": user_pubkey,
                "wrapAndUnwrapSol": True,
                "asLegacyTransaction": False,
                "dynamicComputeUnitLimit": True,
            }
            r = await self._http.post(self.SWAP_URL, json=payload)
            r.raise_for_status()
            data = r.json()

            swap_tx_b64 = data.get("swapTransaction")
            if not swap_tx_b64:
                log.error("jupiter.swap_tx.no_transaction")
                return None

            tx_bytes = base64.b64decode(swap_tx_b64)
            log.info("jupiter.swap_tx.built", size=len(tx_bytes))
            return tx_bytes

        except Exception as e:
            log.error("jupiter.swap_tx.failed", error=str(e))
            return None

    @staticmethod
    def _parse_instruction(ix_data: dict) -> Optional[SwapInstruction]:
        """Parse a single instruction from Jupiter API response."""
        try:
            program_id = Pubkey.from_string(ix_data["programId"])
            data = base64.b64decode(ix_data["data"])

            accounts = []
            for acc in ix_data.get("accounts", []):
                pubkey = Pubkey.from_string(acc["pubkey"])
                is_signer = acc.get("isSigner", False)
                is_writable = acc.get("isWritable", False)
                accounts.append((pubkey, is_signer, is_writable))

            return SwapInstruction(
                program_id=program_id,
                data=data,
                accounts=accounts,
            )
        except Exception as e:
            log.warning("jupiter.parse_ix.failed", error=str(e))
            return None

    @staticmethod
    def validate_price_impact(quote: SwapQuote, max_impact_pct: float = 1.0) -> bool:
        """
        Validate that the price impact is within acceptable bounds.
        Rejects swaps with excessive slippage.
        """
        if abs(quote.price_impact_pct) > max_impact_pct:
            log.warning(
                "jupiter.impact.too_high",
                impact=quote.price_impact_pct,
                max=max_impact_pct,
            )
            return False
        return True

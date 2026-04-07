# telegram bot for kaovault
# commands: /start /link /unlink /status /apy /portfolio /help
# wallet mappings in postgresql
import os
import asyncio
import logging
from typing import Optional

from aiogram import Bot, Dispatcher, types
from aiogram.filters import Command
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from dotenv import load_dotenv
from sqlalchemy import select, delete

load_dotenv()

log = logging.getLogger(__name__)

TELEGRAM_BOT_TOKEN = os.getenv("TG_BOT_TOKEN", "")
bot: Optional[Bot] = None
dp = Dispatcher()

if TELEGRAM_BOT_TOKEN and TELEGRAM_BOT_TOKEN != "PLACEHOLDER_TOKEN_HERE":
    bot = Bot(
        token=TELEGRAM_BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


# database helpers

async def _get_session():
    """Lazy import to avoid circular dependency with DB engine."""
    from agent.db.engine import AsyncSessionLocal
    return AsyncSessionLocal()


async def _get_linked_wallets(tg_user_id: int) -> list[str]:
    """Get all wallets linked to a Telegram user."""
    from agent.db.models import TelegramLink
    session = await _get_session()
    try:
        result = await session.execute(
            select(TelegramLink.wallet_pubkey).where(
                TelegramLink.telegram_user_id == tg_user_id
            )
        )
        return [row[0] for row in result.fetchall()]
    finally:
        await session.close()


async def _link_wallet(tg_user_id: int, wallet: str) -> bool:
    """Link a wallet to a Telegram user. Returns True if newly linked."""
    from agent.db.models import TelegramLink
    session = await _get_session()
    try:
        existing = await session.execute(
            select(TelegramLink).where(
                TelegramLink.telegram_user_id == tg_user_id,
                TelegramLink.wallet_pubkey == wallet,
            )
        )
        if existing.scalars().first():
            return False  # Already linked

        link = TelegramLink(telegram_user_id=tg_user_id, wallet_pubkey=wallet)
        session.add(link)
        await session.commit()
        return True
    except Exception as e:
        await session.rollback()
        log.error(f"Failed to link wallet: {e}")
        return False
    finally:
        await session.close()


async def _unlink_wallet(tg_user_id: int, wallet: str) -> bool:
    """Unlink a wallet from a Telegram user."""
    from agent.db.models import TelegramLink
    session = await _get_session()
    try:
        result = await session.execute(
            delete(TelegramLink).where(
                TelegramLink.telegram_user_id == tg_user_id,
                TelegramLink.wallet_pubkey == wallet,
            )
        )
        await session.commit()
        return result.rowcount > 0
    except Exception as e:
        await session.rollback()
        log.error(f"Failed to unlink wallet: {e}")
        return False
    finally:
        await session.close()


async def _get_all_subscribers_for_wallet(wallet: str) -> list[int]:
    """Get all Telegram user IDs subscribed to a specific wallet."""
    from agent.db.models import TelegramLink
    session = await _get_session()
    try:
        result = await session.execute(
            select(TelegramLink.telegram_user_id).where(
                TelegramLink.wallet_pubkey == wallet
            )
        )
        return [row[0] for row in result.fetchall()]
    finally:
        await session.close()


# command handlers

@dp.message(Command("start"))
async def send_welcome(message: types.Message):
    await message.answer(
        "👋 Welcome to <b>KaoVault AI Bot</b>!\n\n"
        "I will notify you when the AI Agent makes decisions or rebalances your "
        "portfolio.\n\n"
        "<b>Commands:</b>\n"
        "/link &lt;wallet&gt; — Subscribe to vault alerts\n"
        "/unlink &lt;wallet&gt; — Unsubscribe\n"
        "/status — Vault status for all linked wallets\n"
        "/apy — Show APY metrics\n"
        "/portfolio — Allocation breakdown\n"
        "/help — This message"
    )


@dp.message(Command("help"))
async def send_help(message: types.Message):
    await message.answer(
        "📖 <b>KaoVault Bot Commands</b>\n\n"
        "/link &lt;wallet_address&gt; — Link your Solana wallet\n"
        "/unlink &lt;wallet_address&gt; — Remove wallet link\n"
        "/status — Show vault value, P&L, risk profile\n"
        "/apy — Show 7d/30d/all-time APY\n"
        "/portfolio — Show staking/lending/trading allocation\n"
    )


@dp.message(Command("link"))
async def link_wallet_cmd(message: types.Message):
    args = message.text.split()
    if len(args) < 2:
        await message.answer(
            "⚠️ Please provide a wallet address.\n"
            "Example: <code>/link GG4P...</code>"
        )
        return

    wallet = args[1]
    if len(wallet) < 32 or len(wallet) > 44:
        await message.answer("⚠️ Invalid wallet address format.")
        return

    user_id = message.from_user.id
    is_new = await _link_wallet(user_id, wallet)

    if is_new:
        await message.answer(
            f"✅ Successfully linked <code>{wallet[:8]}...{wallet[-4:]}</code>!\n"
            "You will now receive AI notifications for this vault."
        )
    else:
        await message.answer(
            f"ℹ️ Wallet <code>{wallet[:8]}...{wallet[-4:]}</code> is already linked."
        )


@dp.message(Command("unlink"))
async def unlink_wallet_cmd(message: types.Message):
    args = message.text.split()
    if len(args) < 2:
        await message.answer("⚠️ Please provide a wallet address to unlink.")
        return

    wallet = args[1]
    user_id = message.from_user.id
    removed = await _unlink_wallet(user_id, wallet)

    if removed:
        await message.answer(
            f"✅ Unlinked <code>{wallet[:8]}...{wallet[-4:]}</code>."
        )
    else:
        await message.answer("⚠️ Wallet not found in your linked list.")


@dp.message(Command("status"))
async def status_cmd(message: types.Message):
    user_id = message.from_user.id
    wallets = await _get_linked_wallets(user_id)

    if not wallets:
        await message.answer(
            "📭 No wallets linked.\nUse /link &lt;wallet&gt; to subscribe."
        )
        return

    # Lazy import to avoid circular deps
    from agent.core.solana_client import SolanaAgentClient
    client = SolanaAgentClient()

    lines = ["📊 <b>Vault Status</b>\n"]
    for wallet in wallets:
        try:
            vault = await client.get_vault_state(wallet)
            if vault:
                value_sol = vault["current_value"] / 1e9
                dep_sol = vault["deposited_amount"] / 1e9
                pnl = value_sol - dep_sol
                pnl_pct = (pnl / dep_sol * 100) if dep_sol > 0 else 0
                sign = "+" if pnl >= 0 else ""
                profile = str(vault.get("risk_profile", "N/A")).replace("{", "").replace("}", "")

                lines.append(
                    f"💼 <code>{wallet[:6]}...{wallet[-4:]}</code>\n"
                    f"  Value: <b>{value_sol:.4f}</b> SOL\n"
                    f"  P&L: {sign}{pnl:.4f} SOL ({sign}{pnl_pct:.1f}%)\n"
                    f"  Profile: {profile}\n"
                    f"  {'🔴 Circuit Breaker' if vault.get('is_circuit_broken') else '🟢 Active'}\n"
                )
            else:
                lines.append(f"❌ <code>{wallet[:6]}...{wallet[-4:]}</code> — no vault found\n")
        except Exception as e:
            lines.append(f"⚠️ <code>{wallet[:6]}...</code> — error: {str(e)[:50]}\n")

    await client.close()
    await message.answer("\n".join(lines))


@dp.message(Command("apy"))
async def apy_cmd(message: types.Message):
    user_id = message.from_user.id
    wallets = await _get_linked_wallets(user_id)

    if not wallets:
        await message.answer("📭 No wallets linked.\nUse /link &lt;wallet&gt; first.")
        return

    from agent.core.solana_client import SolanaAgentClient
    from agent.core.apy_engine import calculate_apy
    from agent.db.engine import AsyncSessionLocal
    from agent.db.models import VaultSnapshot
    from sqlalchemy import select, desc

    client = SolanaAgentClient()
    lines = ["📈 <b>APY Metrics</b>\n"]

    for wallet in wallets:
        try:
            vault = await client.get_vault_state(wallet)
            if not vault:
                lines.append(f"❌ <code>{wallet[:6]}...</code> — no vault\n")
                continue

            # Fetch snapshots
            async with AsyncSessionLocal() as session:
                result = await session.execute(
                    select(VaultSnapshot)
                    .where(VaultSnapshot.vault_pubkey == vault["pubkey"])
                    .order_by(VaultSnapshot.recorded_at.asc())
                    .limit(500)
                )
                snaps = [
                    {"value_lamports": s.value_lamports, "recorded_at": str(s.recorded_at)}
                    for s in result.scalars().all()
                ]

            apy = calculate_apy(
                snaps,
                vault["deposited_amount"],
                vault["current_value"],
            )

            lines.append(
                f"💼 <code>{wallet[:6]}...{wallet[-4:]}</code>\n"
                f"  7d APY: <b>{apy['apy_7d']:.1f}%</b>\n"
                f"  30d APY: <b>{apy['apy_30d']:.1f}%</b>\n"
                f"  All-time APY: <b>{apy['apy_all_time']:.1f}%</b>\n"
                f"  Total return: {apy['total_return_pct']:.2f}%\n"
            )
        except Exception as e:
            lines.append(f"⚠️ <code>{wallet[:6]}...</code> — {str(e)[:50]}\n")

    await client.close()
    await message.answer("\n".join(lines))


@dp.message(Command("portfolio"))
async def portfolio_cmd(message: types.Message):
    user_id = message.from_user.id
    wallets = await _get_linked_wallets(user_id)

    if not wallets:
        await message.answer("📭 No wallets linked.\nUse /link &lt;wallet&gt; first.")
        return

    from agent.core.solana_client import SolanaAgentClient
    client = SolanaAgentClient()
    lines = ["📊 <b>Portfolio Allocation</b>\n"]

    for wallet in wallets:
        try:
            vault = await client.get_vault_state(wallet)
            if not vault:
                continue

            s_pct = vault.get("staking_allocation_bps", 0) / 100
            l_pct = vault.get("lending_allocation_bps", 0) / 100
            t_pct = vault.get("trading_allocation_bps", 0) / 100

            bar_s = "█" * int(s_pct / 5) + "░" * (20 - int(s_pct / 5))
            bar_l = "█" * int(l_pct / 5) + "░" * (20 - int(l_pct / 5))
            bar_t = "█" * int(t_pct / 5) + "░" * (20 - int(t_pct / 5))

            safe = "🛡 Safe Mode" if vault.get("safe_mode") else ""

            lines.append(
                f"💼 <code>{wallet[:6]}...{wallet[-4:]}</code> {safe}\n"
                f"  🟢 Staking: {s_pct:.1f}%\n  <code>{bar_s}</code>\n"
                f"  🟣 Lending: {l_pct:.1f}%\n  <code>{bar_l}</code>\n"
                f"  🟠 Trading: {t_pct:.1f}%\n  <code>{bar_t}</code>\n"
            )
        except Exception as e:
            lines.append(f"⚠️ <code>{wallet[:6]}...</code> — {str(e)[:50]}\n")

    await client.close()
    await message.answer("\n".join(lines))


# notification functions (called by agent loop)

async def broadcast_rebalance_notification(
    vault_owner: str,
    tx_sig: str,
    staking_bps: int,
    lending_bps: int,
    trading_bps: int,
    reasoning: str,
):
    """Send rebalance notification to all subscribers of this vault."""
    if not bot:
        return

    msg = (
        f"🤖 <b>KaoVault AI Rebalance Executed</b>\n\n"
        f"💼 Vault: <code>{vault_owner[:8]}...{vault_owner[-4:]}</code>\n"
        f"📊 <b>New Allocation</b>:\n"
        f"  • 🟢 Staking: {staking_bps/100:.1f}%\n"
        f"  • 🟣 Lending: {lending_bps/100:.1f}%\n"
        f"  • 🟠 Trading: {trading_bps/100:.1f}%\n\n"
        f"🧠 <b>AI Rationale</b>: <i>{reasoning[:200]}</i>\n\n"
        f"🔗 <a href='https://solscan.io/tx/{tx_sig}'>View Transaction</a>"
    )

    subscribers = await _get_all_subscribers_for_wallet(vault_owner)
    for tg_user_id in subscribers:
        try:
            await bot.send_message(chat_id=tg_user_id, text=msg)
        except Exception as e:
            log.error(f"Failed to send TG message to {tg_user_id}: {e}")


async def broadcast_circuit_breaker_alert(vault_owner: str, drawdown_pct: float):
    """Alert users when circuit breaker triggers."""
    if not bot:
        return

    msg = (
        f"🚨 <b>Circuit Breaker Activated</b>\n\n"
        f"💼 Vault: <code>{vault_owner[:8]}...{vault_owner[-4:]}</code>\n"
        f"📉 Drawdown: <b>{drawdown_pct:.1f}%</b> exceeded threshold\n\n"
        f"AI trading has been <b>halted</b>. Your funds are safe.\n"
        f"Use /status to check your vault."
    )

    subscribers = await _get_all_subscribers_for_wallet(vault_owner)
    for tg_user_id in subscribers:
        try:
            await bot.send_message(chat_id=tg_user_id, text=msg)
        except Exception as e:
            log.error(f"Failed to send circuit breaker alert to {tg_user_id}: {e}")


async def broadcast_timelock_alert(
    vault_owner: str,
    sequence: int,
    trading_bps: int,
    reasoning: str,
):
    """Alert users when a high-risk decision enters the timelock phase."""
    if not bot:
        return

    msg = (
        f"⏳ <b>High-Risk Decision Timelocked</b>\n\n"
        f"💼 Vault: <code>{vault_owner[:8]}...{vault_owner[-4:]}</code>\n"
        f"⚠️ <b>Trading Allocation</b>: {trading_bps/100:.1f}%\n"
        f"This decision has entered a 2-hour timelock phase.\n\n"
        f"🧠 <b>AI Rationale</b>: <i>{reasoning[:200]}</i>\n\n"
        f"If you do not agree with this allocation, you can veto this decision "
        f"directly through the smart contract to switch to Safe Mode."
    )

    subscribers = await _get_all_subscribers_for_wallet(vault_owner)
    for tg_user_id in subscribers:
        try:
            await bot.send_message(chat_id=tg_user_id, text=msg)
        except Exception as e:
            log.error(f"Failed to send timelock alert to {tg_user_id}: {e}")


async def broadcast_daily_summary(vault_owner: str, apy_data: dict, value_sol: float):
    """Send daily portfolio summary."""
    if not bot:
        return

    msg = (
        f"📊 <b>Daily Portfolio Summary</b>\n\n"
        f"💼 <code>{vault_owner[:8]}...{vault_owner[-4:]}</code>\n"
        f"💰 Value: <b>{value_sol:.4f}</b> SOL\n"
        f"📈 7d APY: <b>{apy_data.get('apy_7d', 0):.1f}%</b>\n"
        f"📈 30d APY: <b>{apy_data.get('apy_30d', 0):.1f}%</b>\n"
        f"📈 All-time: <b>{apy_data.get('apy_all_time', 0):.1f}%</b>\n"
    )

    subscribers = await _get_all_subscribers_for_wallet(vault_owner)
    for tg_user_id in subscribers:
        try:
            await bot.send_message(chat_id=tg_user_id, text=msg)
        except Exception as e:
            log.error(f"Failed to send daily summary to {tg_user_id}: {e}")


async def start_bot():
    """Start Telegram bot polling."""
    if not bot:
        log.warning("Telegram bot token not configured. Skipping bot startup.")
        return
    log.info("Starting Telegram Bot...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(start_bot())

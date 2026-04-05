"""
Webhook dispatcher for external integrations.

Sends event payloads to registered webhook URLs.
Supports retry logic and async dispatch to avoid blocking the main loop.
"""
import asyncio
import structlog
import httpx
from typing import Optional

from sqlalchemy import select

log = structlog.get_logger()

# Shared HTTP client for webhook delivery
_webhook_client: Optional[httpx.AsyncClient] = None


def _get_client() -> httpx.AsyncClient:
    global _webhook_client
    if _webhook_client is None or _webhook_client.is_closed:
        _webhook_client = httpx.AsyncClient(timeout=10.0)
    return _webhook_client


async def dispatch_webhook(
    vault_pubkey: str,
    event_type: str,
    payload: dict,
):
    """
    Send event payload to all active webhook subscribers for a vault.

    Args:
        vault_pubkey: Vault whose subscribers should be notified
        event_type: Event type (rebalance, circuit_breaker, daily_summary, etc.)
        payload: Event data to send as JSON POST body
    """
    try:
        from agent.db.engine import AsyncSessionLocal
        from agent.db.models import WebhookSubscription

        async with AsyncSessionLocal() as session:
            result = await session.execute(
                select(WebhookSubscription).where(
                    WebhookSubscription.vault_pubkey == vault_pubkey,
                    WebhookSubscription.is_active == True,
                )
            )
            subscriptions = result.scalars().all()

        if not subscriptions:
            return

        client = _get_client()
        full_payload = {
            "event": event_type,
            "vault_pubkey": vault_pubkey,
            "data": payload,
        }

        for sub in subscriptions:
            # Check if this subscription wants this event type
            if event_type not in (sub.events or []):
                continue

            asyncio.create_task(_send_webhook(client, sub.url, full_payload, sub.id))

    except Exception as e:
        log.warning("webhook.dispatch.error", vault=vault_pubkey[:16], error=str(e))


async def _send_webhook(
    client: httpx.AsyncClient,
    url: str,
    payload: dict,
    subscription_id: str,
    max_retries: int = 2,
):
    """Send a single webhook with retry logic."""
    for attempt in range(max_retries + 1):
        try:
            response = await client.post(
                url,
                json=payload,
                headers={"Content-Type": "application/json", "User-Agent": "KaoVault-Webhook/1.0"},
            )
            if response.status_code < 400:
                log.info(
                    "webhook.sent",
                    url=url[:50],
                    status=response.status_code,
                    event=payload.get("event"),
                )
                return
            else:
                log.warning(
                    "webhook.failed",
                    url=url[:50],
                    status=response.status_code,
                    attempt=attempt + 1,
                )
        except Exception as e:
            log.warning(
                "webhook.error",
                url=url[:50],
                attempt=attempt + 1,
                error=str(e),
            )

        if attempt < max_retries:
            await asyncio.sleep(2 ** attempt)

    # After all retries failed, log but don't deactivate
    log.error("webhook.exhausted", url=url[:50], subscription_id=str(subscription_id))

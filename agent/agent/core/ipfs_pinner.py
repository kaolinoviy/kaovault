# ipfs pinning for ai audit logs
# uses pinata api or local sha-256 fallback
import hashlib
import json
import structlog
from pathlib import Path
from typing import Optional

import httpx

from agent.config import settings

log = structlog.get_logger()

PINATA_PIN_JSON_URL = "https://api.pinata.cloud/pinning/pinJSONToIPFS"
LOCAL_AUDIT_DIR = Path("data/audit_logs")


async def pin_audit_log(log_payload: dict) -> str:
    log_json = json.dumps(log_payload, sort_keys=True)
    local_hash = hashlib.sha256(log_json.encode("utf-8")).hexdigest()

    LOCAL_AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    (LOCAL_AUDIT_DIR / f"{local_hash}.json").write_text(log_json)

    # try pinata ipfs pinning if configured
    if settings.PINATA_JWT:
        try:
            cid = await _pin_to_pinata(log_payload, local_hash)
            if cid:
                log.info("ipfs.pinned", cid=cid, local_hash=local_hash[:16])
                # pad to exactly 64 bytes with null bytes for on-chain [u8; 64] storage.
                # get_ipfs_gateway_url strips trailing \x00 before building the url.
                # do not use spaces - they break cid verification.
                padded = cid.encode("ascii").ljust(64, b"\x00")
                return padded.decode("ascii")
        except Exception as e:
            log.warning("ipfs.pinata.failed", error=str(e)[:120], fallback="local_hash")

    log.info("ipfs.local_fallback", hash=local_hash[:16])
    return local_hash


async def _pin_to_pinata(payload: dict, reference_hash: str) -> Optional[str]:
    """pin json payload to ipfs via pinata api.

    returns the ipfs cid (ipfshash) on success, none on failure.
    """
    pinata_body = {
        "pinataContent": payload,
        "pinataMetadata": {
            "name": f"kaovault-audit-{reference_hash[:16]}",
            "keyvalues": {
                "vault": payload.get("vault", "unknown")[:44],
                "sequence": str(payload.get("sequence", 0)),
                "version": payload.get("version", "1.0"),
            },
        },
        "pinataOptions": {
            "cidVersion": 0,
        },
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.post(
            PINATA_PIN_JSON_URL,
            json=pinata_body,
            headers={
                "Authorization": f"Bearer {settings.PINATA_JWT}",
                "Content-Type": "application/json",
            },
        )
        resp.raise_for_status()
        data = resp.json()
        cid = data.get("IpfsHash")
        if not cid:
            raise ValueError(f"Pinata response missing IpfsHash: {data}")
        return cid


def get_ipfs_gateway_url(cid: str) -> str:
    """return a public ipfs gateway url for viewing a pinned audit log."""
    clean_cid = cid.rstrip().rstrip("\x00")
    return f"https://gateway.pinata.cloud/ipfs/{clean_cid}"

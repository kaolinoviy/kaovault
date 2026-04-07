# Security Policy

## Supported Versions

| Version | Supported |
|---------|-----------|
| main (latest) | ✅ |
| older branches | ❌ |

Only the latest commit on `main` receives security fixes. Pin to a specific commit for production and monitor this file for advisories.

---

## Reporting a Vulnerability

**Do not open a public GitHub issue for security vulnerabilities.**

### Preferred contact

Email: **security@kaovault.io**
PGP key fingerprint: (publish your key on a keyserver and update this)

Include in your report:
- description of the vulnerability
- affected component (smart contract / agent / frontend / infra)
- steps to reproduce or proof-of-concept (no need for a full exploit, a clear description is enough)
- potential impact estimate (funds at risk, affected accounts, severity)
- your preferred contact for follow-up

We will acknowledge receipt within **48 hours** and provide an initial assessment within **7 days**.

---

## Bug Bounty Program

We reward researchers who responsibly disclose security issues that could result in loss of user funds, unauthorized access to accounts, or manipulation of on-chain state.

### Scope

**In scope:**

| Component | Examples |
|-----------|---------|
| Solana smart contract (`programs/kaovault`) | reentrancy, account confusion, signer bypass, arithmetic overflow, unauthorized CPI, oracle manipulation |
| AI agent (`agent/`) | private key exposure, RPC injection, decision manipulation, auth bypass on API endpoints |
| Frontend (`frontend/`) | wallet draining via UI, XSS leading to transaction signing, phishing vectors |
| Infrastructure | docker secrets leakage, dependency with known CVE leading to fund loss |

**Out of scope:**
- Issues requiring physical access to the server
- Social engineering attacks
- Spam / DoS without financial impact
- Issues in third-party dependencies unrelated to fund security (report those upstream)
- Theoretical issues without demonstrated impact

### Severity and Rewards

| Severity | Definition | Reward |
|----------|-----------|--------|
| **Critical** | Direct loss of user funds, full vault drain, unauthorized withdrawals | $1,000 – $5,000 USDC |
| **High** | Partial fund loss, circuit breaker bypass, oracle manipulation | $250 – $1,000 USDC |
| **Medium** | Denial of service, locked funds, governance manipulation | $50 – $250 USDC |
| **Low** | Information disclosure, minor logic bugs | acknowledgment + hall of fame |

Rewards are at the discretion of the team and depend on impact, quality of the report, and whether the protocol has enough TVL to justify the payout at the time of disclosure. Rewards are paid within 30 days of a fix being deployed.

### Rules

1. **Do not exploit** — only demonstrate the minimum necessary to prove the issue
2. **Do not access, modify, or exfiltrate user data**
3. Test on devnet whenever possible; if mainnet testing is unavoidable, use minimal amounts
4. Give us a reasonable fix window (minimum 90 days for critical issues before public disclosure)
5. Coordinate public disclosure with us — we're happy to credit you

---

## Responsible Disclosure Timeline

```
day 0    — you submit the report
day 1-2  — we acknowledge receipt
day 1-7  — initial severity assessment and triage
day 7-30 — fix development and internal testing
day 30-60 — fix deployed to mainnet
day 60-90 — public disclosure (coordinated with researcher)
```

For critical vulnerabilities affecting live funds we aim to patch within 48 hours of confirmation.

---

## Known Limitations (non-rewarded)

The following known limitations are intentional design trade-offs and are not eligible for bounty:

- Pyth oracle feeds have a 2-minute staleness window — price manipulation within that window is partially mitigated by the confidence threshold check
- The AI agent makes allocation decisions off-chain — the on-chain program only validates correctness, not optimality
- The insurance fund council is a 3-of-5 multisig — a majority collusion by council members is out of scope

---

## Hall of Fame

*no disclosures yet — be the first*

---

## Contact

security@kaovault.io · response time ≤ 48 h

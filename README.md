# KaoVault — Autonomous AI DeFi Asset Management on Solana

> **AI + Blockchain: Autonomous Smart Contracts.** The AI agent autonomously analyses markets, optimizes portfolio allocation, and executes real DeFi operations on-chain — with complete transparency, on-chain audit trail, and circuit breaker protection.

KaoVault is a production-grade AI-driven DeFi protocol built on Solana. Users deposit SOL into dynamically managed vaults where an off-chain AI agent continuously optimizes across **Staking (Marinade)**, **Lending (marginfi)**, and **Trading (Jupiter)** — with every decision recorded immutably on-chain.

## Architecture

```
┌─────────────┐     ┌──────────────────┐     ┌─────────────────┐
│  Next.js UI  │────▶│   Nginx (TLS)    │────▶│  Next.js Server  │
│  (React)     │     │  Rate-limited    │     │  API Proxy       │
└─────────────┘     └──────────────────┘     └────────┬────────┘
                                                      │
                                                      ▼
                                              ┌─────────────────┐
                                              │  FastAPI Agent   │
                                              │  + ML Pipeline   │
                                              │  + Telegram Bot  │
                                              └────────┬────────┘
                                                       │
                    ┌──────────────────┐     ┌────────▼────────┐
                    │   PostgreSQL     │◀────│  Solana RPC      │
                    │   (Decision Log  │     │  (Anchor Program)│
                    │   TG Links,      │     └─────────────────┘
                    │   Position State)│                │
                    └──────────────────┘     ┌────────▼────────┐
                                            │  DeFi Protocols  │
                                            │  Jupiter/Marinade│
                                            │  marginfi/Kamino │
                                            └─────────────────┘
```

- **Solana Smart Contract (Anchor/Rust)** — Source of truth. Validates AI decisions, enforces risk profiles, drawdown thresholds, and **performance fee** collection. CPI whitelist restricts calls to Jupiter/Marinade/marginfi/Kamino. On-chain Pyth Oracle price validation with staleness checks.
- **Python AI Agent (FastAPI)** — Scheduled every 15 min. Fetches market data from Pyth + Birdeye, runs ML predictions (HistGradientBoostingRegressor), optimizes portfolio via MPT, submits decisions on-chain. **Auto-compounding** reinvests yield. **APY engine** computes trailing returns.
- **Next.js Frontend** — Dashboard with APY display (7d/30d/all-time), USD denomination toggle, AI reasoning display, analytics tab with benchmark comparison, allocation charts, and decision logs.
- **Telegram Bot** — Real-time notifications for rebalances, circuit breaker alerts, and daily summaries. Wallet links stored in PostgreSQL.

## Key Features

### On-chain Security
- **Decision Receipts** — Every AI decision hashed and recorded on-chain before execution
- **Agent Identity** — Only registered agent keypair can sign (verified on-chain)
- **Circuit Breaker** — Hardcoded in Rust: halts AI trading when drawdowns exceed threshold
- **CPI Whitelist** — Only Jupiter, Marinade, marginfi, Kamino program IDs accepted
- **Pyth Oracle** — SOL/USD price validated on-chain with address + staleness checks

### Real-World Economy Integration (TZ Point 7)
- **RWA (Real World Assets)** — Tokenized US Treasuries, real estate, private credit, energy projects
  - Ondo Finance (OUSG) — Tokenized government bonds
  - RealT — Tokenized real estate with rental yields
  - Centrifuge/Maple — Private credit and institutional lending
  - Powerledger — Renewable energy and carbon offset projects
- **TradFi Integration** — Traditional finance connectivity
  - Plaid — Secure bank account linking for fiat on/off ramps
  - Alpaca Markets — Stock trading and brokerage integration
  - High-yield savings comparison (Marcus, Ally, Wealthfront)
  - Treasury yield benchmarking
- **ESG Investment** — Environmental, Social, Governance scoring for energy projects

### Enterprise Security (TZ Point 5)
- **HSM Integration** — Hardware Security Module support for agent key management
  - HashiCorp Vault — Transit secrets engine with Ed25519 signing
  - AWS KMS — Cloud key management (with ECDSA adapter)
  - Google Cloud KMS — Enterprise key management
  - Azure Key Vault — Microsoft cloud HSM
  - Private keys never touch disk — all signing happens inside HSM
- **File Fallback** — Development mode with local keypair (not for production)

### AI & Analytics
- **MPT Optimization** — Modern Portfolio Theory across staking/lending/trading
- **ML Pipeline** — HistGradientBoosting trained on real market data, auto-retrains every 6h
- **LLM Reasoning** — Claude Haiku generates human-readable explanations for decisions
- **APY Engine** — Trailing 7d/30d/all-time annualized returns from snapshot history
- **USD Denomination** — SOL prices from Pyth converted to display USD equivalents

### Business Model
- **Performance Fee** — 10% fee on realized profits (configurable per vault, max 30%)
- **Protocol Treasury** — PDA-based treasury collects fees across all vaults
- **Auto-Compound** — Enabled by default; yield reinvested automatically

### Real-World Applications
- **Personal Yield Optimization** — Autonomous 24/7 yield management for SOL holders
- **Treasury Management** — DAOs and businesses manage reserves with AI-controlled drawdown limits
- **Institutional Analytics** — Full on-chain audit trail, APY benchmarking, exportable data

### Infrastructure
- **Docker Compose** — PostgreSQL, FastAPI Agent, Next.js Frontend, Nginx (TLS)
- **Prometheus Metrics** — Decision counts, cycle duration, active vaults, TX errors
- **Structured Logging** — JSON via `structlog`, suitable for ELK/Datadog
- **PostgreSQL Advisory Locks** — Prevents duplicate agent loops in multi-worker environments
- **Telegram Bot** — Persistent wallet links, real-time alerts, daily summaries

## Prerequisites

- **Rust** + **Anchor CLI** ≥ 0.29
- **Solana CLI** ≥ 1.17
- **Node.js** ≥ 20
- **Python** ≥ 3.11
- **Docker** + **Docker Compose** (for production)

## Environment Variables

Copy `.env.example` to `.env` and fill in:

| Variable | Description | Required |
|---|---|---|
| `RPC_URL` | Solana RPC endpoint (devnet/mainnet) | ✅ |
| `PROGRAM_ID` | Deployed Anchor program ID | ✅ |
| `AGENT_KEYPAIR_PATH` | In-container path to agent keypair JSON | ✅ |
| `DATABASE_URL` | PostgreSQL connection string | ✅ |
| `DB_PASSWORD` | PostgreSQL password (Docker) | ✅ |
| `API_SECRET_KEY` | Secret key for protected API endpoints | ✅ |
| `ENABLE_REAL_CPI` | Enable real DeFi operations (default: `true`) | ✅ |
| `BIRDEYE_API_KEY` | Birdeye API key for market data ([get free key](https://birdeye.so/)) | ✅ |
| `ANTHROPIC_API_KEY` | Claude API key for AI reasoning ([get key](https://console.anthropic.com/)) | Recommended |
| `TG_BOT_TOKEN` | Telegram bot token (create via @BotFather) | Optional |
| `PERFORMANCE_FEE_BPS` | Performance fee in bps (default: `1000` = 10%) | Optional |
| `SOLANA_NETWORK` | `devnet` or `mainnet-beta` | Optional |
| `CORS_ORIGINS` | Comma-separated allowed origins | Optional |

### How to get API keys

**Birdeye** (required for real market data):
1. Go to [birdeye.so](https://birdeye.so/)
2. Sign in → Dashboard → API Keys
3. Create a free key (Public tier: 100 req/min)
4. Add to `.env`: `BIRDEYE_API_KEY=your-key-here`

**Anthropic** (recommended for AI reasoning):
1. Go to [console.anthropic.com](https://console.anthropic.com/)
2. Create API key
3. Add to `.env`: `ANTHROPIC_API_KEY=sk-ant-...`

**Telegram Bot** (optional for notifications):
1. Open Telegram, search for `@BotFather`
2. Send `/newbot`, follow prompts
3. Copy the token to `.env`: `TG_BOT_TOKEN=123456:ABC-...`

## Deployment

### Smart Contract

```bash
anchor build
anchor deploy --provider.cluster devnet
node register_agent.mjs   # Register agent keypair on-chain
```

### Production (Docker Compose)

```bash
cp .env.example .env
# Fill in all required environment variables
# Place SSL certificates in ./certs/ (fullchain.pem, privkey.pem)
docker-compose --profile production up -d --build
```

Services started:
- **PostgreSQL** — Internal only (no port exposed)
- **AI Agent** — Internal only, runs Alembic migrations on startup
- **Frontend** — Port 3000, serves UI and `/api/*` server routes
- **Nginx** — Ports 80 + 443 (TLS), reverse-proxies to frontend

### Development (Local)

```bash
# Agent
cd agent && pip install -r requirements.txt
alembic upgrade head
uvicorn agent.main:app --reload --port 8000

# Frontend
cd frontend && npm install
npm run dev
```

## Smart Contract Instructions

| Instruction | Description | Signer |
|---|---|---|
| `register_agent` | Register AI agent keypair (one-time) | Authority |
| `init_treasury` | Initialize protocol fee treasury | Authority |
| `initialize_vault` | Create a vault with risk profile | Owner |
| `deposit` | Deposit SOL into vault | Owner |
| `submit_decision` | Submit AI allocation decision on-chain | Agent |
| `execute_allocation` | Apply allocation from decision record | Agent |
| `update_vault_value` | Report updated vault value | Agent |
| `collect_performance_fee` | Deduct % from realized profit → treasury | Agent |
| `partial_withdraw` | Withdraw specific amount from vault | Owner |
| `emergency_withdraw` | Withdraw all funds, deactivate vault | Owner |
| `distribute_yield` | Distribute accumulated yield to owner | Owner |
| `set_auto_compound` | Toggle auto-compounding on/off | Owner |
| `update_fee_config` | Change vault's performance fee (max 30%) | Owner |
| `update_vault_config` | Change risk profile or drawdown threshold | Owner |
| `reset_circuit_breaker` | Re-enable trading after circuit break | Owner |
| `close_vault` | Close empty vault, reclaim rent | Owner |
| `deactivate_agent` | Emergency agent kill switch | Authority |
| `execute_cpi` | Forward instructions to Jupiter/Marinade | Agent |
| `withdraw_treasury` | Withdraw accumulated fees | Authority |

## API Endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| GET | `/health` | — | Detailed health check (DB, RPC, agent) |
| GET | `/metrics` | API Key | Prometheus metrics |
| GET | `/vault/{owner}` | API Key | Vault state + APY + USD values |
| GET | `/vault/{pubkey}/apy` | API Key | Dedicated APY metrics (7d/30d/all) |
| GET | `/vault/{pubkey}/decisions` | API Key | Decision log history + AI reasoning |
| GET | `/vault/{pubkey}/snapshots` | API Key | Vault value snapshots |
| GET | `/stats` | API Key | Global protocol statistics |
| POST | `/agent/trigger` | API Key | Manually trigger decision cycle |

## Telegram Bot Commands

| Command | Description |
|---|---|
| `/link <wallet>` | Subscribe to vault alerts |
| `/unlink <wallet>` | Remove wallet subscription |
| `/status` | Show vault value, P&L, risk profile |
| `/apy` | Show 7d/30d/all-time APY |
| `/portfolio` | Show allocation breakdown with bars |
| `/help` | Command reference |

## Testing

```bash
anchor test   # Anchor integration tests on localnet
```

Tests cover: agent registration, **treasury initialization**, vault creation with **performance fee defaults**, deposit, **fee config validation**, **auto-compound toggling**, circuit breaker, emergency withdraw, vault closure.

## Monitoring

- **Prometheus**: Scrape `/metrics` — `kaovault_decisions_total`, `kaovault_cycle_duration_seconds`, `kaovault_active_vaults`, `kaovault_tx_errors_total`
- **Structured logs**: JSON format via `structlog`, suitable for ELK/Datadog/CloudWatch
- **Health endpoint**: `/health` returns DB, RPC, and agent connectivity status

## Security

- PostgreSQL and Agent API are **not exposed** externally
- Nginx enforces TLS 1.2+, HSTS, security headers, rate limiting
- Agent identity verified on-chain — only registered keypair can sign
- Pyth price feed address validated against hardcoded constant
- API key required for protected endpoints via `x-api-key` over HTTPS
- Performance fee capped at 30% on-chain (cannot be raised by anyone)
- CPI destinations validated to prevent malicious token theft
- `.gitignore` excludes `.env`, keypair files, build artifacts

## Changelog

### v1.2.0 (Current)
- ✅ **RWA Integration (TZ Point 7)** — Real World Assets module
  - Tokenized treasuries (Ondo Finance integration)
  - Real estate tokens (RealT integration)
  - Private credit (Centrifuge/Maple)
  - Energy/ESG projects (Powerledger)
  - Suitability scoring based on risk profile
- ✅ **TradFi Integration (TZ Point 7)** — Traditional finance connectivity
  - Plaid bank account linking
  - Alpaca Markets brokerage integration
  - High-yield savings comparison
  - Treasury yield benchmarking
  - DeFi vs TradFi yield comparison engine
- ✅ **HSM Security (TZ Point 5)** — Enterprise-grade key management
  - HashiCorp Vault Ed25519 signing
  - AWS KMS support
  - GCP KMS support
  - Azure Key Vault support
  - Private keys never leave HSM
- ✅ **RWA Dashboard UI** — New "Real World Assets" tab in dashboard
  - Treasury products display
  - Real estate property listings
  - Energy/ESG project explorer
  - TradFi yield comparison
  - Risk-adjusted recommendations

### v1.1.0
- ✅ Added protocol treasury (PDA-based fee collection)
- ✅ Added performance fee mechanism (10% default, 30% max)
- ✅ Added auto-compound (enabled by default)
- ✅ Added APY calculation engine (trailing 7d/30d/all-time)
- ✅ Added USD denomination in API and UI
- ✅ Rewrote Telegram bot with PostgreSQL persistence
- ✅ Added `/status`, `/apy`, `/portfolio` Telegram commands
- ✅ Added analytics tab with benchmark comparison
- ✅ Added onboarding flow for new users
- ✅ Added AI reasoning display in dashboard
- ✅ Mobile-responsive UI
- ✅ `ENABLE_REAL_CPI=true` by default
- ✅ Pre-seeded ML training data for instant bootstrap
- ✅ Detailed health check (DB + RPC + agent)
- ✅ Real-world use case landing sections (Treasury, Personal, Institutional)

### v1.0.0
- Initial release with core vault management
- Agent loop with MPT + ML optimization
- On-chain decisions, circuit breaker, CPI whitelist

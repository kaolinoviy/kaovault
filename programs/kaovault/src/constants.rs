

pub const CONFIDENCE_THRESHOLD: u8 = 60;
pub const VOLATILITY_SAFE_THRESHOLD: u8 = 80;
pub const MIN_DECISION_INTERVAL_SLOTS: u64 = 2_100; // ~15 min at 2.5 slots/s
pub const MAX_BPS: u32 = 10_000;
pub const MAX_CPI_LAMPORTS_PER_IX: u64 = 50_000_000_000; // 50 SOL cap
pub const MAX_CPI_PER_DECISION: u8 = 5;
pub const MAX_VALUE_DELTA_BPS: u64 = 2_000; // 20% max change per call

pub const VAULT_SEED: &[u8] = b"vault_v1";
pub const AGENT_SEED: &[u8] = b"agent_v1";
pub const DECISION_SEED: &[u8] = b"decision_v1";
pub const TREASURY_SEED: &[u8] = b"treasury_v1";

// lp share token seed — one mint per vault
pub const LP_MINT_SEED: &[u8] = b"lp_mint_v1";

// governance seeds
pub const GOVERNANCE_SEED: &[u8] = b"governance_v1";
pub const PROPOSAL_SEED: &[u8] = b"proposal_v1";
pub const VOTE_SEED: &[u8] = b"vote_v1";
pub const KAO_MINT_SEED: &[u8] = b"kao_mint";

// insurance seeds
pub const INSURANCE_SEED: &[u8] = b"insurance_v1";
pub const INSURANCE_VAULT_SEED: &[u8] = b"insurance_vault_v1";
pub const INSURANCE_TOKEN_SEED: &[u8] = b"insurance_token_v1";
pub const INSURANCE_TOKEN_ACCOUNT_SEED: &[u8] = b"insurance_token_account_v1";
pub const CLAIM_SEED: &[u8] = b"claim_v1";

pub const DEFAULT_PERFORMANCE_FEE_BPS: u16 = 1_000;  // 10%
pub const MAX_PERFORMANCE_FEE_BPS: u16 = 3_000;      // 30% max
pub const MIN_PROFIT_FOR_FEE: u64 = 100_000;         // skip fee below 0.0001 sol (dust)
pub const MAX_VAULTS_PER_USER: u8 = 3;
pub const AUTO_COMPOUND_MIN_LAMPORTS: u64 = 1_000_000; // don't compound below 0.001 sol

pub const JUPITER_PROGRAM_ID: &str = "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4";
pub const MARINADE_PROGRAM_ID: &str = "MarBmsSgKXdrN1egZf5sqe1TMai9K1rChYNDJgjq7aD";
pub const MARGINFI_PROGRAM_ID: &str = "MFv2hWf31Z9kbCa1snEPYctwafyhdKBPbZR5RGLP7aS";
pub const KAMINO_LEND_PROGRAM_ID: &str = "KLend2g3cP87zes8Gm2bRjtjNk84CBhMkXKp9eU1vLX";

// pyth sol/usd feed addresses
pub const PYTH_SOL_USD_FEED_DEVNET: &str = "J83w4HKfqxwcq3BEMMkPFSppX3gqekLyLJBexebFVkix";
pub const PYTH_SOL_USD_FEED_MAINNET: &str = "H6ARHf6YXhGYeQfUzQNGk6rDNnLBQKrenN712K4AQJEG";
pub const PYTH_MAX_STALENESS_SECONDS: u64 = 120; // 2 min

use anchor_lang::prelude::*;

pub const CONFIDENCE_THRESHOLD: u8 = 60;
pub const VOLATILITY_SAFE_THRESHOLD: u8 = 80;
// FIX: Decreased to 2100 to prevent python agent timing issues (race condition)
pub const MIN_DECISION_INTERVAL_SLOTS: u64 = 2_100;
pub const MAX_BPS: u32 = 10_000;
pub const MAX_CPI_LAMPORTS_PER_IX: u64 = 50_000_000_000; // 50 SOL hard cap
pub const MAX_CPI_PER_DECISION: u8 = 5;
pub const MAX_VALUE_DELTA_BPS: u64 = 2_000; // 20% max change per update_vault_value call

pub const VAULT_SEED: &[u8] = b"vault_v1";
pub const AGENT_SEED: &[u8] = b"agent_v1";
pub const DECISION_SEED: &[u8] = b"decision_v1";
pub const TREASURY_SEED: &[u8] = b"treasury_v1";

/// Performance fee: 10% of realized profit (1000 bps)
pub const DEFAULT_PERFORMANCE_FEE_BPS: u16 = 1_000;
/// Maximum performance fee: 30%
pub const MAX_PERFORMANCE_FEE_BPS: u16 = 3_000;
/// Minimum profit in lamports before fee is charged (avoid dust)
pub const MIN_PROFIT_FOR_FEE: u64 = 100_000; // 0.0001 SOL
/// Maximum vaults per user
pub const MAX_VAULTS_PER_USER: u8 = 3;
/// Auto-compound minimum threshold: only compound if yield > 0.001 SOL
pub const AUTO_COMPOUND_MIN_LAMPORTS: u64 = 1_000_000;

pub const JUPITER_PROGRAM_ID: &str = "JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4";
pub const MARINADE_PROGRAM_ID: &str = "MarBmsSgKXdrN1egZf5sqe1TMai9K1rChYNDJgjq7aD";
pub const MARGINFI_PROGRAM_ID: &str = "MFv2hWf31Z9kbCa1snEPYctwafyhdKBPbZR5RGLP7aS";
pub const KAMINO_LEND_PROGRAM_ID: &str = "KLend2g3cP87zes8Gm2bRjtjNk84CBhMkXKp9eU1vLX";

pub const PYTH_SOL_USD_FEED: &str = "J83w4HKfqxwcq3BEMMkPFSppX3gqekLyLJBexebFVkix";
pub const PYTH_MAX_STALENESS_SECONDS: u64 = 120; // 2 minutes

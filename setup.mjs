/**
 * KaoVault Protocol — Full Deployment Setup Script
 *
 * Initializes all on-chain protocol accounts in the correct dependency order:
 *   1. Register AI agent   (register_agent)
 *   2. Initialize treasury (init_treasury)
 *   3. Initialize governance + mint KAO token (initialize_governance)
 *   4. Initialize insurance / SAFU fund (initialize_insurance_fund)
 *
 * Run once after `anchor deploy`:
 *   SOLANA_NETWORK=devnet AGENT_PUBKEY=<pubkey> node setup.mjs
 *
 * All steps are idempotent — already-initialized accounts are skipped.
 */

import * as anchor from "@coral-xyz/anchor";
import {
  PublicKey,
  Keypair,
  SystemProgram,
  SYSVAR_RENT_PUBKEY,
} from "@solana/web3.js";
import { TOKEN_PROGRAM_ID } from "@solana/spl-token";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";

// ─────────────────────────────────────────────────────────────────────────────
// Environment bootstrap
// ─────────────────────────────────────────────────────────────────────────────

const __dirname = path.dirname(fileURLToPath(import.meta.url));

const envPath = path.join(__dirname, ".env");
if (fs.existsSync(envPath)) {
  for (const line of fs.readFileSync(envPath, "utf8").split(/\r?\n/)) {
    if (!line.trim() || line.trim().startsWith("#") || !line.includes("="))
      continue;
    const idx = line.indexOf("=");
    const key = line.slice(0, idx).trim();
    const val = line.slice(idx + 1).trim().replace(/^"|"$/g, "");
    if (!(key in process.env)) process.env[key] = val;
  }
}

if (!process.env.AGENT_PUBKEY) {
  console.error("ERROR: AGENT_PUBKEY not set");
  process.exit(1);
}

// ─────────────────────────────────────────────────────────────────────────────
// Config
// ─────────────────────────────────────────────────────────────────────────────

const PROGRAM_ID = new PublicKey(
  process.env.PROGRAM_ID || "7ecQJ2tCBJ72wNswxjdexWoin2p3nu7y4totC2Ve3SsX"
);
const AGENT_PUBKEY  = new PublicKey(process.env.AGENT_PUBKEY);
const NETWORK       = process.env.SOLANA_NETWORK || "devnet";

// Pyth SOL/USD price feed — network-specific
const PYTH_SOL_FEED = new PublicKey(
  NETWORK === "mainnet-beta"
    ? "H6ARHf6YXhGYeQfUzQNGk6rDNnLBQKrenN712K4AQJEG"
    : "J83w4HKfqxwcq3BEMMkPFSppX3gqekLyLJBexebFVkix"
);

const heliusBase =
  NETWORK === "mainnet-beta"
    ? "https://mainnet.helius-rpc.com"
    : "https://devnet.helius-rpc.com";
const RPC = process.env.HELIUS_API_KEY
  ? `${heliusBase}/?api-key=${process.env.HELIUS_API_KEY}`
  : process.env.RPC_URL || "https://api.devnet.solana.com";

// ─────────────────────────────────────────────────────────────────────────────
// PDA derivation helpers (must match program constants exactly)
// ─────────────────────────────────────────────────────────────────────────────

function deriveAgentPda()        { return PublicKey.findProgramAddressSync([Buffer.from("agent_v1")],                     PROGRAM_ID); }
function deriveTreasuryPda()     { return PublicKey.findProgramAddressSync([Buffer.from("treasury_v1")],                   PROGRAM_ID); }
function deriveGovernancePda()   { return PublicKey.findProgramAddressSync([Buffer.from("governance_v1")],                 PROGRAM_ID); }
function deriveKaoMintPda()      { return PublicKey.findProgramAddressSync([Buffer.from("kao_mint")],                      PROGRAM_ID); }
function deriveInsurancePda()    { return PublicKey.findProgramAddressSync([Buffer.from("insurance_v1")],                  PROGRAM_ID); }
function deriveInsVaultPda()     { return PublicKey.findProgramAddressSync([Buffer.from("insurance_vault_v1")],            PROGRAM_ID); }
function deriveInsTokenMint()    { return PublicKey.findProgramAddressSync([Buffer.from("insurance_token_v1")],            PROGRAM_ID); }
function deriveInsTokenAccount() { return PublicKey.findProgramAddressSync([Buffer.from("insurance_token_account_v1")],   PROGRAM_ID); }

// ─────────────────────────────────────────────────────────────────────────────
// Helpers
// ─────────────────────────────────────────────────────────────────────────────

const EXPLORER = `https://explorer.solana.com/tx/{tx}?cluster=${encodeURIComponent(NETWORK)}`;

function explorerLink(tx) {
  return EXPLORER.replace("{tx}", tx);
}

async function accountExists(connection, pda) {
  const info = await connection.getAccountInfo(pda);
  return info !== null;
}

// ─────────────────────────────────────────────────────────────────────────────
// Step 1 — Register AI agent
// ─────────────────────────────────────────────────────────────────────────────

async function step1_registerAgent(program, authority) {
  const [agentPda] = deriveAgentPda();
  console.log("\n[1/4] Agent PDA:", agentPda.toBase58());

  if (await accountExists(program.provider.connection, agentPda)) {
    const s = await program.account.agentState.fetch(agentPda);
    console.log("  ✓ Already registered. isActive:", s.isActive,
                " | pythFeed:", s.pythSolFeed.toBase58());
    return;
  }

  console.log("  → Registering agent...");
  console.log("    agent_pubkey:", AGENT_PUBKEY.toBase58());
  console.log("    pyth_feed:   ", PYTH_SOL_FEED.toBase58(), `(${NETWORK})`);

  const tx = await program.methods
    .registerAgent(AGENT_PUBKEY, PYTH_SOL_FEED)
    .accounts({
      agentState:    agentPda,
      authority:     authority.publicKey,
      systemProgram: SystemProgram.programId,
    })
    .rpc();

  console.log("  ✓ Agent registered. TX:", explorerLink(tx));
}

// ─────────────────────────────────────────────────────────────────────────────
// Step 2 — Initialize protocol treasury
// ─────────────────────────────────────────────────────────────────────────────

async function step2_initTreasury(program, authority) {
  const [treasuryPda] = deriveTreasuryPda();
  console.log("\n[2/4] Treasury PDA:", treasuryPda.toBase58());

  if (await accountExists(program.provider.connection, treasuryPda)) {
    const t = await program.account.treasuryState.fetch(treasuryPda);
    console.log("  ✓ Already initialized. authority:", t.authority.toBase58());
    return;
  }

  console.log("  → Initializing treasury...");

  const tx = await program.methods
    .initTreasury()
    .accounts({
      treasuryState: treasuryPda,
      authority:     authority.publicKey,
      systemProgram: SystemProgram.programId,
    })
    .rpc();

  console.log("  ✓ Treasury initialized. TX:", explorerLink(tx));
}

// ─────────────────────────────────────────────────────────────────────────────
// Step 3 — Initialize governance + KAO mint
// ─────────────────────────────────────────────────────────────────────────────

async function step3_initGovernance(program, authority) {
  const [governancePda] = deriveGovernancePda();
  const [kaoMintPda]    = deriveKaoMintPda();
  console.log("\n[3/4] Governance PDA:", governancePda.toBase58());
  console.log("      KAO Mint PDA:  ", kaoMintPda.toBase58());

  if (await accountExists(program.provider.connection, governancePda)) {
    const g = await program.account.governanceState.fetch(governancePda);
    console.log("  ✓ Already initialized. kao_mint:", g.kaoMint.toBase58());
    return;
  }

  // Team vesting: 30% of 100M KAO = 30M, 4-year vest with 1-year cliff
  // Adjust beneficiary addresses as needed — these are set to authority for bootstrap
  const now = Math.floor(Date.now() / 1000);
  const ONE_YEAR  = 365 * 24 * 3600;
  const FOUR_YEAR = 4 * ONE_YEAR;
  const KAO_DECIMALS = 1_000_000_000n; // 9 decimals

  const teamVesting = [
    {
      beneficiary:              authority.publicKey,
      totalAmount:              new anchor.BN(30_000_000n * KAO_DECIMALS + ""),
      cliffSeconds:             new anchor.BN(ONE_YEAR),
      vestingDurationSeconds:   new anchor.BN(FOUR_YEAR),
      startTimestamp:           new anchor.BN(now),
    },
  ];

  console.log("  → Initializing governance (KAO token + DAO)...");
  console.log("    total_supply: 100,000,000 KAO");
  console.log("    voting_period: 7 days | quorum: 40% | approval: 60%");

  const tx = await program.methods
    .initializeGovernance(teamVesting)
    .accounts({
      governanceState: governancePda,
      kaoMint:         kaoMintPda,
      authority:       authority.publicKey,
      tokenProgram:    TOKEN_PROGRAM_ID,
      systemProgram:   SystemProgram.programId,
      rent:            SYSVAR_RENT_PUBKEY,
    })
    .rpc();

  console.log("  ✓ Governance initialized. TX:", explorerLink(tx));
}

// ─────────────────────────────────────────────────────────────────────────────
// Step 4 — Initialize insurance / SAFU fund
// ─────────────────────────────────────────────────────────────────────────────

async function step4_initInsurance(program, authority) {
  const [insurancePda]      = deriveInsurancePda();
  const [insVaultPda]       = deriveInsVaultPda();
  const [insTokenMintPda]   = deriveInsTokenMint();
  const [insTokenAccountPda]= deriveInsTokenAccount();

  console.log("\n[4/4] Insurance Fund PDA:", insurancePda.toBase58());

  if (await accountExists(program.provider.connection, insurancePda)) {
    const f = await program.account.insuranceFund.fetch(insurancePda);
    console.log("  ✓ Already initialized. isActive:", f.isActive,
                " | totalCapital:", f.totalCapital.toNumber(), "lamports");
    return;
  }

  // Insurance council: 5 members, require 3 approvals for any payout.
  // For initial setup we use authority for all 5 slots.
  // IMPORTANT: replace these with real multisig members before mainnet.
  const councilMembers = [
    authority.publicKey,
    authority.publicKey,
    authority.publicKey,
    authority.publicKey,
    authority.publicKey,
  ];

  console.log("  → Initializing insurance fund...");
  console.log("  ⚠  Council members all set to authority. Change before mainnet!");

  const tx = await program.methods
    .initializeInsuranceFund(councilMembers)
    .accounts({
      insuranceFund:         insurancePda,
      insuranceVault:        insVaultPda,
      insuranceTokenMint:    insTokenMintPda,
      insuranceTokenAccount: insTokenAccountPda,
      authority:             authority.publicKey,
      tokenProgram:          TOKEN_PROGRAM_ID,
      systemProgram:         SystemProgram.programId,
      rent:                  SYSVAR_RENT_PUBKEY,
    })
    .rpc();

  console.log("  ✓ Insurance fund initialized. TX:", explorerLink(tx));
}

// ─────────────────────────────────────────────────────────────────────────────
// Main
// ─────────────────────────────────────────────────────────────────────────────

async function main() {
  const connection = new anchor.web3.Connection(RPC, "confirmed");

  const kpPath =
    process.env.AUTHORITY_KEYPAIR_PATH ||
    path.join(
      process.env.USERPROFILE || process.env.HOME || ".",
      ".config", "solana", "id.json"
    );

  if (!fs.existsSync(kpPath)) {
    console.error(`ERROR: keypair not found at ${kpPath}`);
    process.exit(1);
  }

  const authority = Keypair.fromSecretKey(
    Uint8Array.from(JSON.parse(fs.readFileSync(kpPath, "utf8")))
  );

  const balanceSol = (await connection.getBalance(authority.publicKey)) / 1e9;
  console.log("═══════════════════════════════════════════════════════════");
  console.log("  KaoVault Protocol — Deployment Setup");
  console.log("═══════════════════════════════════════════════════════════");
  console.log("  Network:   ", NETWORK);
  console.log("  Program:   ", PROGRAM_ID.toBase58());
  console.log("  Authority: ", authority.publicKey.toBase58());
  console.log("  Balance:   ", balanceSol.toFixed(4), "SOL");

  if (balanceSol < 0.5) {
    console.error(
      `\nERROR: Insufficient balance (${balanceSol} SOL). Need at least 0.5 SOL for account rent.`
    );
    process.exit(1);
  }

  const wallet   = new anchor.Wallet(authority);
  const provider = new anchor.AnchorProvider(connection, wallet, {
    commitment: "confirmed",
    preflightCommitment: "confirmed",
  });
  anchor.setProvider(provider);

  const idlPath = path.join(__dirname, "target", "idl", "kaovault.json");
  if (!fs.existsSync(idlPath)) {
    console.error(`ERROR: IDL not found at ${idlPath}. Run 'anchor build' first.`);
    process.exit(1);
  }
  const idl     = JSON.parse(fs.readFileSync(idlPath, "utf8"));
  const program = new anchor.Program(idl, provider);

  try {
    await step1_registerAgent(program, authority);
    await step2_initTreasury(program, authority);
    await step3_initGovernance(program, authority);
    await step4_initInsurance(program, authority);
  } catch (err) {
    console.error("\n✗ Setup failed:", err.message || err);
    if (err.logs) {
      console.error("  Program logs:");
      for (const l of err.logs) console.error("  ", l);
    }
    process.exit(1);
  }

  console.log("\n═══════════════════════════════════════════════════════════");
  console.log("  ✓ Protocol setup complete!");
  console.log("  Next steps:");
  console.log("    1. Start the agent:    docker compose up agent");
  console.log("    2. Start the frontend: docker compose up frontend");
  console.log("    3. Distribute KAO:     set AGENT_PUBKEY in .env and run");
  console.log("       the KAO distribution script or use the Governance page.");
  console.log("═══════════════════════════════════════════════════════════\n");
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});

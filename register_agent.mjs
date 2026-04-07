import * as anchor from "@coral-xyz/anchor";
import { PublicKey, Keypair } from "@solana/web3.js";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

const envPath = path.join(__dirname, ".env");
if (fs.existsSync(envPath)) {
  const envRaw = fs.readFileSync(envPath, "utf8");
  for (const line of envRaw.split(/\r?\n/)) {
    if (!line || line.trim().startsWith("#") || !line.includes("=")) continue;
    const idx = line.indexOf("=");
    const key = line.slice(0, idx).trim();
    const value = line.slice(idx + 1).trim().replace(/^"|"$/g, "");
    if (!(key in process.env)) process.env[key] = value;
  }
}

if (!process.env.AGENT_PUBKEY) {
  console.error("ERROR: AGENT_PUBKEY not set in .env");
  process.exit(1);
}

const PROGRAM_ID = new PublicKey(process.env.PROGRAM_ID || "7ecQJ2tCBJ72wNswxjdexWoin2p3nu7y4totC2Ve3SsX");
const AGENT_PUBKEY = new PublicKey(process.env.AGENT_PUBKEY);
const SOLANA_NETWORK = process.env.SOLANA_NETWORK || "devnet";

// Pyth SOL/USD price feed — network-specific
// Source: https://pyth.network/developers/price-feed-ids
const PYTH_SOL_FEED = new PublicKey(
  SOLANA_NETWORK === "mainnet-beta"
    ? "H6ARHf6YXhGYeQfUzQNGk6rDNnLBQKrenN712K4AQJEG"  // mainnet-beta
    : "J83w4HKfqxwcq3BEMMkPFSppX3gqekLyLJBexebFVkix"  // devnet
);
const heliusBase = SOLANA_NETWORK === "mainnet-beta"
  ? "https://mainnet.helius-rpc.com"
  : "https://devnet.helius-rpc.com";
const RPC = process.env.HELIUS_API_KEY
  ? `${heliusBase}/?api-key=${process.env.HELIUS_API_KEY}`
  : (process.env.RPC_URL || "https://api.devnet.solana.com");

async function main() {
  const connection = new anchor.web3.Connection(RPC, "confirmed");

  const kpPath = process.env.AUTHORITY_KEYPAIR_PATH
    || path.join(process.env.USERPROFILE || process.env.HOME || ".", ".config", "solana", "id.json");
  const kpData = JSON.parse(fs.readFileSync(kpPath, "utf8"));
  const authority = Keypair.fromSecretKey(Uint8Array.from(kpData));

  console.log("Authority:", authority.publicKey.toBase58());
  console.log("Balance:", await connection.getBalance(authority.publicKey) / 1e9, "SOL");

  const wallet = new anchor.Wallet(authority);
  const provider = new anchor.AnchorProvider(connection, wallet, { commitment: "confirmed" });
  anchor.setProvider(provider);

  const idlPath = path.join(__dirname, "target", "idl", "kaovault.json");
  const idl = JSON.parse(fs.readFileSync(idlPath, "utf8"));

  const program = new anchor.Program(idl, provider);

  const [agentPda] = PublicKey.findProgramAddressSync(
    [Buffer.from("agent_v1")],
    PROGRAM_ID
  );
  console.log("Agent PDA:", agentPda.toBase58());

  // Check if already registered
  try {
    const existing = await program.account.agentState.fetch(agentPda);
    console.log("Agent already registered! Active:", existing.isActive);
    return;
  } catch (_) {
    console.log("Registering agent...");
  }

  console.log("Pyth SOL/USD feed:", PYTH_SOL_FEED.toBase58(), `(${SOLANA_NETWORK})`);

  const tx = await program.methods
    .registerAgent(AGENT_PUBKEY, PYTH_SOL_FEED)
    .accounts({
      agentState: agentPda,
      authority: authority.publicKey,
      systemProgram: anchor.web3.SystemProgram.programId,
    })
    .rpc();

  console.log("SUCCESS! TX:", tx);
  console.log("Explorer: https://explorer.solana.com/tx/" + tx + "?cluster=" + encodeURIComponent(SOLANA_NETWORK));
}

main().catch(console.error);

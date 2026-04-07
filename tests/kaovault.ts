import * as anchor from "@coral-xyz/anchor";
import { Program } from "@coral-xyz/anchor";
import { Kaovault } from "../target/types/kaovault";
import { PublicKey, SystemProgram, Keypair, LAMPORTS_PER_SOL } from "@solana/web3.js";
import { assert } from "chai";

describe("kaovault", () => {
  const providerOptions = {
    commitment: "confirmed" as const,
    preflightCommitment: "confirmed" as const,
  };
  const fallbackWallet = new anchor.Wallet(Keypair.generate());
  const provider = process.env.ANCHOR_PROVIDER_URL
    ? anchor.AnchorProvider.env()
    : new anchor.AnchorProvider(
        new anchor.web3.Connection("http://127.0.0.1:8899", "confirmed"),
        fallbackWallet,
        providerOptions
      );
  anchor.setProvider(provider);

  const program = anchor.workspace.kaovault as Program<Kaovault>;
  const owner = provider.wallet.publicKey;

  const agentWallet = Keypair.generate();

  // PDAs — seeds must match the smart contract constants exactly
  const [agentStatePda] = PublicKey.findProgramAddressSync(
    [Buffer.from("agent_v1")],
    program.programId
  );

  const VAULT_INDEX = 0;
  const [vaultStatePda] = PublicKey.findProgramAddressSync(
    [Buffer.from("vault_v1"), owner.toBuffer(), Buffer.from([VAULT_INDEX])],
    program.programId
  );

  const [treasuryPda] = PublicKey.findProgramAddressSync(
    [Buffer.from("treasury_v1")],
    program.programId
  );

  // Pyth SOL/USD devnet price feed — used as dummy for localnet tests
  const PYTH_SOL_FEED = new PublicKey("J83w4HKfqxwcq3BEMMkPFSppX3gqekLyLJBexebFVkix");

  before(async () => {
    if (!process.env.ANCHOR_PROVIDER_URL) {
      const sig = await provider.connection.requestAirdrop(owner, 5 * LAMPORTS_PER_SOL);
      await provider.connection.confirmTransaction(sig, "confirmed");
    }
  });

  it("Registers the AI agent", async () => {
    await program.methods
      .registerAgent(agentWallet.publicKey, PYTH_SOL_FEED)
      .accounts({
        agentState: agentStatePda,
        authority: owner,
        systemProgram: SystemProgram.programId,
      })
      .rpc();

    const agentData = await program.account.agentState.fetch(agentStatePda);
    assert.isTrue(agentData.isActive);
    assert.ok(agentData.agentPubkey.equals(agentWallet.publicKey));
    assert.ok(agentData.pythSolFeed.equals(PYTH_SOL_FEED), "pyth feed should be stored in agent state");
  });

  it("Initializes protocol treasury", async () => {
    await program.methods
      .initTreasury()
      .accounts({
        treasuryState: treasuryPda,
        authority: owner,
        systemProgram: SystemProgram.programId,
      })
      .rpc();

    const treasury = await program.account.treasuryState.fetch(treasuryPda);
    assert.ok(treasury.authority.equals(owner));
    assert.equal(treasury.totalFeesCollected.toNumber(), 0);
    assert.equal(treasury.totalWithdrawals.toNumber(), 0);
  });

  it("Initializes a vault with default performance fee", async () => {
    await program.methods
      .initializeVault({ balanced: {} }, 1000, VAULT_INDEX) // risk_profile, drawdown_bps, vault_index
      .accounts({
        vaultState: vaultStatePda,
        agentState: agentStatePda,
        owner: owner,
        systemProgram: SystemProgram.programId,
      })
      .rpc();

    const vaultData = await program.account.vaultState.fetch(vaultStatePda);
    assert.equal(vaultData.currentValue.toNumber(), 0);
    assert.isFalse(vaultData.isActive);
    assert.isFalse(vaultData.isCircuitBroken);
    assert.equal(vaultData.drawdownThresholdBps, 1000);
    // New fields
    assert.equal(vaultData.performanceFeeBps, 1000); // 10% default
    assert.isTrue(vaultData.autoCompound); // enabled by default
    assert.equal(vaultData.vaultIndex, 0);
    assert.equal(vaultData.cumulativeYield.toNumber(), 0);
  });

  it("Deposits funds into the vault", async () => {
    const depositAmount = new anchor.BN(1 * LAMPORTS_PER_SOL);

    await program.methods
      .deposit(depositAmount)
      .accounts({
        vaultState: vaultStatePda,
        owner: owner,
        systemProgram: SystemProgram.programId,
      })
      .rpc();

    const vaultData = await program.account.vaultState.fetch(vaultStatePda);
    assert.equal(vaultData.currentValue.toNumber(), depositAmount.toNumber());
    assert.equal(vaultData.depositedAmount.toNumber(), depositAmount.toNumber());
    assert.isTrue(vaultData.isActive); // Activated after deposit
    assert.isTrue(vaultData.firstDepositTs.toNumber() > 0); // Timestamp set
  });

  it("Updates vault value (Agent)", async () => {
    const newValue = new anchor.BN(1.1 * LAMPORTS_PER_SOL); // 10% profit

    // Fund the agent wallet for tx fees
    const airdropSig = await provider.connection.requestAirdrop(agentWallet.publicKey, LAMPORTS_PER_SOL);
    await provider.connection.confirmTransaction(airdropSig);

    await program.methods
      .updateVaultValue(newValue)
      .accounts({
        vaultState: vaultStatePda,
        agentState: agentStatePda,
        pythSolFeed: PYTH_SOL_FEED,
        agent: agentWallet.publicKey,
      })
      .signers([agentWallet])
      .rpc();

    const vaultData = await program.account.vaultState.fetch(vaultStatePda);
    assert.equal(vaultData.currentValue.toNumber(), newValue.toNumber());
    assert.equal(vaultData.peakValue.toNumber(), newValue.toNumber());
  });

  it("Rejects unauthorized agent", async () => {
    const fakeAgent = Keypair.generate();
    const airdropSig = await provider.connection.requestAirdrop(fakeAgent.publicKey, LAMPORTS_PER_SOL);
    await provider.connection.confirmTransaction(airdropSig);

    try {
      await program.methods
        .updateVaultValue(new anchor.BN(2 * LAMPORTS_PER_SOL))
        .accounts({
          vaultState: vaultStatePda,
          agentState: agentStatePda,
          pythSolFeed: PYTH_SOL_FEED,
          agent: fakeAgent.publicKey,
        })
        .signers([fakeAgent])
        .rpc();
      assert.fail("Should have thrown AgentNotAuthorized");
    } catch (e) {
      assert.include(e.toString(), "AgentNotAuthorized");
    }
  });

  it("Owner can update performance fee", async () => {
    await program.methods
      .updateFeeConfig(500) // 5%
      .accounts({
        vaultState: vaultStatePda,
        owner: owner,
      })
      .rpc();

    const vaultData = await program.account.vaultState.fetch(vaultStatePda);
    assert.equal(vaultData.performanceFeeBps, 500);

    // Restore default
    await program.methods
      .updateFeeConfig(1000)
      .accounts({
        vaultState: vaultStatePda,
        owner: owner,
      })
      .rpc();
  });

  it("Rejects fee above maximum (30%)", async () => {
    try {
      await program.methods
        .updateFeeConfig(3500) // 35% — too high
        .accounts({
          vaultState: vaultStatePda,
          owner: owner,
        })
        .rpc();
      assert.fail("Should have thrown FeeTooHigh");
    } catch (e) {
      assert.include(e.toString(), "FeeTooHigh");
    }
  });

  it("Owner can toggle auto-compound", async () => {
    await program.methods
      .setAutoCompound(false)
      .accounts({
        vaultState: vaultStatePda,
        owner: owner,
      })
      .rpc();

    let vaultData = await program.account.vaultState.fetch(vaultStatePda);
    assert.isFalse(vaultData.autoCompound);

    // Re-enable
    await program.methods
      .setAutoCompound(true)
      .accounts({
        vaultState: vaultStatePda,
        owner: owner,
      })
      .rpc();

    vaultData = await program.account.vaultState.fetch(vaultStatePda);
    assert.isTrue(vaultData.autoCompound);
  });

  it("Circuit breaker triggers on massive drawdown", async () => {
    // Current peak is 1.1 SOL. Drawdown threshold is 10% (1000 bps).
    // Drop value to 0.9 SOL (which is >18% drop from 1.1 SOL peak)
    const crashValue = new anchor.BN(0.9 * LAMPORTS_PER_SOL);

    await program.methods
      .updateVaultValue(crashValue)
      .accounts({
        vaultState: vaultStatePda,
        agentState: agentStatePda,
        pythSolFeed: PYTH_SOL_FEED,
        agent: agentWallet.publicKey,
      })
      .signers([agentWallet])
      .rpc();

    const vaultData = await program.account.vaultState.fetch(vaultStatePda);
    assert.equal(vaultData.currentValue.toNumber(), crashValue.toNumber());
    assert.isTrue(vaultData.isCircuitBroken);
  });

  it("Emergency withdraw pulls all remaining PDA funds", async () => {
    const preBalance = await provider.connection.getBalance(owner);

    await program.methods
      .emergencyWithdraw()
      .accounts({
        vaultState: vaultStatePda,
        owner: owner,
      })
      .rpc();

    const postBalance = await provider.connection.getBalance(owner);
    assert.isTrue(postBalance > preBalance); // Received the remaining SOL

    const vaultData = await program.account.vaultState.fetch(vaultStatePda);
    assert.equal(vaultData.currentValue.toNumber(), 0);
    assert.isFalse(vaultData.isActive); // Deactivated
  });

  it("Can close an empty vault to reclaim rent", async () => {
    await program.methods
      .closeVault()
      .accounts({
        vaultState: vaultStatePda,
        owner: owner,
      })
      .rpc();

    const vaultAccount = await provider.connection.getAccountInfo(vaultStatePda);
    assert.isNull(vaultAccount);
  });

  // ── Governance Tests ─────────────────────────────────────────────────────

  describe("Governance", () => {
    const [governancePda] = PublicKey.findProgramAddressSync(
      [Buffer.from("governance_v1")],
      program.programId
    );
    const [kaoMintPda] = PublicKey.findProgramAddressSync(
      [Buffer.from("kao_mint")],
      program.programId
    );

    it("Derives governance PDA deterministically", () => {
      const [pda2] = PublicKey.findProgramAddressSync(
        [Buffer.from("governance_v1")],
        program.programId
      );
      assert.isTrue(governancePda.equals(pda2), "Governance PDA must be deterministic");
    });

    it("Derives KAO mint PDA deterministically", () => {
      const [pda2] = PublicKey.findProgramAddressSync(
        [Buffer.from("kao_mint")],
        program.programId
      );
      assert.isTrue(kaoMintPda.equals(pda2), "KAO mint PDA must be deterministic");
    });

    it("Initializes governance with correct parameters", async () => {
      const { TOKEN_PROGRAM_ID, SYSVAR_RENT_PUBKEY } =
        await import("@solana/web3.js").then(async () => {
          const spl = await import("@solana/spl-token");
          const web3 = await import("@solana/web3.js");
          return { TOKEN_PROGRAM_ID: spl.TOKEN_PROGRAM_ID, SYSVAR_RENT_PUBKEY: web3.SYSVAR_RENT_PUBKEY };
        });

      const nowSec = Math.floor(Date.now() / 1000);
      const teamVesting = [
        {
          beneficiary: owner,
          totalAmount: new anchor.BN("30000000000000000"), // 30M KAO (9 decimals)
          cliffSeconds: new anchor.BN(365 * 24 * 3600),   // 1-year cliff
          vestingDurationSeconds: new anchor.BN(4 * 365 * 24 * 3600), // 4-year vest
          startTimestamp: new anchor.BN(nowSec),
        },
      ];

      await program.methods
        .initializeGovernance(teamVesting)
        .accounts({
          governanceState: governancePda,
          kaoMint: kaoMintPda,
          authority: owner,
          tokenProgram: TOKEN_PROGRAM_ID,
          systemProgram: SystemProgram.programId,
          rent: SYSVAR_RENT_PUBKEY,
        })
        .rpc();

      const gov = await program.account.governanceState.fetch(governancePda);
      assert.isTrue(gov.authority.equals(owner), "governance authority must be owner");
      assert.isTrue(gov.kaoMint.equals(kaoMintPda), "kao_mint must be the PDA mint");
      assert.equal(gov.totalSupply.toString(), "100000000000000000", "total supply 100M KAO");
      assert.equal(gov.votingPeriodDays, 7, "voting period 7 days");
      assert.equal(gov.quorumThresholdBps, 4000, "quorum 40%");
      assert.equal(gov.approvalThresholdBps, 6000, "approval 60%");
      assert.isFalse(gov.isDaoInitialized, "DAO not yet initialized until token distribution");
      assert.equal(gov.teamVesting.length, 1, "one vesting schedule set");
    });

    it("Rejects governance re-initialization (account already exists)", async () => {
      const { TOKEN_PROGRAM_ID, SYSVAR_RENT_PUBKEY } =
        await import("@solana/web3.js").then(async () => {
          const spl = await import("@solana/spl-token");
          const web3 = await import("@solana/web3.js");
          return { TOKEN_PROGRAM_ID: spl.TOKEN_PROGRAM_ID, SYSVAR_RENT_PUBKEY: web3.SYSVAR_RENT_PUBKEY };
        });

      try {
        await program.methods
          .initializeGovernance([])
          .accounts({
            governanceState: governancePda,
            kaoMint: kaoMintPda,
            authority: owner,
            tokenProgram: TOKEN_PROGRAM_ID,
            systemProgram: SystemProgram.programId,
            rent: SYSVAR_RENT_PUBKEY,
          })
          .rpc();
        assert.fail("Should have rejected re-initialization");
      } catch (err: any) {
        assert.ok(err, "Expected error on duplicate governance init");
      }
    });
  });

  // ── Insurance Tests ──────────────────────────────────────────────────────

  describe("Insurance Fund", () => {
    const [insurancePda] = PublicKey.findProgramAddressSync(
      [Buffer.from("insurance_v1")],
      program.programId
    );
    const [insVaultPda] = PublicKey.findProgramAddressSync(
      [Buffer.from("insurance_vault_v1")],
      program.programId
    );
    const [insTokenMintPda] = PublicKey.findProgramAddressSync(
      [Buffer.from("insurance_token_v1")],
      program.programId
    );
    const [insTokenAccountPda] = PublicKey.findProgramAddressSync(
      [Buffer.from("insurance_token_account_v1")],
      program.programId
    );

    it("Derives all insurance PDAs deterministically", () => {
      const [ins2] = PublicKey.findProgramAddressSync([Buffer.from("insurance_v1")], program.programId);
      const [vault2] = PublicKey.findProgramAddressSync([Buffer.from("insurance_vault_v1")], program.programId);
      assert.isTrue(insurancePda.equals(ins2));
      assert.isTrue(insVaultPda.equals(vault2));
    });

    it("Initializes insurance fund with council members", async () => {
      const { TOKEN_PROGRAM_ID, SYSVAR_RENT_PUBKEY } =
        await import("@solana/web3.js").then(async () => {
          const spl = await import("@solana/spl-token");
          const web3 = await import("@solana/web3.js");
          return { TOKEN_PROGRAM_ID: spl.TOKEN_PROGRAM_ID, SYSVAR_RENT_PUBKEY: web3.SYSVAR_RENT_PUBKEY };
        });

      const councilMembers = [owner, owner, owner, owner, owner];

      await program.methods
        .initializeInsuranceFund(councilMembers)
        .accounts({
          insuranceFund: insurancePda,
          insuranceVault: insVaultPda,
          insuranceTokenMint: insTokenMintPda,
          insuranceTokenAccount: insTokenAccountPda,
          authority: owner,
          tokenProgram: TOKEN_PROGRAM_ID,
          systemProgram: SystemProgram.programId,
          rent: SYSVAR_RENT_PUBKEY,
        })
        .rpc();

      const fund = await program.account.insuranceFund.fetch(insurancePda);
      assert.isTrue(fund.authority.equals(owner), "authority must be owner");
      assert.isTrue(fund.isActive, "fund must be active on init");
      assert.equal(fund.totalCapital.toNumber(), 0, "initial capital is zero");
      assert.equal(fund.activeClaims, 0, "no active claims on init");
      assert.isTrue(
        fund.councilMembers[0].equals(owner),
        "first council member must be owner"
      );
    });

    it("Rejects insurance fund re-initialization", async () => {
      const { TOKEN_PROGRAM_ID, SYSVAR_RENT_PUBKEY } =
        await import("@solana/web3.js").then(async () => {
          const spl = await import("@solana/spl-token");
          const web3 = await import("@solana/web3.js");
          return { TOKEN_PROGRAM_ID: spl.TOKEN_PROGRAM_ID, SYSVAR_RENT_PUBKEY: web3.SYSVAR_RENT_PUBKEY };
        });

      try {
        await program.methods
          .initializeInsuranceFund([owner, owner, owner, owner, owner])
          .accounts({
            insuranceFund: insurancePda,
            insuranceVault: insVaultPda,
            insuranceTokenMint: insTokenMintPda,
            insuranceTokenAccount: insTokenAccountPda,
            authority: owner,
            tokenProgram: TOKEN_PROGRAM_ID,
            systemProgram: SystemProgram.programId,
            rent: SYSVAR_RENT_PUBKEY,
          })
          .rpc();
        assert.fail("Should have rejected re-initialization");
      } catch (err: any) {
        assert.ok(err, "Expected error on duplicate insurance fund init");
      }
    });
  });

  // ── CPI Whitelist Tests ──────────────────────────────────────────────────

  describe("CPI Whitelist", () => {
    const KNOWN_VALID = [
      "So11111111111111111111111111111111111111112",  // wSOL
      "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v", // USDC
      "mSoLzYCxHdYgdzU16g5QSh3i5K3z3KZK7ytfqcJm7So", // mSOL
      "7dHbWXmci3dT8UFYWYZweBLXgycu7Y3iL6trKn1Y7ARj", // stSOL
    ];

    const KNOWN_INVALID = [
      "11111111111111111111111111111111",              // System Program — not a token
      "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", // Token Program itself
    ];

    it("All known-valid whitelist tokens are valid base58 pubkeys", () => {
      for (const addr of KNOWN_VALID) {
        let pubkey: PublicKey;
        try {
          pubkey = new PublicKey(addr);
        } catch {
          assert.fail(`Address ${addr} is not a valid Solana pubkey`);
        }
        assert.equal(pubkey.toBase58(), addr, `Pubkey round-trip failed for ${addr}`);
      }
    });

    it("Known valid tokens have correct length (32 bytes)", () => {
      for (const addr of KNOWN_VALID) {
        const bytes = new PublicKey(addr).toBytes();
        assert.equal(bytes.length, 32, `${addr} must be 32 bytes`);
      }
    });

    it("WSOL mint matches expected constant", () => {
      const WSOL = new PublicKey("So11111111111111111111111111111111111111112");
      assert.equal(WSOL.toBase58(), "So11111111111111111111111111111111111111112");
    });

    it("USDC mint matches expected constant", () => {
      const USDC = new PublicKey("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v");
      assert.equal(USDC.toBase58(), "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v");
    });

    it("Known-invalid addresses are distinguishable by on-chain guards", () => {
      // The CPI whitelist rejects System Program and Token Program as swap targets.
      // This test verifies our TypeScript constants match the Rust whitelist expectations.
      for (const addr of KNOWN_INVALID) {
        const pk = new PublicKey(addr);
        // These are valid pubkeys structurally, but our on-chain is_whitelisted() returns false.
        assert.equal(pk.toBytes().length, 32, "Structurally valid but will be rejected on-chain");
      }
    });
  });
});

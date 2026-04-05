import * as anchor from "@coral-xyz/anchor";
import { Program } from "@coral-xyz/anchor";
import { Kaovault } from "../target/types/kaovault";
import { PublicKey, SystemProgram, Keypair, LAMPORTS_PER_SOL } from "@solana/web3.js";
import { assert } from "chai";

describe("kaovault", () => {
  const provider = anchor.AnchorProvider.env();
  anchor.setProvider(provider);

  const program = anchor.workspace.kaovault as Program<Kaovault>;
  const owner = provider.wallet.publicKey;

  const agentWallet = Keypair.generate();

  // PDAs — seeds must match the smart contract constants exactly
  const [agentStatePda] = PublicKey.findProgramAddressSync(
    [Buffer.from("agent_v1")],
    program.programId
  );

  const [vaultStatePda] = PublicKey.findProgramAddressSync(
    [Buffer.from("vault_v1"), owner.toBuffer()],
    program.programId
  );

  const [treasuryPda] = PublicKey.findProgramAddressSync(
    [Buffer.from("treasury_v1")],
    program.programId
  );

  // Pyth SOL/USD price feed on localnet — dummy for tests
  const PYTH_SOL_FEED = new PublicKey("J83w4HKfqxwcq3BEMMkPFSppX3gqekLyLJBexebFVkix");

  it("Registers the AI agent", async () => {
    await program.methods
      .registerAgent(agentWallet.publicKey)
      .accounts({
        agentState: agentStatePda,
        authority: owner,
        systemProgram: SystemProgram.programId,
      })
      .rpc();

    const agentData = await program.account.agentState.fetch(agentStatePda);
    assert.isTrue(agentData.isActive);
    assert.ok(agentData.agentPubkey.equals(agentWallet.publicKey));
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
      .initializeVault({ balanced: {} }, 1000) // 10% drawdown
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
});

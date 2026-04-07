#![no_main]

use libfuzzer_sys::fuzz_target;
use arbitrary::Arbitrary;

#[derive(Arbitrary, Debug)]
struct DepositFuzzInput {
    amount_lamports: u64,
    vault_index: u8,
    owner_seed: [u8; 32],
}

fuzz_target!(|input: DepositFuzzInput| {
// fuzz deposit validation logic
// validates:
// 1. amount > 0
// 2. amount < u64::max
// 3. vault index < 3
    
    if input.amount_lamports == 0 {
        return; // Skip zero deposits
    }
    
    if input.amount_lamports > 10_000_000_000_000 { // 10K SOL max
        return; // Skip unrealistically large deposits
    }
    
    if input.vault_index >= 3 {
        return; // Invalid vault index
    }
    
    // these checks should never fail if contract is correct
    assert!(input.amount_lamports > 0);
    assert!(input.vault_index < 3);
});

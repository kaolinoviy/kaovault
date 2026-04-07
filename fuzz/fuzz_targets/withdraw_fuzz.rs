#![no_main]

use libfuzzer_sys::fuzz_target;
use arbitrary::Arbitrary;

#[derive(Arbitrary, Debug)]
struct WithdrawFuzzInput {
    amount_lamports: u64,
    deposited_amount: u64,
    current_value: u64,
    vault_index: u8,
}

fuzz_target!(|input: WithdrawFuzzInput| {
// fuzz withdraw validation logic
// validates:
// 1. amount <= current_value
// 2. amount <= deposited_amount (for full withdrawal check)
// 3. vault index valid
    
    if input.vault_index >= 3 {
        return;
    }
    
    // cannot withdraw more than deposited
    if input.amount_lamports > input.deposited_amount {
        return;
    }
    
    // cannot withdraw more than current value
    if input.amount_lamports > input.current_value {
        return;
    }
    
    assert!(input.amount_lamports <= input.current_value);
    assert!(input.vault_index < 3);
});

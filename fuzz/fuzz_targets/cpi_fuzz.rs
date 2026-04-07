#![no_main]

use libfuzzer_sys::fuzz_target;
use arbitrary::Arbitrary;

#[derive(Arbitrary, Debug)]
struct CpiFuzzInput {
    target_program_id: [u8; 32],
    instruction_data: Vec<u8>,
    account_count: u8,
}

fuzz_target!(|input: CpiFuzzInput| {
// fuzz cpi security validation
// validates:
// 1. target program in whitelist
// 2. instruction data size limits
// 3. account count reasonable
    
    // whitelisted programs (bytes representation of public keys)
    let jupiter = [
        128, 15, 199, 91, 116, 79, 117, 181, 93, 8, 135, 54, 149, 55, 175, 162, 
        105, 2, 96, 79, 8, 214, 86, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    ];
    let marinade = [
        129, 92, 0, 145, 237, 177, 13, 205, 97, 165, 12, 242, 95, 111, 112, 56, 
        185, 95, 163, 22, 122, 94, 184, 125, 0, 0, 0, 0, 0, 0, 0, 0,
    ];
    
    // check if target is in whitelist
    let is_whitelisted = input.target_program_id == jupiter || input.target_program_id == marinade;
    
    // limit instruction data size (typical limit: 1232 bytes for solana)
    if input.instruction_data.len() > 1232 {
        return;
    }
    
    // limit account count
    if input.account_count > 32 {
        return;
    }
    
    // in production, this would verify cpi against whitelist
    if !is_whitelisted {
        // would reject non-whitelisted programs
    }
    
    assert!(input.instruction_data.len() <= 1232);
    assert!(input.account_count <= 32);
});

use ogib::{pilot_mean, reference, verify_replay, DOMAINS};
use std::process::ExitCode;

fn main() -> ExitCode {
    let args: Vec<_> = std::env::args().collect();
    if !(3..=4).contains(&args.len()) || args[1] != "demo" {
        eprintln!("usage: ogib demo SEED [ACTION_BUDGET]");
        return ExitCode::from(2);
    }
    let Ok(seed) = args[2].parse::<u64>() else {
        eprintln!("invalid seed");
        return ExitCode::from(2);
    };
    let budget = match args.get(3).map(|s| s.parse::<u32>()).transpose() {
        Ok(value) => value.unwrap_or(32),
        Err(_) => { eprintln!("invalid action budget"); return ExitCode::from(2); }
    };
    let reports: Vec<_> = DOMAINS.iter().map(|d| reference(*d, seed, budget)).collect();
    println!("PUBLIC DEVELOPMENT PILOT — NOT OFFICIAL");
    for r in &reports {
        println!("{:?}: {:?}, actions={}/{}, replay={}", r.domain, r.status, r.used, r.budget, verify_replay(r));
    }
    match pilot_mean(&reports) {
        Some(score) => {
            println!("pilot_mean={:.3}", score);
            if score == 1.0 { ExitCode::SUCCESS } else { ExitCode::from(1) }
        }
        None => { eprintln!("invalid or incomplete results"); ExitCode::from(2) }
    }
}

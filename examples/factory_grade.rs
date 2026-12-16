use ogib::factory::{grade, FrozenDesign, ARTIFACT_LEN, VERSION};
use std::process::ExitCode;

fn decode(s: &str) -> Option<[u8; ARTIFACT_LEN]> {
    if s.len() != ARTIFACT_LEN * 2 { return None; }
    let mut result = [0; ARTIFACT_LEN];
    for (i,pair) in s.as_bytes().chunks_exact(2).enumerate() {
        let high = char::from(pair[0]).to_digit(16)?;
        let low = char::from(pair[1]).to_digit(16)?;
        result[i] = (high*16+low) as u8;
    }
    Some(result)
}
fn main() -> ExitCode {
    let mut args = std::env::args_os().skip(1);
    let Some(arg) = args.next() else { return ExitCode::from(2); };
    if args.next().is_some() { return ExitCode::from(2); }
    let Some(bytes) = arg.to_str().and_then(decode) else {
        println!("{{\"schema\":{},\"passed\":false,\"rejection\":\"format\"}}", VERSION);
        return ExitCode::from(1);
    };
    let frozen = match FrozenDesign::capture(&bytes) {
        Ok(f) => f,
        Err(e) => {
            println!("{{\"schema\":{},\"passed\":false,\"rejection\":\"{}\"}}", VERSION, e.name());
            return ExitCode::from(1);
        }
    };
    let g = grade(&frozen);
    print!("{{\"schema\":{},\"passed\":{},\"build_cost\":{},\"scenarios\":[",VERSION,g.passed,g.build_cost);
    for (i,s) in g.scenarios.iter().enumerate() {
        if i != 0 { print!(","); }
        print!("{{\"id\":\"{}\",\"unmet\":{},\"produced\":{},\"ticks\":[",s.scenario,s.unmet,s.produced);
        for (j,t) in s.ticks.iter().enumerate() {
            if j != 0 { print!(","); }
            print!("{{\"raw_accepted\":{},\"produced\":{},\"delivered\":{},\"unmet\":{},\"raw_stock\":{},\"finished_stock\":{}}}",
                t.raw_accepted,t.produced,t.delivered,t.unmet,t.raw_stock,t.finished_stock);
        }
        print!("]}}");
    }
    println!("]}}");
    if g.passed { ExitCode::SUCCESS } else { ExitCode::from(1) }
}

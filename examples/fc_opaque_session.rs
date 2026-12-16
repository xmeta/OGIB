//! Public opaque goal wire v1. Operator arguments are not client observations.
use ogib::fc_opaque_goal::{Condition, Episode, Instance, STEPS};
use std::io::{self, Read, Write};
use std::process::ExitCode;

fn canonical(s: &str) -> Option<u8> {
    let n = s.parse::<u8>().ok()?;
    (n.to_string() == s).then_some(n)
}
fn session(r: &mut impl Read, w: &mut impl Write, i: Instance) -> io::Result<()> {
    let mut e = Episode::new(i);
    w.write_all(&e.initial())?;
    w.flush()?;
    for _ in 0..STEPS {
        let mut action = [0; 1];
        r.read_exact(&mut action)?;
        let response = e.act(action[0]).expect("fixed step count");
        w.write_all(&response.frame)?;
        w.flush()?;
    }
    // Exit status is transport completion only. Never print or return grade.
    Ok(())
}
fn main() -> ExitCode {
    let args: Vec<_> = std::env::args_os().collect();
    let args: Option<Vec<_>> = args.iter().map(|a| a.to_str()).collect();
    let Some(args) = args else { return ExitCode::from(2); };
    let [_, "1", p, s, g, c] = args.as_slice() else { return ExitCode::from(2); };
    let (Some(p), Some(s), Some(g)) = (canonical(p), canonical(s), canonical(g)) else {
        return ExitCode::from(2);
    };
    let condition = match *c {
        "0" => Condition::Demonstration, "1" => Condition::Erased,
        _ => return ExitCode::from(2),
    };
    let Some(i) = Instance::new(p, s, g, condition) else { return ExitCode::from(2); };
    match session(&mut io::stdin().lock(), &mut io::stdout().lock(), i) {
        Ok(()) => ExitCode::SUCCESS, Err(_) => ExitCode::from(2),
    }
}

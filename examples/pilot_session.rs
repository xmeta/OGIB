//! Public, trusted-code session transport. Not a sandbox.
use ogib::{Action, Domain, Episode, Error, Observation, Status};
use std::io::{self, BufRead, Read, Write};
use std::process::ExitCode;

const MAX_LINE: usize = 128;
const MAX_REQUESTS: u32 = 1024;
const MAX_BUDGET: u32 = 256;

fn status(s: Status) -> &'static str {
    match s { Status::Running => "running", Status::Passed => "passed",
        Status::Failed => "failed", Status::Exhausted => "exhausted" }
}
fn obs(o: Observation) -> String {
    match o {
        Observation::Abstract { examples: [(x,y),(u,v)], target } =>
            format!(r#"{{"kind":"abstract","examples":[[{x},{y}],[{u},{v}]],"target":{target}}}"#),
        Observation::Causal { target } => format!(r#"{{"kind":"causal","target":{target}}}"#),
        Observation::Memory { event, index, target_key } => {
            let event = event.map_or("null".to_owned(), |(k,v)| format!("[{k},{v}]"));
            format!(r#"{{"kind":"memory","event":{event},"index":{index},"target_key":{target_key}}}"#)
        }
        Observation::Engineering { demand, max_capacity } =>
            format!(r#"{{"kind":"engineering","demand":{demand},"max_capacity":{max_capacity}}}"#),
        Observation::Value(v) => format!(r#"{{"kind":"value","value":{v}}}"#),
        Observation::Terminal => r#"{"kind":"terminal"}"#.to_owned(),
    }
}
fn error(e: Error) -> &'static str {
    match e { Error::Terminal => "terminal", Error::Budget => "budget",
        Error::InvalidAction => "invalid_action" }
}
fn number<T: std::str::FromStr>(s: &str) -> Option<T> {
    if s.is_empty() || !s.bytes().all(|b| b.is_ascii_digit())
        || (s.len() > 1 && s.starts_with('0')) { return None; }
    s.parse().ok()
}
fn send(w: &mut impl Write, id: u32, used: u32, s: Status,
        response: Result<Observation,Error>) -> io::Result<()> {
    let (observation, err) = match response {
        Ok(o) => (obs(o), "null".to_owned()),
        Err(e) => ("null".to_owned(), format!("\"{}\"",error(e))),
    };
    writeln!(w, r#"{{"protocol":1,"id":{id},"status":"{}","used":{used},"observation":{observation},"error":{err}}}"#, status(s))?;
    w.flush()
}
fn session(r: &mut impl BufRead, w: &mut impl Write, domain: Domain, seed: u64, budget: u32) -> io::Result<bool> {
    let mut episode = Episode::new(domain, seed, budget);
    let mut used = 0;
    send(w, 0, used, episode.status(), Ok(episode.observe()))?;
    for id in 1..=MAX_REQUESTS {
        if episode.status() != Status::Running { return Ok(true); }
        let mut line = Vec::new();
        (&mut *r).take((MAX_LINE+1) as u64).read_until(b'\n', &mut line)?;
        if line.len() > MAX_LINE || line.last() != Some(&b'\n') { return Ok(false); }
        let Ok(line) = std::str::from_utf8(&line[..line.len()-1]) else { return Ok(false); };
        let fields: Vec<_> = line.split(' ').collect();
        if fields.first().and_then(|x| number::<u32>(x)) != Some(id) { return Ok(false); }
        let action = match fields.as_slice() {
            [_, "observe"] => None,
            [_, "advance"] => Some(Action::Advance),
            [_, "probe", n] => match number(n) { Some(n) => Some(Action::Probe(n)), None => return Ok(false) },
            [_, "submit", n] => match number(n) { Some(n) => Some(Action::Submit(n)), None => return Ok(false) },
            _ => return Ok(false),
        };
        if let Some(action) = action {
            let result = episode.act(action);
            used += 1;
            send(w,id,used,result.status,result.response)?;
        } else {
            send(w,id,used,episode.status(),Ok(episode.observe()))?;
        }
    }
    Ok(episode.status() != Status::Running)
}
fn main() -> ExitCode {
    let args: Vec<_> = std::env::args_os().collect();
    let args: Option<Vec<_>> = args.iter().map(|a| a.to_str()).collect();
    let Some(args) = args else { return ExitCode::from(2); };
    let [_, "1", domain, seed, budget] = args.as_slice() else { return ExitCode::from(2); };
    let domain = match *domain { "abstract" => Domain::Abstract, "causal" => Domain::Causal,
        "memory" => Domain::Memory, "engineering" => Domain::Engineering, _ => return ExitCode::from(2) };
    let (Some(seed), Some(budget)) = (number::<u64>(seed),number::<u32>(budget)) else { return ExitCode::from(2); };
    if budget > MAX_BUDGET { return ExitCode::from(2); }
    match session(&mut io::stdin().lock(), &mut io::stdout().lock(), domain,seed,budget) {
        Ok(true) => ExitCode::SUCCESS,
        _ => { eprintln!("incomplete or invalid session"); ExitCode::from(2) }
    }
}

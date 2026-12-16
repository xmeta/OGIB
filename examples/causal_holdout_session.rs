//! Trusted public D2 diagnostic, separate from frozen pilot_session v1.
use ogib::{causal_holdout::{Action, Episode, Reply, MODULUS, PROBE_MAX}, Status};
use std::io::{self, BufRead, Read, Write};
use std::process::ExitCode;
const MAX_LINE: usize = 128;
const MAX_REQUESTS: u32 = 1024;

fn number(s: &str) -> Option<u32> {
    if s.is_empty() || !s.bytes().all(|b| b.is_ascii_digit())
        || (s.len()>1 && s.starts_with('0')) { return None; }
    s.parse().ok()
}
fn observation(e: &Episode) -> String {
    if e.status()!=Status::Running { return r#"{"kind":"terminal"}"#.into(); }
    let [x,y]=e.targets();
    format!(r#"{{"kind":"causal-heldout-v1","targets":[{x},{y}],"probe_max":{PROBE_MAX},"modulus":{MODULUS}}}"#)
}
fn send(w: &mut impl Write,e: &Episode,id: u32,reply: Option<Reply>) -> io::Result<()> {
    let status=match e.status() {
        Status::Running=>"running", Status::Passed=>"passed",
        Status::Failed=>"failed", Status::Exhausted=>"exhausted",
    };
    let (obs,err)=match reply {
        None=>(observation(e),"null"),
        Some(Reply::Value(v))=>(format!(r#"{{"kind":"value","value":{v}}}"#),"null"),
        Some(Reply::InvalidAction)=>("null".into(),r#""invalid_action""#),
        Some(Reply::Terminal)=>(r#"{"kind":"terminal"}"#.into(),"null"),
    };
    writeln!(w,r#"{{"protocol":1,"id":{id},"status":"{status}","used":{},"observation":{obs},"error":{err}}}"#,e.used())?;
    w.flush()
}
fn session(r: &mut impl BufRead,w: &mut impl Write,mut e: Episode) -> io::Result<bool> {
    send(w,&e,0,None)?;
    for id in 1..=MAX_REQUESTS {
        if e.status()!=Status::Running { return Ok(true); }
        let mut line=Vec::new();
        (&mut *r).take((MAX_LINE+1) as u64).read_until(b'\n',&mut line)?;
        if line.len()>MAX_LINE || line.last()!=Some(&b'\n') { return Ok(false); }
        let Ok(s)=std::str::from_utf8(&line[..line.len()-1]) else { return Ok(false); };
        let parts: Vec<_>=s.split(' ').collect();
        if parts.first().and_then(|v|number(v))!=Some(id) { return Ok(false); }
        let action=match parts.as_slice() {
            [_,"observe"]=>None,
            [_,"probe",x]=>match number(x) { Some(x)=>Some(Action::Probe(x)),None=>return Ok(false) },
            [_,"submit",x,y]=>match (number(x),number(y)) {
                (Some(x),Some(y))=>Some(Action::Submit(x,y)),_=>return Ok(false)
            },
            _=>return Ok(false),
        };
        let reply=action.and_then(|a|e.act(a));
        send(w,&e,id,reply)?;
    }
    Ok(e.status()!=Status::Running)
}
fn main() -> ExitCode {
    let args: Vec<_>=std::env::args_os().collect();
    let args: Option<Vec<_>>=args.iter().map(|x|x.to_str()).collect();
    let Some(args)=args else {return ExitCode::from(2);};
    let [_,"1",a,b,c,x,y,budget]=args.as_slice() else {return ExitCode::from(2);};
    let (Some(a),Some(b),Some(c),Some(x),Some(y),Some(budget))=
        (number(a),number(b),number(c),number(x),number(y),number(budget)) else {return ExitCode::from(2);};
    let Some(e)=Episode::new([a,b,c],[x,y],budget) else {return ExitCode::from(2);};
    match session(&mut io::stdin().lock(),&mut io::stdout().lock(),e) {
        Ok(true)=>ExitCode::SUCCESS,_=>ExitCode::from(2),
    }
}

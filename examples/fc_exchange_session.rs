//! Public interface-assisted bilateral communication transport.
use ogib::fc_exchange::{Action, Channel, Episode, Instance, Reply, Status};
use std::io::{self, Read, Write};
use std::process::ExitCode;

fn number(s: &str) -> Option<u8> {
    let n = s.parse::<u8>().ok()?;
    (n.to_string() == s).then_some(n)
}
pub(crate) fn decode(a: [u8;4]) -> Action {
    match a {
        [1,n,0,0] => Action::Probe(n),
        [2,0,0,0] => Action::Receive,
        [3,a,b,0] => Action::Send([a,b]),
        [4,n,a,b] => Action::Commit {choice:n,prediction:[a,b]},
        _ => Action::Probe(255),
    }
}
fn session(r:&mut impl Read,w:&mut impl Write,mut e:Episode,budget:u8)->io::Result<()> {
    w.write_all(&[0,e.initial(),budget,u8::from(e.status()!=Status::Running)])?;
    w.flush()?;
    while e.status()==Status::Running {
        let mut a=[0;4];
        r.read_exact(&mut a)?;
        let event=e.act(decode(a)).expect("running episode");
        let mut reply=match event.reply {
            Reply::Signal([a,b])=>[1,a,b,0],
            Reply::Ack=>[2,0,0,0],
            Reply::Invalid=>[3,0,0,0],
            Reply::Terminal=>[4,0,0,0],
        };
        // Only completion is exposed, not passed/failed.
        reply[3]=u8::from(event.status!=Status::Running);
        w.write_all(&reply)?;
        w.flush()?;
    }
    Ok(())
}
fn main()->ExitCode {
    let args:Vec<_>=std::env::args_os().collect();
    let args:Option<Vec<_>>=args.iter().map(|x|x.to_str()).collect();
    let Some(args)=args else{return ExitCode::from(2)};
    let [_,"1",m,a,b,c,budget]=args.as_slice() else{return ExitCode::from(2)};
    let (Some(m),Some(a),Some(b),Some(budget))=(number(m),number(a),number(b),number(budget))
        else{return ExitCode::from(2)};
    let channel=match *c{"0"=>Channel::Open,"1"=>Channel::PrivateBlocked,_=>return ExitCode::from(2)};
    let Some(i)=Instance::new(m,a,b,channel) else{return ExitCode::from(2)};
    let Some(e)=Episode::new(i,budget) else{return ExitCode::from(2)};
    match session(&mut io::stdin().lock(),&mut io::stdout().lock(),e,budget){
        Ok(())=>ExitCode::SUCCESS,Err(_)=>ExitCode::from(2)
    }
}

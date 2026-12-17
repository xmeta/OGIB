//! Trusted public repair wire, with separate operator replay grade.
use ogib::fc_repair::{Channel,Episode,Instance,STEPS};
use std::io::{self,Read,Write};
use std::process::ExitCode;
fn num(s:&str)->Option<u8>{let n=s.parse::<u8>().ok()?;(n.to_string()==s).then_some(n)}
fn main()->ExitCode{
    let args:Vec<_>=std::env::args_os().collect();
    let args:Option<Vec<_>>=args.iter().map(|a|a.to_str()).collect();
    let Some(args)=args else{return ExitCode::from(2);};
    let (grade,args)=if args.get(1)==Some(&"grade"){(true,&args[2..])}else{(false,&args[1..])};
    let ["1",o,n,l,e,r,c]=args else{return ExitCode::from(2);};
    let (Some(o),Some(n),Some(l),Some(e),Some(r))=(num(o),num(n),num(l),num(e),num(r)) else{return ExitCode::from(2);};
    let c=match *c{"0"=>Channel::Open,"1"=>Channel::NoEcho,"2"=>Channel::Blocked,_=>return ExitCode::from(2)};
    let Some(i)=Instance::new(o,n,l,e,r,c) else{return ExitCode::from(2);};
    let mut e=Episode::new(i);let mut input=io::stdin().lock();let mut out=io::stdout().lock();
    if grade{
        let mut data=Vec::new();
        if input.take((2*STEPS+1) as u64).read_to_end(&mut data).is_err()||data.len()!=2*STEPS{return ExitCode::from(2);}
        for a in data.chunks_exact(2){e.act([a[0],a[1]]);}
        let Some(g)=e.grade() else{return ExitCode::from(2);};
        let a=g.agent_choice.map_or("null".to_owned(),|v|v.to_string());
        let p=g.partner_choice.map_or("null".to_owned(),|v|v.to_string());
        let f=g.first_wrong.map_or("null".to_owned(),|v|v.to_string());
        if writeln!(out,r#"{{"passed":{},"agent_correct":{},"partner_correct":{},"received":{},"sent":{},"agent_choice":{a},"partner_choice":{p},"first_wrong":{f},"repaired":{},"sends":{},"echoes":{}}}"#,
          g.passed,g.agent_correct,g.partner_correct,g.received,g.sent,g.repaired,g.sends,g.echoes).is_err(){return ExitCode::from(2);}
    }else{
        if out.write_all(&e.initial()).and_then(|_|out.flush()).is_err(){return ExitCode::from(2);}
        for _ in 0..STEPS{
            let mut a=[0;2];if input.read_exact(&mut a).is_err(){return ExitCode::from(2);}
            let Some(r)=e.act(a) else{return ExitCode::from(2);};
            if out.write_all(&r).and_then(|_|out.flush()).is_err(){return ExitCode::from(2);}
        }
    }
    ExitCode::SUCCESS
}

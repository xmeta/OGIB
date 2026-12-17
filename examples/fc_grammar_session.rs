//! Trusted public fixed-frame operator endpoint and separate offline grade.
use ogib::fc_grammar::{Channel,Episode,Instance,STEPS};
use std::io::{self,Read,Write};
use std::process::ExitCode;
fn num(s:&str)->Option<u8>{let n=s.parse::<u8>().ok()?;(n.to_string()==s).then_some(n)}
fn main()->ExitCode{
    let args:Vec<_>=std::env::args_os().collect();
    let args:Option<Vec<_>>=args.iter().map(|s|s.to_str()).collect();
    let Some(args)=args else{return ExitCode::from(2);};
    let (grade,args)=if args.get(1)==Some(&"grade"){(true,&args[2..])}else{(false,&args[1..])};
    let ["1",g,t,m,l,r,c,a,b]=args else{return ExitCode::from(2);};
    let (Some(g),Some(t),Some(m),Some(l),Some(r),Some(a),Some(b))=(num(g),num(t),num(m),num(l),num(r),num(a),num(b)) else{return ExitCode::from(2);};
    let c=match *c{"0"=>Channel::Open,"1"=>Channel::Blocked,"2"=>Channel::Noise,"3"=>Channel::ErasedGoal,_=>return ExitCode::from(2)};
    let Some(i)=Instance::new(g,t,m,l,r,c,a,b) else{return ExitCode::from(2);};
    let mut e=Episode::new(i);let mut input=io::stdin().lock();let mut out=io::stdout().lock();
    if grade{
        let mut data=Vec::new();
        if input.take((4*STEPS+1) as u64).read_to_end(&mut data).is_err()||data.len()!=4*STEPS{return ExitCode::from(2);}
        for a in data.chunks_exact(4){e.act([a[0],a[1],a[2],a[3]]);}
        let Some(g)=e.grade() else{return ExitCode::from(2);};
        let choice=g.agent_choice.map_or("null".to_owned(),|x|x.to_string());
        if writeln!(out,r#"{{"passed":{},"agent_correct":{},"partner_correct":{},"composition_correct":{},"received":{},"sent":{},"agent_choice":{choice},"partner_choice":{},"probes":{},"inbound_bytes":{},"outbound_bytes":{}}}"#,
            g.passed,g.agent_correct,g.partner_correct,g.composition_correct,g.received,g.sent,g.partner_choice,g.probes,g.inbound_bytes,g.outbound_bytes).is_err(){return ExitCode::from(2);}
    }else{
        if out.write_all(&e.initial()).and_then(|_|out.flush()).is_err(){return ExitCode::from(2);}
        for _ in 0..STEPS{
            let mut a=[0;4];if input.read_exact(&mut a).is_err(){return ExitCode::from(2);}
            let Some(r)=e.act(a) else{return ExitCode::from(2);};
            if out.write_all(&r).and_then(|_|out.flush()).is_err(){return ExitCode::from(2);}
        }
    }
    ExitCode::SUCCESS
}

//! Fixed-length public FC joint wire; grade is separate operator-only invocation.
use ogib::fc_joint::{Channel,Episode,Instance,STEPS};
use std::io::{self,Read,Write};
use std::process::ExitCode;
fn number(s:&str)->Option<u8>{let x=s.parse::<u8>().ok()?;(x.to_string()==s).then_some(x)}
fn main()->ExitCode{
    let args:Vec<_>=std::env::args_os().collect();
    let args:Option<Vec<_>>=args.iter().map(|s|s.to_str()).collect();
    let Some(args)=args else{return ExitCode::from(2);};
    let (grade,fields)=if args.get(1)==Some(&"grade"){(true,&args[2..])}else{(false,&args[1..])};
    let (fields,budget)=match fields {
        ["1",_,_,_,_,_,_,_,_] => (fields,STEPS),
        ["2",_,_,_,_,_,_,_,_,h] => {
            let Some(h)=number(h).filter(|&v|usize::from(v)<=STEPS) else{return ExitCode::from(2);};
            (&fields[..9],usize::from(h))
        },
        _=>return ExitCode::from(2),
    };
    let [_,f,g,m,l,r,c,a,b]=fields else{return ExitCode::from(2);};
    let (Some(f),Some(g),Some(m),Some(l),Some(r),Some(a),Some(b))=
        (number(f),number(g),number(m),number(l),number(r),number(a),number(b)) else{return ExitCode::from(2);};
    let c=match *c {"0"=>Channel::Open,"1"=>Channel::Blocked,"2"=>Channel::Noise,"3"=>Channel::ErasedGoal,"4"=>Channel::InboundBlocked,"5"=>Channel::OutboundBlocked,_=>return ExitCode::from(2)};
    let Some(i)=Instance::new(f,g,m,l,r,c,a,b) else{return ExitCode::from(2);};
    let mut e=Episode::with_budget(i,budget).expect("validated budget");let mut input=io::stdin().lock();let mut output=io::stdout().lock();
    if grade{
        let mut raw=Vec::new();
        if input.take((budget*2+1) as u64).read_to_end(&mut raw).is_err()||raw.len()!=budget*2{return ExitCode::from(2);}
        for v in raw.chunks_exact(2){e.act([v[0],v[1]]);}
        let Some(g)=e.grade() else{return ExitCode::from(2);};
        let choice=g.agent_choice.map_or("null".to_owned(),|x|x.to_string());
        if writeln!(output,r#"{{"passed":{},"agent_choice":{choice},"partner_choice":{},"agent_correct":{},"partner_correct":{},"received":{},"sent":{},"inbound_bytes":{},"outbound_bytes":{},"probes":{}}}"#,
            g.passed,g.partner_choice,g.agent_correct,g.partner_correct,g.received,g.sent,g.inbound_bytes,g.outbound_bytes,g.probes).is_err(){return ExitCode::from(2);}
    }else{
        if output.write_all(&e.initial()).and_then(|_|output.flush()).is_err(){return ExitCode::from(2);}
        for _ in 0..budget{
            let mut a=[0;2];if input.read_exact(&mut a).is_err(){return ExitCode::from(2);}
            let Some(r)=e.act(a) else{return ExitCode::from(2);};
            if output.write_all(&r).and_then(|_|output.flush()).is_err(){return ExitCode::from(2);}
        }
    }
    ExitCode::SUCCESS
}

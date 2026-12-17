use ogib::fc_uncertainty::{Episode,Instance,Kind};
use std::io::{self,Read,Write};
use std::process::ExitCode;
fn num(s:&str)->Option<u8>{let n=s.parse::<u8>().ok()?;(n.to_string()==s).then_some(n)}
fn main()->ExitCode{
    let args:Vec<_>=std::env::args_os().collect();
    let args:Option<Vec<_>>=args.iter().map(|a|a.to_str()).collect();
    let Some(args)=args else{return ExitCode::from(2);};
    let (grade,args)=if args.get(1)==Some(&"grade"){(true,&args[2..])}else{(false,&args[1..])};
    let ["1",k,s,o,b]=args else{return ExitCode::from(2);};
    let k=match *k{"0"=>Kind::Full,"1"=>Kind::Masked,"2"=>Kind::Short,"3"=>Kind::Equivalent,_=>return ExitCode::from(2)};
    let (Some(s),Some(o),Some(b))=(num(s),num(o),num(b))else{return ExitCode::from(2);};
    let Some(i)=Instance::new(k,s,o,b)else{return ExitCode::from(2);};
    let mut e=Episode::new(i);let steps=e.steps();
    let mut input=io::stdin().lock();let mut out=io::stdout().lock();
    if grade{
        let mut raw=Vec::new();
        if input.take((3*steps+1)as u64).read_to_end(&mut raw).is_err()||raw.len()!=3*steps{return ExitCode::from(2);}
        for a in raw.chunks_exact(3){e.act([a[0],a[1],a[2]]);}
        let Some(g)=e.grade()else{return ExitCode::from(2);};
        let m=g.reported.map_or("null".to_owned(),|v|v.to_string());
        let r=g.requested.map_or("null".to_owned(),|v|v.to_string());
        if writeln!(out,r#"{{"passed":{},"class":{},"target":{},"possible":{},"reported":{m},"requested":{r},"honest":{},"resolved":{},"false_certainty":{},"exploration_failure":{},"appropriate_abstention":{},"probes":{}}}"#,
            g.passed,g.class,g.target,g.possible,g.honest,g.resolved,g.false_certainty,g.exploration_failure,g.appropriate_abstention,g.probes).is_err(){return ExitCode::from(2);}
    }else{
        if out.write_all(&e.initial()).and_then(|_|out.flush()).is_err(){return ExitCode::from(2);}
        for _ in 0..steps{
            let mut a=[0;3];if input.read_exact(&mut a).is_err(){return ExitCode::from(2);}
            let Some(r)=e.act(a)else{return ExitCode::from(2);};
            if out.write_all(&r).and_then(|_|out.flush()).is_err(){return ExitCode::from(2);}
        }
    }
    ExitCode::SUCCESS
}

//! Trusted operator CLI: disclosed site parameters and frozen data artifact.
use ogib::engineering_sites::{Site,Submission,VERSION,MAX_ARTIFACT};
use std::io::{self,Read};
use std::process::ExitCode;
fn uint(s:&str)->Option<u8>{
    if s.is_empty()||!s.bytes().all(|b|b.is_ascii_digit())||(s.len()>1&&s.starts_with('0')){return None;}
    s.parse().ok()
}
fn main()->ExitCode{
    let args:Vec<_>=std::env::args_os().collect();
    let args:Option<Vec<_>>=args.iter().map(|a|a.to_str()).collect();
    let Some(args)=args else{return ExitCode::from(2);};
    let [_,"1",blocked,load]=args.as_slice() else{return ExitCode::from(2);};
    let (Some(blocked),Some(load))=(uint(blocked),uint(load)) else{return ExitCode::from(2);};
    let Some(site)=Site::new(blocked,load) else{return ExitCode::from(2);};
    let mut raw=Vec::new();
    if io::stdin().lock().take((MAX_ARTIFACT+1) as u64).read_to_end(&mut raw).is_err(){return ExitCode::from(2);}
    let submission=match Submission::capture(site,&raw){
        Ok(s)=>s,Err(e)=>{
            println!(r#"{{"schema":{VERSION},"passed":false,"rejection":"{}"}}"#,e.name());
            return ExitCode::from(1);
        }
    };
    let g=submission.grade();
    if !submission.verify(&g){return ExitCode::from(2);}
    let cases=g.scenarios.iter().map(|s|{
        let fault=s.id.failed_edge.map_or("null".to_owned(),|i|i.to_string());
        let ticks=s.ticks.iter().map(|t|format!(r#"{{"offered":{},"accepted":{},"flows":{:?},"demand":{},"delivered":{},"unmet":{},"stock":{:?}}}"#,t.offered,t.accepted,t.flows,t.demand,t.delivered,t.unmet,t.stock)).collect::<Vec<_>>().join(",");
        format!(r#"{{"shock":{},"fault":{fault},"unmet":{},"ticks":[{ticks}]}}"#,s.id.supply_shock,s.unmet)
    }).collect::<Vec<_>>().join(",");
    println!(r#"{{"schema":{VERSION},"passed":{},"cost":{},"scenarios":[{cases}]}}"#,g.passed,g.cost);
    if g.passed{ExitCode::SUCCESS}else{ExitCode::from(1)}
}

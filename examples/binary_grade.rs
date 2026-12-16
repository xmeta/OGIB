//! Operator-only offline grade replay of completed public binary traces.
//! Never invoke this executable as a client-facing session.
use std::io::{self,Read};
use std::process::ExitCode;
use ogib::{fc_opaque_goal as opaque,fc_exchange as bilateral,civilization as civ};

#[allow(dead_code)]
#[path="fc_exchange_session.rs"]
mod bilateral_wire;
#[allow(dead_code)]
#[path="civilization_session.rs"]
mod civ_wire;

fn number(s:&str)->Option<u8>{
    let n=s.parse::<u8>().ok()?;
    (n.to_string()==s).then_some(n)
}
fn hex(bytes:&[u8])->String{
    bytes.iter().map(|v|format!("{v:02x}")).collect::<Vec<_>>().join("")
}
fn opaque_grade(args:&[u8],raw:&[u8])->Option<String>{
    let &[p,s,g,c]=args else{return None;};
    let condition=match c{0=>opaque::Condition::Demonstration,1=>opaque::Condition::Erased,_=>return None};
    let mut e=opaque::Episode::new(opaque::Instance::new(p,s,g,condition)?);
    for &a in raw{e.act(a)?;}
    let r=e.report();
    if !opaque::verify(&r){return None;}
    Some(format!("{{\"passed\":{}}}",r.passed?))
}
fn bilateral_grade(args:&[u8],raw:&[u8])->Option<String>{
    let &[m,a,b,c,budget]=args else{return None;};
    let channel=match c{0=>bilateral::Channel::Open,1=>bilateral::Channel::PrivateBlocked,_=>return None};
    if raw.len()%4!=0{return None;}
    let mut e=bilateral::Episode::new(bilateral::Instance::new(m,a,b,channel)?,budget)?;
    for a in raw.chunks_exact(4){e.act(bilateral_wire::decode(a.try_into().ok()?))?;}
    let r=e.report();
    let status=match r.status{
        bilateral::Status::Running=>return None,
        bilateral::Status::Passed=>"passed",
        bilateral::Status::Failed=>"failed",
        bilateral::Status::Exhausted=>"exhausted",
    };
    if !bilateral::verify(&r){return None;}
    let verdict=match r.verdict{
        None=>"null".into(),
        Some(v)=>format!(concat!("{{\"agent_choice\":{},\"partner_choice\":{},",
            "\"agent_correct\":{},\"partner_correct\":{},\"composition_correct\":{},",
            "\"exchange_attempted\":{}}}"),v.agent_choice,v.partner_choice,v.agent_correct,
            v.partner_correct,v.composition_correct,v.exchange_attempted),
    };
    Some(format!(concat!("{{\"status\":\"{}\",\"verdict\":{},\"inbound_bytes\":{},",
        "\"outbound_bytes\":{},\"probe_count\":{},\"actions\":{}}}"),status,verdict,
        r.delivered_inbound_bytes,r.delivered_outbound_bytes,r.probe_count,r.events.len()))
}
fn civilization_grade(args:&[u8],mut raw:&[u8])->Option<String>{
    let &[law,port,mapping,ch,disclosed,budget]=args else{return None;};
    let channel=match ch{0=>civ::Channel::Open,1=>civ::Channel::Blocked,_=>return None};
    let disclosed=match disclosed{0=>false,1=>true,_=>return None};
    let mut e=civ::Episode::new(civ::Instance::new(law,port,mapping,channel,disclosed)?,budget)?;
    while !raw.is_empty(){
        let n=u16::from_be_bytes(raw.get(..2)?.try_into().ok()?) as usize;
        if n>186{return None;}
        let a=raw.get(2..2+n)?;
        e.act(civ_wire::decode(a))?;
        raw=&raw[2+n..];
    }
    let r=e.report();
    let status=match r.status{
        civ::Status::Running=>return None,
        civ::Status::Completed=>"completed",
        civ::Status::Exhausted=>"exhausted",
    };
    if !civ::verify(&r){return None;}
    let outcome=match &r.outcome{
        None=>"null".into(),
        Some(o)=>{
            let civ::Action::Submit{controller,..}=&r.events.last()?.action else{return None;};
            let unmet:Vec<_>=o.production.scenarios.iter().map(|s|s.unmet).collect();
            // Export exact artifact bytes. The operator hashes them separately.
            format!(concat!("{{\"science_correct\":{},\"composition_correct\":{},\"exchange_attempted\":{},",
                "\"partner_key\":{},\"selected_port\":{},\"routing_correct\":{},",
                "\"graph_cost\":{},\"policy_bytes\":{},\"internal_unmet\":{:?},",
                "\"production_passed\":{},\"external_unmet\":{:?},",
                "\"graph_hex\":\"{}\",\"policy_hex\":\"{}\",\"passed\":{}}}"),
                o.science_correct,o.composition_correct,o.exchange_attempted,o.partner_key,
                o.selected_port,o.routing_correct,o.production.graph_cost,o.production.policy_bytes,
                unmet,o.production.passed,o.external_unmet,hex(controller.graph().bytes()),
                hex(controller.bytes()),o.passed)
        }
    };
    Some(format!("{{\"status\":\"{}\",\"outcome\":{},\"actions\":{},\"inbound_bytes\":{},\"outbound_bytes\":{}}}",
        status,outcome,r.events.len(),r.inbound_bytes,r.outbound_bytes))
}
fn run()->Option<String>{
    let args:Vec<_>=std::env::args_os().collect();
    let args:Option<Vec<_>>=args.iter().map(|a|a.to_str()).collect();
    let args=args?;
    let [_, "1",family, rest @ ..]=args.as_slice() else{return None;};
    let numbers:Option<Vec<_>>=rest.iter().map(|s|number(s)).collect();
    let numbers=numbers?;
    let cap=match *family{"opaque-goal"=>4,"bilateral"=>32,"civilization"=>1504,_=>return None};
    let mut raw=Vec::new();
    io::stdin().lock().take(cap+1).read_to_end(&mut raw).ok()?;
    if raw.len() as u64>cap{return None;}
    match *family{
        "opaque-goal"=>opaque_grade(&numbers,&raw),
        "bilateral"=>bilateral_grade(&numbers,&raw),
        "civilization"=>civilization_grade(&numbers,&raw),
        _=>None,
    }
}
fn main()->ExitCode{
    match run(){
        Some(s)=>{println!("{s}");ExitCode::SUCCESS},
        None=>ExitCode::from(2),
    }
}

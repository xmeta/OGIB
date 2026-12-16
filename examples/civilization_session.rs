//! Public assisted Civilization transport; artifacts are bounded data, never code.
use ogib::civilization::{Action, Channel, Episode, Instance, Reply, Status};
use ogib::typed_production::{FrozenGraph,adaptive::FrozenController};
use std::io::{self,Read,Write};
use std::process::ExitCode;

const MAX_PAYLOAD:usize=186; // 6-byte header + 88 graph + 78 policy = 172; bounded envelope.
fn number(s:&str)->Option<u8>{
    let v=s.parse::<u8>().ok()?;
    (v.to_string()==s).then_some(v)
}
pub(crate) fn decode(p:&[u8])->Action{
    let invalid=||Action::Calibrate(255);
    match p {
        [1,m,a,b]=>Action::Experiment{mode:*m,a:*a,b:*b},
        [2,n]=>Action::Calibrate(*n),
        [3]=>Action::Receive,
        [4,a,b]=>Action::Send([*a,*b]),
        [5,port,a,b,glen,plen,rest @ ..]=>{
            let (glen,plen)=(*glen as usize,*plen as usize);
            if rest.len()!=glen+plen{return invalid();}
            let Ok(g)=FrozenGraph::capture(&rest[..glen]) else{return invalid();};
            let Ok(c)=FrozenController::capture(&g,&rest[glen..]) else{return invalid();};
            Action::Submit{port:*port,composition:[*a,*b],controller:c}
        },
        _=>invalid(),
    }
}
fn run(r:&mut impl Read,w:&mut impl Write,mut e:Episode)->io::Result<bool>{
    let i=e.initial();
    w.write_all(&[0,u8::from(i.passive[0]),u8::from(i.passive[1]),i.disclosed_law.unwrap_or(255),i.budget,u8::from(e.status()!=Status::Running)])?;
    w.flush()?;
    while e.status()==Status::Running {
        let mut len=[0;2];r.read_exact(&mut len)?;
        let n=u16::from_be_bytes(len) as usize;
        if n>MAX_PAYLOAD{return Ok(false);}
        let mut p=vec![0;n];r.read_exact(&mut p)?;
        let event=e.act(decode(&p)).expect("running");
        let (tag,a,b)=match event.reply {
            Reply::Experiment(v)=>(1,u8::from(v),0),
            Reply::Signal([a,b])=>(2,a,b),
            Reply::Ack=>(3,0,0),
            Reply::Invalid=>(4,0,0),
            Reply::Terminal=>(5,0,0),
        };
        w.write_all(&[tag,a,b,event.remaining,u8::from(event.status!=Status::Running),0])?;
        w.flush()?;
    }
    // Completion, not correctness. Verify primary report internally as a
    // consistency assertion; no result-dependent output for valid reports.
    Ok(ogib::civilization::verify(&e.report()))
}
fn main()->ExitCode{
    let args:Vec<_>=std::env::args_os().collect();
    let args:Option<Vec<_>>=args.iter().map(|x|x.to_str()).collect();
    let Some(args)=args else{return ExitCode::from(2)};
    let [_,"1",law,port,mapping,channel,disclosed,budget]=args.as_slice() else{return ExitCode::from(2)};
    let (Some(law),Some(port),Some(mapping),Some(budget))=(number(law),number(port),number(mapping),number(budget)) else{return ExitCode::from(2)};
    let channel=match *channel{"0"=>Channel::Open,"1"=>Channel::Blocked,_=>return ExitCode::from(2)};
    let disclosed=match *disclosed{"0"=>false,"1"=>true,_=>return ExitCode::from(2)};
    let Some(i)=Instance::new(law,port,mapping,channel,disclosed) else{return ExitCode::from(2)};
    let Some(e)=Episode::new(i,budget) else{return ExitCode::from(2)};
    match run(&mut io::stdin().lock(),&mut io::stdout().lock(),e){
        Ok(true)=>ExitCode::SUCCESS,_=>ExitCode::from(2)
    }
}

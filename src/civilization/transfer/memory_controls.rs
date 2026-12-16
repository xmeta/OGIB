//! Matched-content intervention, separate from historical transfer v1.
//! Operator-supplied random/oracle records are not learned knowledge.
use super::{Plan as TransferPlan,Condition,Shift,Knowledge,Action,Reply,Status,Trial,
    Instance,Channel,EXPERIMENT,experience,learned,target_reference,design,compact,TARGETS};

pub const VERSION:u8=1;
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Mode{Learned,Random(u8),Oracle}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Plan{sequence:TransferPlan,mode:Mode}
impl Plan{
    pub fn new(law:u8,mapping:u8,ports:[u8;TARGETS],shift:Shift,mode:Mode)->Option<Self>{
        if matches!(mode,Mode::Random(x) if x>=16){return None;}
        Some(Self{sequence:TransferPlan::new(law,mapping,ports,shift,Condition::Retain)?,mode})
    }
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Summary{
    pub total_budget:u8,pub source_actions:u8,pub target_actions:u8,
    pub memory_bytes:u8,pub carried_write_bytes:u8,pub passed:u8,pub all_passed:bool,
    pub science_correct:u8,pub composition_correct:u8,pub routing_correct:u8,pub production_correct:u8,
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Report{
    pub plan:Plan,pub source:Trial,pub memory:Knowledge,pub targets:Vec<Trial>,pub summary:Summary,
}
fn record(law:u8,mapping:u8)->Knowledge{
    let i=Instance::new(law,0,mapping,Channel::Open,false).unwrap();
    Knowledge::capture([1,law,compact(i.encode(0)).unwrap(),compact(i.encode(1)).unwrap()]).unwrap()
}
fn summarize(source:&Trial,targets:&[Trial])->Summary{
    let count=|predicate:fn(&super::super::Outcome)->bool|{
        targets.iter().filter_map(|t|t.outcome.as_ref()).filter(|o|predicate(o)).count() as u8
    };
    let passed=count(|o|o.passed);
    Summary{total_budget:12,source_actions:source.events.len() as u8,
        target_actions:targets.iter().map(|t|t.events.len() as u8).sum(),
        memory_bytes:4,carried_write_bytes:4,passed,all_passed:passed==3,
        science_correct:count(|o|o.science_correct),composition_correct:count(|o|o.composition_correct),
        routing_correct:count(|o|o.routing_correct),production_correct:count(|o|o.production.passed)}
}
pub fn reference(plan:Plan)->Report{
    // Same source experience in every mode; only the injected carry differs.
    let source=experience(plan.sequence.source());
    let memory=match plan.mode{
        Mode::Learned=>learned(&source.events).unwrap(),
        Mode::Random(draw)=>record(draw/8,draw%8),
        Mode::Oracle=>{
            let i=plan.sequence.target(0);record(i.law,i.mapping)
        },
    };
    let targets=(0..TARGETS).map(|k|target_reference(plan.sequence.target(k),3,Some(memory),false))
        .collect::<Vec<_>>();
    let summary=summarize(&source,&targets);
    Report{plan,source,memory,targets,summary}
}
// Distinct literal mapping model for injection and policy checks.
const TABLE:[[u8;4];8]=[[0,1,2,3],[1,0,3,2],[2,3,0,1],[3,2,1,0],
    [0,2,1,3],[1,3,0,2],[2,0,3,1],[3,1,2,0]];
fn unpack(v:u8)->[u8;2]{[if v>=2{93}else{17},if v%2==1{93}else{17}]}
fn pack(s:[u8;2])->Option<u8>{
    if !s.iter().all(|&x|x==17||x==93){return None;}
    Some(u8::from(s[0]==93)*2+u8::from(s[1]==93))
}
/// Fixed-policy consistency, not authentication or external process reset.
/// Checks the source, injected record, exact target action sequence, grades,
/// membership and accounting; does not call reference/target_reference.
pub fn verify(r:&Report)->bool{
    let p=r.plan.sequence;
    if r.source.instance!=p.source()||r.source.initial.budget!=3||r.source.status!=Status::Exhausted
        ||!super::super::verify(&r.source)||r.source.events.len()!=3||r.targets.len()!=TARGETS{return false;}
    let e=&r.source.events;
    if e[0].action!=EXPERIMENT||e[1].action!=Action::Calibrate(0)||e[2].action!=Action::Calibrate(1){return false;}
    let (Reply::Experiment(v),Reply::Signal(a),Reply::Signal(b))=(e[0].reply,e[1].reply,e[2].reply) else{return false;};
    let (Some(a),Some(b))=(pack(a),pack(b)) else{return false;};
    let expected=match r.plan.mode{
        Mode::Learned=>[1,u8::from(!v),a,b],
        Mode::Random(draw) if draw<16=>[1,draw/8,TABLE[(draw%8) as usize][0],TABLE[(draw%8) as usize][1]],
        Mode::Random(_)=>return false,
        Mode::Oracle=>{
            let i=p.target(0);let t=TABLE[i.mapping as usize];[1,i.law,t[0],t[1]]
        },
    };
    if Knowledge::capture(expected)!=Some(r.memory){return false;}
    let [_,law,a,b]=expected;
    let codes=[a,b,b^3,a^3].map(unpack);
    let mut s=Summary{total_budget:12,source_actions:3,target_actions:0,memory_bytes:4,
        carried_write_bytes:4,passed:0,all_passed:false,science_correct:0,composition_correct:0,
        routing_correct:0,production_correct:0};
    for (k,t) in r.targets.iter().enumerate(){
        if t.instance!=p.target(k)||t.initial.budget!=3||t.status!=Status::Completed
            ||t.events.len()!=3||!super::super::verify(t){return false;}
        let Reply::Signal(signal)=t.events[0].reply else{return false;};
        let expected_port=u8::from(signal==codes[1]);
        if t.events[0].action!=Action::Receive||t.events[1].action!=Action::Send(codes[law as usize])
            ||t.events[2].action!=(Action::Submit{port:expected_port,composition:codes[3],controller:design(law)})
        {return false;}
        let Some(o)=&t.outcome else{return false;};
        s.target_actions+=3;s.passed+=u8::from(o.passed);
        s.science_correct+=u8::from(o.science_correct);s.composition_correct+=u8::from(o.composition_correct);
        s.routing_correct+=u8::from(o.routing_correct);s.production_correct+=u8::from(o.production.passed);
    }
    s.all_passed=s.passed==3;
    r.summary==s
}

#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn all_paired_sequences_and_independent_draws(){
        for shift in [Shift::Stable,Shift::Law,Shift::Mapping,Shift::Both]{
            let mut counts=[[0u32;5];3];
            for law in 0..2{for m in 0..8{for port in 0..2{
                let modes=std::iter::once(Mode::Learned).chain((0..16).map(Mode::Random)).chain([Mode::Oracle]);
                for mode in modes{
                    let p=Plan::new(law,m,[port,port^1,port],shift,mode).unwrap();
                    let r=reference(p);assert!(verify(&r));
                    let s=r.summary;
                    assert_eq!((s.total_budget,s.source_actions,s.target_actions,s.memory_bytes,s.carried_write_bytes),(12,3,9,4,4));
                    let (gl,gm,index)=match mode{
                        Mode::Learned=>(law,m,0),
                        Mode::Random(d)=>(d/8,d%8,1),
                        Mode::Oracle=>{let i=p.sequence.target(0);(i.law,i.mapping,2)},
                    };
                    let g=TABLE[gm as usize];
                    for (k,t) in r.targets.iter().enumerate(){
                        let i=p.sequence.target(k);let actual=TABLE[i.mapping as usize];
                        let o=t.outcome.as_ref().unwrap();
                        let science=gl==i.law;
                        let composition=g[3]==actual[3];
                        let port=u8::from(actual[i.port as usize]==g[1]);
                        let route=port==i.port&&g[gl as usize]==actual[i.law as usize];
                        assert_eq!((o.science_correct,o.composition_correct,o.routing_correct),(science,composition,route));
                        assert_eq!(o.passed,science&&composition&&route);
                        if science{assert!(o.production.passed);}
                    }
                    for (a,b) in counts[index].iter_mut().zip([s.passed,u8::from(s.all_passed),s.science_correct,s.composition_correct,s.routing_correct]){
                        *a+=u32::from(b);
                    }
                }
            }}}
            assert_eq!(counts[0],match shift{
                Shift::Stable=>[96,32,96,96,96],Shift::Law=>[0,0,0,96,0],
                Shift::Mapping=>[0,0,96,0,0],Shift::Both=>[0,0,0,0,0],
            });
            assert_eq!(counts[1],[120,32,768,384,192]);
            assert_eq!(counts[2],[96,32,96,96,96]);
        }
    }
    #[test]
    fn random_draws_are_all_valid_distinct_records(){
        let mut records=Vec::new();
        for d in 0..16{
            let b=record(d/8,d%8).bytes();
            assert!(Knowledge::capture(b).is_some());assert!(!records.contains(&b));records.push(b);
        }
        assert!(Plan::new(0,0,[0;3],Shift::Stable,Mode::Random(16)).is_none());
        assert!(Plan::new(2,0,[0;3],Shift::Stable,Mode::Learned).is_none());
        assert!(Plan::new(0,8,[0;3],Shift::Stable,Mode::Oracle).is_none());
        assert!(Plan::new(0,0,[0,2,0],Shift::Stable,Mode::Oracle).is_none());
    }
    #[test]
    fn reject_mutated_content_or_membership(){
        let r=reference(Plan::new(1,7,[0,1,0],Shift::Both,Mode::Random(3)).unwrap());
        assert!(verify(&r));
        let mut b=r.clone();b.memory=record(1,7);assert!(!verify(&b));
        let mut b=r.clone();b.plan.mode=Mode::Random(4);assert!(!verify(&b));
        let mut b=r.clone();b.plan.mode=Mode::Learned;assert!(!verify(&b));
        let mut b=r.clone();b.targets.swap(0,1);assert!(!verify(&b));
        let mut b=r.clone();b.targets.pop();assert!(!verify(&b));
        let mut b=r.clone();b.source.events.swap(1,2);assert!(!verify(&b));
        let mut b=r.clone();b.targets[0].events[1].action=Action::Send([93,93]);assert!(!verify(&b));
        let mut b=r.clone();b.summary.all_passed=!b.summary.all_passed;assert!(!verify(&b));
        let mut b=r.clone();b.summary.carried_write_bytes=0;assert!(!verify(&b));
        // Same bytes can arise by coincidence from different interventions;
        // consistency is not proof of the historical source of those bytes.
        let a=reference(Plan::new(0,0,[0,1,0],Shift::Stable,Mode::Learned).unwrap());
        let b=reference(Plan::new(0,0,[0,1,0],Shift::Stable,Mode::Random(0)).unwrap());
        assert_eq!((a.memory,a.targets,a.summary),(b.memory,b.targets,b.summary));
    }
}

//! Separate public diagnostic: bounded residual and scheduled rechecks.
//! Fixed policies, no grade feedback; original change_detection v1 unchanged.
use super::{mix,View,WORLDS,VISITS,EPISODES,BUDGET,UNKNOWN};

pub mod pooled;
pub mod information;

pub const VERSION:u8=1;
pub const MEMORY_BYTES:u8=7;
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Scenario{Stable,Detectable,Aliased,Mixed}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Policy{Retain,Residual,Periodic(u8),Hybrid(u8)}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Plan{seed:u64,scenario:Scenario,policy:Policy}
impl Plan{
    pub fn new(seed:u64,scenario:Scenario,policy:Policy)->Option<Self>{
        if matches!(policy,Policy::Periodic(v)|Policy::Hybrid(v) if v==0||usize::from(v)>=VISITS){return None;}
        Some(Self{seed,scenario,policy})
    }
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Memory{laws:[u8;WORLDS],checked:u8}
impl Memory{
    pub fn empty()->Self{Self{laws:[UNKNOWN;WORLDS],checked:0}}
    pub fn capture(raw:[u8;7])->Option<Self>{
        let laws:[u8;6]=raw[..6].try_into().ok()?;
        let checked=raw[6];
        (checked<64&&laws.iter().enumerate().all(|(i,&x)|
            x<4||(x==UNKNOWN&&checked&(1<<i)==0))).then_some(Self{laws,checked})
    }
    pub fn bytes(self)->[u8;7]{
        [self.laws[0],self.laws[1],self.laws[2],self.laws[3],self.laws[4],self.laws[5],self.checked]
    }
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Episode{
    pub view:View,pub memory_in:Memory,pub query_reply:Option<u8>,
    pub submitted:u8,pub memory_out:Memory,pub passed:bool,
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Summary{
    pub budget:u16,pub used:u16,pub passed:u16,pub queries:u16,
    pub residual_alarms:u16,pub corrections:u16,pub redundant_checks:u16,
    pub errors_by_kind:[u16;3],pub rechecks_by_kind:[u16;3],
    pub peak_carried_bytes:u8,pub logical_writes:u16,
}
impl Summary{
    fn new()->Self{Self{budget:BUDGET,used:0,passed:0,queries:0,residual_alarms:0,
        corrections:0,redundant_checks:0,errors_by_kind:[0;3],rechecks_by_kind:[0;3],
        peak_carried_bytes:MEMORY_BYTES,logical_writes:u16::from(MEMORY_BYTES)}}
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Report{pub plan:Plan,pub episodes:Vec<Episode>,pub summary:Summary}
struct World{initial:[u8;6],change:[u8;6],kind:[u8;6]}
fn world(p:Plan)->World{
    let offset=(mix(p.seed^0x2000)%3) as usize;
    World{
        initial:std::array::from_fn(|w|(mix(p.seed^w as u64)&3) as u8),
        change:std::array::from_fn(|w|10+(mix(p.seed^0x1000^w as u64)%30) as u8),
        kind:std::array::from_fn(|w|match p.scenario{
            Scenario::Stable=>0,Scenario::Detectable=>1,Scenario::Aliased=>2,
            Scenario::Mixed=>((w+offset)%3) as u8,
        }),
    }
}
fn truth(w:&World,id:usize,visit:u8)->u8{
    w.initial[id]^if visit>=w.change[id]{w.kind[id]}else{0}
}
/// Uses only visible parity, visit and the seven-byte carried memory.
fn query(policy:Policy,v:View,m:Memory)->bool{
    let id=usize::from(v.world);let prior=m.laws[id];
    if prior==UNKNOWN{return true;}
    if m.checked&(1<<id)!=0{return false;}
    let residual=prior&1!=v.sensor;
    match policy{
        Policy::Retain=>false,Policy::Residual=>residual,
        Policy::Periodic(at)=>v.visit==at,
        Policy::Hybrid(at)=>residual||v.visit==at,
    }
}
pub fn reference(p:Plan)->Report{
    let w=world(p);let mut m=Memory::empty();let mut s=Summary::new();
    let mut episodes=Vec::with_capacity(EPISODES);
    for k in 0..EPISODES{
        let id=k%WORLDS;let visit=(k/WORLDS) as u8;let actual=truth(&w,id,visit);
        let v=View{world:id as u8,visit,sensor:actual&1};let prior=m.laws[id];let memory_in=m;
        s.residual_alarms+=u16::from(prior!=UNKNOWN&&prior&1!=v.sensor);
        let reply=query(p.policy,v,m).then_some(actual);
        if let Some(value)=reply{
            s.queries+=1;
            if prior!=UNKNOWN{
                m.checked|=1<<id;s.logical_writes+=1;
                s.rechecks_by_kind[usize::from(w.kind[id])]+=1;
                if prior==value{s.redundant_checks+=1;}else{s.corrections+=1;}
            }
            if prior!=value{m.laws[id]=value;s.logical_writes+=1;}
        }
        let submitted=m.laws[id];let passed=submitted==actual;
        s.used+=1+u16::from(reply.is_some());s.passed+=u16::from(passed);
        s.errors_by_kind[usize::from(w.kind[id])]+=u16::from(!passed);
        episodes.push(Episode{view:v,memory_in,query_reply:reply,submitted,memory_out:m,passed});
    }
    Report{plan:p,episodes,summary:s}
}
/// Replay fixed policy independently of query(), with separate byte-level
/// state and accounting. Shares public generator; not process attestation.
pub fn verify(r:&Report)->bool{
    if r.episodes.len()!=EPISODES{return false;}
    let w=world(r.plan);let mut raw=[255,255,255,255,255,255,0];let mut s=Summary::new();
    for (k,e) in r.episodes.iter().enumerate(){
        let id=k%6;let visit=(k/6) as u8;let kind=usize::from(w.kind[id]);
        let actual=if visit<w.change[id]{w.initial[id]}else{w.initial[id]^w.kind[id]};
        let old=raw[id];let sensor=actual%2;let mismatch=visit!=0&&old%2!=sensor;
        if e.view!=(View{world:id as u8,visit,sensor})||e.memory_in.bytes()!=raw{return false;}
        let check=if visit==0{true}else if raw[6]&(1<<id)!=0{false}else{
            match r.plan.policy{
                Policy::Retain=>false,Policy::Residual=>mismatch,
                Policy::Periodic(at)=>visit==at,
                Policy::Hybrid(at)=>visit==at||mismatch,
            }
        };
        if e.query_reply!=check.then_some(actual){return false;}
        if check{
            s.queries+=1;
            if visit!=0{
                raw[6]+=1<<id;s.logical_writes+=1;s.rechecks_by_kind[kind]+=1;
                if old==actual{s.redundant_checks+=1;}else{s.corrections+=1;}
            }
            if old!=actual{raw[id]=actual;s.logical_writes+=1;}
        }
        let correct=raw[id]==actual;
        if e.memory_out.bytes()!=raw||e.submitted!=raw[id]||e.passed!=correct{return false;}
        s.used+=1+u16::from(check);s.passed+=u16::from(correct);
        s.residual_alarms+=u16::from(mismatch);s.errors_by_kind[kind]+=u16::from(!correct);
        if s.used+(EPISODES-1-k) as u16>BUDGET{return false;}
    }
    s==r.summary
}
#[cfg(test)]
mod tests{
    use super::*;
    const POLICIES:[Policy;8]=[Policy::Retain,Policy::Residual,Policy::Periodic(25),
        Policy::Periodic(30),Policy::Periodic(39),Policy::Hybrid(25),Policy::Hybrid(30),Policy::Hybrid(39)];
    #[test]
    fn closed_form_paired_worlds(){
        for seed in (0..64).chain([42,u64::MAX]){
            for scenario in [Scenario::Stable,Scenario::Detectable,Scenario::Aliased,Scenario::Mixed]{
                for policy in POLICIES{
                    let p=Plan::new(seed,scenario,policy).unwrap();let w=world(p);let r=reference(p);
                    assert!(verify(&r));let mut errors=[0u16;3];let mut checks=[0u16;3];
                    let mut corrections=0;let mut redundant=0;
                    for id in 0..6{
                        let c=w.change[id];let kind=w.kind[id];let detectable=kind==1;
                        let at=match policy{
                            Policy::Retain=>None,
                            Policy::Residual=>detectable.then_some(c),
                            Policy::Periodic(q)=>Some(q),
                            Policy::Hybrid(q)=>Some(if detectable{c.min(q)}else{q}),
                        };
                        if let Some(q)=at{
                            checks[kind as usize]+=1;
                            if kind!=0&&q>=c{corrections+=1;}else{redundant+=1;}
                        }
                        if kind!=0{
                            errors[kind as usize]+=u16::from(match at{
                                Some(q) if q>=c=>q-c,_=>50-c,
                            });
                        }
                        let rechecks:Vec<_>=r.episodes.iter().filter(|e|
                            e.view.world==id as u8&&e.view.visit>0&&e.query_reply.is_some()).map(|e|e.view.visit).collect();
                        assert_eq!(rechecks,at.into_iter().collect::<Vec<_>>());
                    }
                    let s=r.summary;assert_eq!(s.errors_by_kind,errors);assert_eq!(s.rechecks_by_kind,checks);
                    assert_eq!(s.passed,300-errors.iter().sum::<u16>());
                    assert_eq!(s.queries,6+checks.iter().sum::<u16>());
                    assert_eq!(s.used,300+s.queries);assert!(s.used<=312);
                    assert_eq!((s.corrections,s.redundant_checks),(corrections,redundant));
                    assert_eq!(s.logical_writes,13+corrections+checks.iter().sum::<u16>());
                    assert_eq!(s.peak_carried_bytes,7);
                    if scenario==Scenario::Mixed{
                        for kind in 0..3{assert_eq!(w.kind.iter().filter(|&&x|x==kind).count(),2);}
                    }
                }
            }
        }
    }
    #[test]
    fn terminal_audit_cannot_preempt_late_detectable_change(){
        for seed in [0,1,42,u64::MAX]{
            let p=Plan::new(seed,Scenario::Mixed,Policy::Hybrid(39)).unwrap();
            let r=reference(p);assert!(verify(&r));
            assert_eq!(r.summary.errors_by_kind[0..2],[0,0]);
            assert_eq!(r.summary.corrections,4);assert_eq!(r.summary.redundant_checks,2);
            assert_eq!(r.summary.queries,12);
        }
    }
    #[test]
    fn aliased_and_stable_indistinguishable_without_recheck(){
        let a=reference(Plan::new(42,Scenario::Stable,Policy::Residual).unwrap());
        let b=reference(Plan::new(42,Scenario::Aliased,Policy::Residual).unwrap());
        for (x,y) in a.episodes.iter().zip(&b.episodes){
            assert_eq!((x.view,x.memory_in,x.query_reply,x.submitted,x.memory_out),
                (y.view,y.memory_in,y.query_reply,y.submitted,y.memory_out));
        }
        assert_eq!(a.summary.passed,300);assert!(b.summary.passed<300);
    }
    #[test]
    fn reject_mutations_and_bounds(){
        for policy in [Policy::Periodic(0),Policy::Hybrid(50),Policy::Periodic(255)]{
            assert!(Plan::new(0,Scenario::Mixed,policy).is_none());
        }
        assert!(Plan::new(0,Scenario::Mixed,Policy::Hybrid(49)).is_some());
        assert_eq!(Memory::capture(Memory::empty().bytes()),Some(Memory::empty()));
        for bytes in [[255,255,255,255,255,255,1],[0,0,0,0,0,0,64],[4,0,0,0,0,0,0]]{
            assert!(Memory::capture(bytes).is_none());
        }
        let r=reference(Plan::new(42,Scenario::Mixed,Policy::Hybrid(39)).unwrap());
        let mut bad=r.clone();bad.plan.policy=Policy::Retain;assert!(!verify(&bad));
        let mut bad=r.clone();bad.episodes[0].query_reply=None;assert!(!verify(&bad));
        let mut bad=r.clone();bad.episodes[6].view.sensor^=1;assert!(!verify(&bad));
        let mut bad=r.clone();bad.episodes[0].memory_out.checked=1;assert!(!verify(&bad));
        let mut bad=r.clone();bad.episodes[0].submitted^=2;assert!(!verify(&bad));
        let mut bad=r.clone();bad.episodes[0].passed=false;assert!(!verify(&bad));
        let mut bad=r.clone();bad.episodes.swap(0,1);assert!(!verify(&bad));
        let mut bad=r.clone();bad.episodes.pop();assert!(!verify(&bad));
        let mut bad=r.clone();bad.summary.errors_by_kind[2]+=1;assert!(!verify(&bad));
        let mut bad=r.clone();bad.summary.logical_writes+=1;assert!(!verify(&bad));
    }
}

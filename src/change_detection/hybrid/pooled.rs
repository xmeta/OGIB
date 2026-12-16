//! Shared recheck allowance on the existing public hybrid generator.
use super::{world,truth,Plan as OldPlan,Policy as OldPolicy,Scenario,View,VISITS,EPISODES,UNKNOWN};
pub const VERSION:u8=1;
pub const MEMORY_BYTES:u8=13;
pub const LATE:u8=39;
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Policy{Local(u8),Pool{early:u8,reserve:u8}}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Plan{seed:u64,scenario:Scenario,policy:Policy,cap:u8}
impl Plan{
    pub fn new(seed:u64,scenario:Scenario,policy:Policy,cap:u8)->Option<Self>{
        let valid=match policy{
            Policy::Local(q)=>cap==6&&q>0&&usize::from(q)<VISITS,
            Policy::Pool{early,reserve}=>early>0&&early<LATE&&reserve<=cap,
        };
        (cap<=6&&valid).then_some(Self{seed,scenario,policy,cap})
    }
    pub fn budget(self)->u16{306+u16::from(self.cap)}
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Memory([u8;13]);
impl Memory{
    pub fn empty()->Self{let mut a=[0;13];a[..6].fill(UNKNOWN);Self(a)}
    pub fn capture(a:[u8;13])->Option<Self>{
        let n:u16=a[6..12].iter().map(|&x|u16::from(x)).sum();
        (n<=6&&n==u16::from(a[12])&&(0..6).all(|i|
            a[i]<4||(a[i]==UNKNOWN&&a[6+i]==0))).then_some(Self(a))
    }
    pub fn bytes(self)->[u8;13]{self.0}
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Episode{pub view:View,pub memory_in:Memory,pub query_reply:Option<u8>,
    pub submitted:u8,pub memory_out:Memory,pub passed:bool}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Summary{pub cap:u16,pub used:u16,pub passed:u16,pub queries:u16,
    pub corrections:u16,pub redundant:u16,pub repeated:u16,pub errors_by_kind:[u16;3],
    pub rechecks_by_world:[u8;6],pub logical_writes:u16,pub peak_carried_bytes:u8}
impl Summary{
    fn new(p:Plan)->Self{Self{cap:p.budget(),used:0,passed:0,queries:0,corrections:0,
        redundant:0,repeated:0,errors_by_kind:[0;3],rechecks_by_world:[0;6],
        logical_writes:13,peak_carried_bytes:13}}
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Report{pub plan:Plan,pub episodes:Vec<Episode>,pub summary:Summary}
fn query(p:Plan,v:View,m:Memory)->bool{
    let i=usize::from(v.world);
    if m.0[i]==UNKNOWN{return true;}
    if m.0[12]>=p.cap{return false;}
    let mismatch=m.0[i]&1!=v.sensor;let unchecked=m.0[6+i]==0;
    match p.policy{
        Policy::Local(q)=>unchecked&&(mismatch||v.visit==q),
        Policy::Pool{early,reserve}=>mismatch||unchecked&&
            (v.visit==LATE||v.visit==early&&m.0[12]<p.cap-reserve),
    }
}
pub fn reference(p:Plan)->Report{
    let w=world(OldPlan::new(p.seed,p.scenario,OldPolicy::Retain).unwrap());
    let mut m=Memory::empty();let mut s=Summary::new(p);
    let mut episodes=Vec::with_capacity(EPISODES);
    for k in 0..EPISODES{
        let i=k%6;let visit=(k/6) as u8;let actual=truth(&w,i,visit);
        let view=View{world:i as u8,visit,sensor:actual&1};let before=m;let old=m.0[i];
        let reply=query(p,view,m).then_some(actual);
        if let Some(value)=reply{
            s.queries+=1;
            if old!=UNKNOWN{
                s.repeated+=u16::from(m.0[6+i]>0);
                m.0[6+i]+=1;m.0[12]+=1;s.logical_writes+=2;s.rechecks_by_world[i]+=1;
                if old==value{s.redundant+=1;}else{s.corrections+=1;}
            }
            if old!=value{m.0[i]=value;s.logical_writes+=1;}
        }
        let submitted=m.0[i];let passed=submitted==actual;
        s.passed+=u16::from(passed);s.used+=1+u16::from(reply.is_some());
        s.errors_by_kind[w.kind[i] as usize]+=u16::from(!passed);
        episodes.push(Episode{view,memory_in:before,query_reply:reply,submitted,memory_out:m,passed});
    }
    Report{plan:p,episodes,summary:s}
}
/// Separate event and byte accounting reconstruction; shared public generator.
pub fn verify(r:&Report)->bool{
    let p=r.plan;
    if r.episodes.len()!=300{return false;}
    let w=world(OldPlan::new(p.seed,p.scenario,OldPolicy::Retain).unwrap());
    let mut laws=[255;6];let mut checks=[0u8;6];let mut spent=0u8;let mut s=Summary::new(p);
    let bytes=|laws:[u8;6],checks:[u8;6],spent:u8|{
        let mut raw=[0;13];raw[..6].copy_from_slice(&laws);raw[6..12].copy_from_slice(&checks);raw[12]=spent;raw
    };
    for (k,e) in r.episodes.iter().enumerate(){
        let i=k%6;let v=(k/6) as u8;let actual=w.initial[i]^if v>=w.change[i]{w.kind[i]}else{0};
        let sensor=actual%2;let mismatch=v!=0&&laws[i]%2!=sensor;
        if e.view!=(View{world:i as u8,visit:v,sensor})||e.memory_in.bytes()!=bytes(laws,checks,spent){return false;}
        let check=if v==0{true}else if spent==p.cap{false}else{match p.policy{
            Policy::Local(q)=>checks[i]==0&&(v==q||mismatch),
            Policy::Pool{early,reserve}=>{
                if mismatch{true}else if checks[i]!=0{false}else{
                    v==39||(v==early&&spent+reserve<p.cap)
                }
            },
        }};
        if e.query_reply!=check.then_some(actual){return false;}
        if check{
            s.queries+=1;
            if v!=0{
                s.repeated+=u16::from(checks[i]!=0);
                spent+=1;checks[i]+=1;s.logical_writes+=2;
                if laws[i]==actual{s.redundant+=1;}else{s.corrections+=1;}
            }
            if laws[i]!=actual{laws[i]=actual;s.logical_writes+=1;}
        }
        let passed=laws[i]==actual;
        if e.submitted!=laws[i]||e.passed!=passed||e.memory_out.bytes()!=bytes(laws,checks,spent){return false;}
        s.used+=1+u16::from(check);s.passed+=u16::from(passed);
        s.errors_by_kind[w.kind[i] as usize]+=u16::from(!passed);
        if s.used+(299-k) as u16>p.budget(){return false;}
    }
    s.rechecks_by_world=checks;s==r.summary
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn paired_controls_and_budget(){
        for seed in (0..64).chain([u64::MAX]){
            for scenario in [Scenario::Stable,Scenario::Detectable,Scenario::Aliased,Scenario::Mixed]{
                for q in [1,25,37,39,49]{
                    let local=reference(Plan::new(seed,scenario,Policy::Local(q),6).unwrap());
                    let old=super::super::reference(OldPlan::new(seed,scenario,OldPolicy::Hybrid(q)).unwrap());
                    assert!(verify(&local));
                    assert_eq!((local.summary.passed,local.summary.queries),(old.summary.passed,old.summary.queries));
                }
                for early in [1,25,37,38]{
                    for cap in 0..=6{for reserve in 0..=cap{
                        let r=reference(Plan::new(seed,scenario,Policy::Pool{early,reserve},cap).unwrap());
                        assert!(verify(&r));let s=r.summary;
                        assert!(s.used<=306+u16::from(cap));assert_eq!(s.used,300+s.queries);
                        assert_eq!(s.queries,6+u16::from(s.rechecks_by_world.iter().sum::<u8>()));
                        assert_eq!(s.repeated,s.rechecks_by_world.iter().map(|&n|u16::from(n.saturating_sub(1))).sum::<u16>());
                        assert_eq!(s.logical_writes,19+2*(s.queries-6)+s.corrections);
                        if cap==0{assert_eq!(s.queries,6);}
                        if scenario==Scenario::Stable{assert_eq!(s.passed,300);}
                        if cap==6&&(reserve==0||reserve==6){
                            let q=if reserve==0{early}else{39};
                            let old=super::super::reference(OldPlan::new(seed,scenario,OldPolicy::Hybrid(q)).unwrap());
                            assert_eq!((s.passed,s.queries),(old.summary.passed,old.summary.queries));
                        }
                    }}
                }
            }
        }
    }
    #[test]
    fn paired_mixed_summary_and_repeated_checks(){
        let expected=[16776,17347,17364,17231,17355,17375,17341];
        let repeats=[0,39,35,23,13,3,0];
        for reserve in 0..=6{
            let (mut passed,mut repeated,mut used)=(0u32,0u32,0u32);
            for seed in 0..64{
                let r=reference(Plan::new(seed,Scenario::Mixed,Policy::Pool{early:25,reserve},6).unwrap());
                assert!(verify(&r));let s=r.summary;
                passed+=u32::from(s.passed);repeated+=u32::from(s.repeated);used+=u32::from(s.used);
            }
            assert_eq!((passed,repeated,used),(expected[reserve as usize],repeats[reserve as usize],312*64));
        }
    }
    #[test]
    fn mutations_and_invalid_records(){
        for policy in [Policy::Pool{early:0,reserve:0},Policy::Pool{early:39,reserve:0},Policy::Pool{early:25,reserve:7}]{
            assert!(Plan::new(0,Scenario::Mixed,policy,6).is_none());
        }
        assert!(Plan::new(0,Scenario::Mixed,Policy::Local(25),5).is_none());
        assert!(Plan::new(0,Scenario::Mixed,Policy::Pool{early:25,reserve:0},7).is_none());
        let r=reference(Plan::new(42,Scenario::Mixed,Policy::Pool{early:25,reserve:2},6).unwrap());
        let mut b=r.clone();b.episodes.pop();assert!(!verify(&b));
        let mut b=r.clone();b.episodes[0].query_reply=None;assert!(!verify(&b));
        let mut b=r.clone();b.episodes[0].submitted^=1;assert!(!verify(&b));
        let mut b=r.clone();b.episodes[0].memory_out.0[12]=1;assert!(!verify(&b));
        let mut b=r.clone();b.summary.used+=1;assert!(!verify(&b));
        let mut b=r.clone();b.summary.rechecks_by_world[0]+=1;assert!(!verify(&b));
        let mut b=r.clone();b.summary.repeated+=1;assert!(!verify(&b));
        let mut a=Memory::empty().bytes();a[12]=1;assert!(Memory::capture(a).is_none());
        a[6]=1;assert!(Memory::capture(a).is_none());
        assert_eq!(Memory::capture(Memory::empty().bytes()),Some(Memory::empty()));
    }
}

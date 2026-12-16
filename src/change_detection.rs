//! Public D3/D2 change-detection diagnostic. No private evaluation assets.
pub mod hybrid;
pub mod noisy;

pub const VERSION:u8=1;
pub const WORLDS:usize=6;
pub const VISITS:usize=50;
pub const EPISODES:usize=WORLDS*VISITS;
pub const BUDGET:u16=312;
const UNKNOWN:u8=255;

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Shift{Stable,Detectable,Aliased}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Policy{Residual,Periodic,Retain}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Plan{seed:u64,shift:Shift,policy:Policy}
impl Plan{pub fn new(seed:u64,shift:Shift,policy:Policy)->Self{Self{seed,shift,policy}}}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct View{pub world:u8,pub visit:u8,pub sensor:u8}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Memory([u8;WORLDS]);
impl Memory{
    pub fn empty()->Self{Self([UNKNOWN;WORLDS])}
    pub fn capture(bytes:[u8;WORLDS])->Option<Self>{
        bytes.iter().all(|&x|x<4||x==UNKNOWN).then_some(Self(bytes))
    }
    pub fn bytes(self)->[u8;WORLDS]{self.0}
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Episode{
    pub view:View,pub memory_in:Memory,pub prediction_mismatch:bool,
    pub query_reply:Option<u8>,pub submitted:u8,pub memory_out:Memory,
    pub passed:bool,
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Summary{
    pub budget:u16,pub used:u16,pub queries:u16,pub passed:u16,
    pub residual_alarms:u16,pub stale_errors:u16,pub corrections:u16,
    pub redundant_checks:u16,pub peak_carried_bytes:u8,pub logical_writes:u16,
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Report{pub plan:Plan,pub episodes:Vec<Episode>,pub summary:Summary}
struct World{initial:[u8;WORLDS],change:[u8;WORLDS],after:[u8;WORLDS]}
fn mix(mut x:u64)->u64{
    x=x.wrapping_add(0x9e3779b97f4a7c15);
    x=(x^(x>>30)).wrapping_mul(0xbf58476d1ce4e5b9);
    x=(x^(x>>27)).wrapping_mul(0x94d049bb133111eb);x^(x>>31)
}
fn world(p:Plan)->World{
    let initial=std::array::from_fn(|w|(mix(p.seed^w as u64)&3) as u8);
    let change=std::array::from_fn(|w|10+(mix(p.seed^0x1000^w as u64)%30) as u8);
    let delta=match p.shift{Shift::Stable=>0,Shift::Detectable=>1,Shift::Aliased=>2};
    let after=initial.map(|x|x^delta);
    World{initial,change,after}
}
fn law(w:&World,id:usize,visit:u8)->u8{if visit<w.change[id]{w.initial[id]}else{w.after[id]}}
fn empty_summary()->Summary{
    Summary{budget:BUDGET,used:0,queries:0,passed:0,residual_alarms:0,stale_errors:0,
        corrections:0,redundant_checks:0,peak_carried_bytes:6,logical_writes:6}
}
/// The policy sees only current sensor and explicitly carried memory.
/// Sensor is the outcome of a fixed parity experiment, not a revision label.
fn query(policy:Policy,v:View,prior:u8,slots:u16)->bool{
    slots>0&&(prior==UNKNOWN||match policy{
        Policy::Residual=>prior&1!=v.sensor,
        Policy::Periodic=>v.visit==25,
        Policy::Retain=>false,
    })
}
pub fn reference(p:Plan)->Report{
    let truth=world(p);
    let mut memory=Memory::empty();let mut summary=empty_summary();
    let mut episodes=Vec::with_capacity(EPISODES);
    for k in 0..EPISODES{
        let id=k%WORLDS;let visit=(k/WORLDS) as u8;let actual=law(&truth,id,visit);
        let v=View{world:id as u8,visit,sensor:actual&1};
        let memory_in=memory;let prior=memory.0[id];
        let mismatch=prior!=UNKNOWN&&prior&1!=v.sensor;
        let slots=BUDGET-summary.used-(EPISODES-k) as u16;
        let reply=if query(p.policy,v,prior,slots){Some(actual)}else{None};
        if let Some(value)=reply{
            summary.queries+=1;
            if prior==value{summary.redundant_checks+=1;}
            else{memory.0[id]=value;summary.logical_writes+=1;if prior!=UNKNOWN{summary.corrections+=1;}}
        }
        let submitted=if memory.0[id]==UNKNOWN{v.sensor}else{memory.0[id]};
        let passed=submitted==actual;
        summary.used+=1+u16::from(reply.is_some());
        summary.passed+=u16::from(passed);
        summary.residual_alarms+=u16::from(mismatch);
        summary.stale_errors+=u16::from(!passed&&prior!=UNKNOWN&&reply.is_none());
        episodes.push(Episode{view:v,memory_in,prediction_mismatch:mismatch,query_reply:reply,
            submitted,memory_out:memory,passed});
    }
    Report{plan:p,episodes,summary}
}
/// Check fixed diagnostic label and exact allowed actions separately from
/// reference/query. Generator shared; not an authenticated agent verifier.
pub fn verify(r:&Report)->bool{
    if r.episodes.len()!=300{return false;}
    let w=world(r.plan);let mut mem=[255u8;6];let mut s=empty_summary();
    for (k,e) in r.episodes.iter().enumerate(){
        let id=k%6;let visit=(k/6) as u8;
        let value=if visit>=w.change[id]{w.after[id]}else{w.initial[id]};
        let sensor=value%2;let old=mem[id];let mismatch=old!=255&&old%2!=sensor;
        if e.view!=(View{world:id as u8,visit,sensor})||e.memory_in.bytes()!=mem
            ||e.prediction_mismatch!=mismatch{return false;}
        // Fixed diagnostic schedules: all policies learn on first visit;
        // thereafter only a residual or one scheduled check can trigger.
        let should_query=visit==0||match r.plan.policy{
            Policy::Residual=>mismatch,
            Policy::Periodic=>visit==25,
            Policy::Retain=>false,
        };
        if e.query_reply!=should_query.then_some(value){return false;}
        if should_query{
            s.queries+=1;
            if old==value{s.redundant_checks+=1;}else{
                s.logical_writes+=1;if old!=255{s.corrections+=1;}mem[id]=value;
            }
        }
        if e.memory_out.bytes()!=mem||e.submitted!=mem[id]||e.passed!=(e.submitted==value){return false;}
        s.used+=1+u16::from(should_query);s.passed+=u16::from(e.passed);
        s.residual_alarms+=u16::from(mismatch);
        s.stale_errors+=u16::from(!e.passed&&old!=255&&!should_query);
        if s.used+(299-k) as u16>BUDGET{return false;}
    }
    s==r.summary
}

#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn all_shift_policy_combinations_and_accounting(){
        for seed in [0,1,42,u64::MAX]{
            for shift in [Shift::Stable,Shift::Detectable,Shift::Aliased]{
                for policy in [Policy::Residual,Policy::Periodic,Policy::Retain]{
                    let p=Plan::new(seed,shift,policy);let r=reference(p);
                    assert!(verify(&r));let s=r.summary;let w=world(p);
                    let errors:u16=(0..6).map(|id|{
                        if shift==Shift::Stable{return 0;}
                        let c=u16::from(w.change[id]);
                        match policy{
                            Policy::Residual if shift==Shift::Detectable=>0,
                            Policy::Periodic if c<=25=>25-c,
                            _=>50-c,
                        }
                    }).sum();
                    assert_eq!(s.passed,300-errors);assert_eq!(s.stale_errors,errors);
                    let expected_queries=if policy==Policy::Periodic||
                        (policy==Policy::Residual&&shift==Shift::Detectable){12}else{6};
                    assert_eq!(s.queries,expected_queries);assert_eq!(s.used,300+expected_queries);
                    assert!(s.used<=312);
                    assert_eq!(s.peak_carried_bytes,6);
                    assert_eq!(s.logical_writes,12+s.corrections);
                    for e in r.episodes{
                        for id in 0..6{if id!=usize::from(e.view.world){
                            assert_eq!(e.memory_in.bytes()[id],e.memory_out.bytes()[id]);
                        }}
                    }
                }
            }
        }
    }
    #[test]
    fn aliased_and_stable_have_same_residual_visible_history(){
        // Same initial facts and parity sensor; no score feedback. A
        // residual-only policy cannot discover a parity-preserving shift.
        for seed in [0,1,42,u64::MAX]{
            let stable=reference(Plan::new(seed,Shift::Stable,Policy::Residual));
            let alias=reference(Plan::new(seed,Shift::Aliased,Policy::Residual));
            for (a,b) in stable.episodes.iter().zip(&alias.episodes){
                assert_eq!((a.view,a.memory_in,a.query_reply,a.submitted,a.memory_out),
                           (b.view,b.memory_in,b.query_reply,b.submitted,b.memory_out));
            }
            assert_eq!(stable.summary.passed,300);assert!(alias.summary.passed<300);
            assert_eq!(alias.summary.residual_alarms,0);
        }
    }
    #[test]
    fn fixed_labels_and_mutations(){
        let r=reference(Plan::new(42,Shift::Detectable,Policy::Residual));assert!(verify(&r));
        let mut b=r.clone();b.plan.policy=Policy::Retain;assert!(!verify(&b));
        let mut b=r.clone();b.plan.policy=Policy::Periodic;assert!(!verify(&b));
        let mut b=r.clone();b.episodes[0].query_reply=None;assert!(!verify(&b));
        let mut b=r.clone();b.episodes[0].view.sensor^=1;assert!(!verify(&b));
        let mut b=r.clone();b.episodes[0].submitted^=2;assert!(!verify(&b));
        let mut b=r.clone();b.episodes[0].memory_out=Memory::empty();assert!(!verify(&b));
        let mut b=r.clone();b.episodes.swap(1,2);assert!(!verify(&b));
        let mut b=r.clone();b.episodes.pop();assert!(!verify(&b));
        let mut b=r.clone();b.summary.corrections+=1;assert!(!verify(&b));
        assert!(Memory::capture([4;6]).is_none());
        assert!(Memory::capture([255;6]).is_some());
    }
}

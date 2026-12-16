//! Public one-query value-of-information diagnostic. Historical scores unchanged.
use super::{world,truth,Plan as OldPlan,Policy as OldPolicy,Scenario,View,EPISODES,UNKNOWN};
pub const VERSION:u8=1;
pub const MEMORY_BYTES:u8=55;
const ALL:u64=(1u64<<61)-1;
const LOW:u64=(1u64<<30)-1;
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Policy{InferOnly,Gain{threshold:u8}}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Plan{seed:u64,scenario:Scenario,policy:Policy,cap:u8}
impl Plan{
    pub fn new(seed:u64,scenario:Scenario,policy:Policy,cap:u8)->Option<Self>{
        (cap<=6&&match policy{Policy::InferOnly=>true,Policy::Gain{threshold}=>threshold>0&&threshold<=50})
            .then_some(Self{seed,scenario,policy,cap})
    }
}
/// Bit 0 = stable (weight30); bits1..30 = parity flip at 10..39;
/// bits31..60 = high-bit flip at 10..39. Each change hypothesis weight1.
fn masks(v:u8)->[u64;3]{
    let n=u32::from(v.saturating_sub(9).min(30));
    let a=(1u64<<n)-1;
    [ALL^((a<<1)|(a<<31)),a<<1,a<<31]
}
fn weight(b:u64)->u32{b.count_ones()+29*u32::from(b&1!=0)}
fn best(b:u64,groups:[u64;3])->u32{
    // Future free parity distinguishes delta1; delta0 and delta2 alias.
    weight(b&groups[1])+weight(b&groups[0]).max(weight(b&groups[2]))
}
/// Numerator and denominator of expected additional correct predictions
/// from querying now, vs not querying again. Both arms see future parity.
pub fn value(b:u64,v:u8)->Option<(u32,u32)>{
    if b==0||b&!ALL!=0||v>=50{return None;}
    let now=masks(v);
    let mut gain=0;
    for t in v..50{
        let future=masks(t);
        gain+=now.iter().map(|&g|best(b&g,future)).sum::<u32>()-best(b,future);
    }
    Some((gain,weight(b)))
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Memory{initial:[u8;6],belief:[u64;6],spent:u8}
impl Memory{
    fn empty()->Self{Self{initial:[UNKNOWN;6],belief:[0;6],spent:0}}
    pub fn bytes(self)->[u8;55]{
        let mut a=[0;55];a[..6].copy_from_slice(&self.initial);
        for i in 0..6{a[6+8*i..14+8*i].copy_from_slice(&self.belief[i].to_le_bytes());}
        a[54]=self.spent;a
    }
    pub fn capture(a:[u8;55])->Option<Self>{
        let initial:[u8;6]=a[..6].try_into().ok()?;
        let belief=std::array::from_fn(|i|u64::from_le_bytes(a[6+8*i..14+8*i].try_into().unwrap()));
        (a[54]<=6&&(0..6).all(|i|if initial[i]==UNKNOWN{belief[i]==0}
            else{initial[i]<4&&belief[i]!=0&&belief[i]&!ALL==0}))
            .then_some(Self{initial,belief,spent:a[54]})
    }
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Episode{pub view:View,pub before:Memory,pub query_reply:Option<u8>,
    pub value:Option<(u32,u32)>,pub submitted:u8,pub after:Memory,pub passed:bool}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Summary{pub budget:u16,pub used:u16,pub passed:u16,pub rechecks:u8,
    pub errors:[u16;3],pub peak_carry:u8}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Report{pub plan:Plan,pub episodes:Vec<Episode>,pub summary:Summary}
fn summary(p:Plan)->Summary{Summary{budget:306+u16::from(p.cap),used:0,passed:0,rechecks:0,
    errors:[0;3],peak_carry:MEMORY_BYTES}}
pub fn reference(p:Plan)->Report{
    let w=world(OldPlan::new(p.seed,p.scenario,OldPolicy::Retain).unwrap());
    let mut m=Memory::empty();let mut s=summary(p);let mut episodes=Vec::with_capacity(EPISODES);
    for k in 0..EPISODES{
        let i=k%6;let v=(k/6) as u8;let actual=truth(&w,i,v);
        let view=View{world:i as u8,visit:v,sensor:actual&1};let before=m;
        let g=masks(v);let mut val=None;let reply;
        if v==0{
            reply=Some(actual);m.initial[i]=actual;m.belief[i]=ALL;
        }else{
            let parity=(m.initial[i]&1)!=view.sensor;
            m.belief[i]&=if parity{g[1]}else{g[0]|g[2]};
            let b=m.belief[i];
            let check=if let Policy::Gain{threshold}=p.policy{
                if m.spent<p.cap{
                    let x=value(b,v).unwrap();val=Some(x);
                    x.0>=u32::from(threshold)*x.1
                }else{false}
            }else{false};
            reply=check.then_some(actual);
            if check{m.spent+=1;m.belief[i]&=g[(actual^m.initial[i]) as usize];}
        }
        let b=m.belief[i];
        let delta=(0..3).max_by_key(|&d|(weight(b&g[d]),2-d)).unwrap();
        let submitted=m.initial[i]^delta as u8;let passed=submitted==actual;
        s.used+=1+u16::from(reply.is_some());s.passed+=u16::from(passed);
        s.errors[w.kind[i] as usize]+=u16::from(!passed);s.rechecks=m.spent;
        episodes.push(Episode{view,before,query_reply:reply,value:val,submitted,after:m,passed});
    }
    Report{plan:p,episodes,summary:s}
}
/// Separate literal hypothesis-list calculation for exact report verification.
/// No calls to reference, masks, value, or best. Shares the public generator.
fn hypothesis(id:usize,t:u8)->usize{
    if id==0{0}else if id<=30{usize::from(t>=9+id as u8)}
    else{2*usize::from(t>=9+(id-30) as u8)}
}
fn literal_value(b:u64,v:u8)->(u32,u32){
    let mut den=0;let mut total=0;
    for h in 0..61{if b>>h&1!=0{den+=if h==0{30}else{1};}}
    for t in v..50{
        let mut plain=[0u32;3];let mut conditional=[[0u32;3];3];
        for h in 0..61{if b>>h&1!=0{
            let n=if h==0{30}else{1};let d=hypothesis(h,t);
            plain[d]+=n;conditional[hypothesis(h,v)][d]+=n;
        }}
        let score=|a:[u32;3]|a[1]+a[0].max(a[2]);
        total+=conditional.into_iter().map(score).sum::<u32>()-score(plain);
    }
    (total,den)
}
pub fn verify(r:&Report)->bool{
    if r.episodes.len()!=300{return false;}
    let p=r.plan;let w=world(OldPlan::new(p.seed,p.scenario,OldPolicy::Retain).unwrap());
    let mut m=Memory::empty();let mut s=summary(p);
    for (k,e) in r.episodes.iter().enumerate(){
        let i=k%6;let v=(k/6) as u8;
        let actual=w.initial[i]^if v>=w.change[i]{w.kind[i]}else{0};
        let sensor=actual%2;
        if e.view!=(View{world:i as u8,visit:v,sensor})||e.before!=m{return false;}
        let mut val=None;let check=if v==0{
            m.initial[i]=actual;m.belief[i]=(1u64<<61)-1;true
        }else{
            for h in 0..61{
                if (m.initial[i]^hypothesis(h,v) as u8)%2!=sensor{m.belief[i]&=!(1u64<<h);}
            }
            if let Policy::Gain{threshold}=p.policy{
                if m.spent<p.cap{
                    let x=literal_value(m.belief[i],v);val=Some(x);x.0>=x.1*u32::from(threshold)
                }else{false}
            }else{false}
        };
        if e.value!=val||e.query_reply!=check.then_some(actual){return false;}
        if check&&v!=0{
            m.spent+=1;
            for h in 0..61{
                if m.initial[i]^hypothesis(h,v) as u8!=actual{m.belief[i]&=!(1u64<<h);}
            }
        }
        let mut counts=[0u32;3];
        for h in 0..61{if m.belief[i]>>h&1!=0{counts[hypothesis(h,v)]+=if h==0{30}else{1};}}
        let mut d=0;for j in 1..3{if counts[j]>counts[d]{d=j;}}
        let submitted=m.initial[i]^d as u8;let pass=submitted==actual;
        if e.after!=m||e.submitted!=submitted||e.passed!=pass{return false;}
        s.used+=1+u16::from(check);s.rechecks=m.spent;s.passed+=u16::from(pass);
        s.errors[w.kind[i] as usize]+=u16::from(!pass);
        if s.used+(299-k) as u16>s.budget{return false;}
    }
    s==r.summary
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn exact_value_and_bounds(){
        assert_eq!(value(0,10),None);assert_eq!(value(1<<63,10),None);assert_eq!(value(ALL,50),None);
        for v in 0..50{
            for b in [ALL,1,LOW<<1,LOW<<31,masks(v)[0],masks(v)[1],masks(v)[2]]{
                if b!=0{assert_eq!(value(b,v),Some(literal_value(b,v)));}
            }
        }
        assert_eq!(value(ALL,0),Some((0,90)));
        assert_eq!(value(1|(1<<31),10),Some((40,31)));
    }
    #[test]
    fn paired_sequences(){
        for seed in [0,1,42,u64::MAX]{
            for scenario in [Scenario::Stable,Scenario::Detectable,Scenario::Aliased,Scenario::Mixed]{
                for cap in 0..=6{
                    for policy in [Policy::InferOnly,Policy::Gain{threshold:1},Policy::Gain{threshold:4},Policy::Gain{threshold:8}]{
                        let r=reference(Plan::new(seed,scenario,policy,cap).unwrap());
                        assert!(verify(&r));assert_eq!(r.summary.used,306+u16::from(r.summary.rechecks));
                        assert!(r.summary.rechecks<=cap);
                        if cap==0||policy==Policy::InferOnly{assert_eq!(r.summary.rechecks,0);}
                        if scenario==Scenario::Stable||scenario==Scenario::Detectable{assert_eq!(r.summary.passed,300);}
                        for e in &r.episodes{
                            assert_eq!(Memory::capture(e.after.bytes()),Some(e.after));
                            assert_eq!(e.submitted&1,e.view.sensor);
                        }
                    }
                }
            }
        }
    }
    #[test]
    fn mutations(){
        assert!(Plan::new(0,Scenario::Mixed,Policy::Gain{threshold:0},6).is_none());
        assert!(Plan::new(0,Scenario::Mixed,Policy::InferOnly,7).is_none());
        let r=reference(Plan::new(42,Scenario::Mixed,Policy::Gain{threshold:4},6).unwrap());
        assert!(verify(&r));
        let mut b=r.clone();b.episodes[6].value=Some((0,0));assert!(!verify(&b));
        let mut b=r.clone();b.episodes[0].query_reply=None;assert!(!verify(&b));
        let mut b=r.clone();b.episodes[0].after.belief[0]=0;assert!(!verify(&b));
        let mut b=r.clone();b.episodes[0].submitted^=2;assert!(!verify(&b));
        let mut b=r.clone();b.episodes.pop();assert!(!verify(&b));
        let mut b=r.clone();b.summary.used+=1;assert!(!verify(&b));
        let mut raw=Memory::empty().bytes();raw[54]=7;assert!(Memory::capture(raw).is_none());
    }
}

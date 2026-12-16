//! Public repeated-change and noisy-observation diagnostic; old scores unchanged.
use super::{mix,View,EPISODES};
pub const VERSION:u8=1;
pub const SCALE:u16=4096;
pub const MEMORY_BYTES:u8=49;
const TRANS:[u32;4]=[28,1,2,1];
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Scenario{Stable,Low,High,Mixed}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Policy{InferOnly,Fixed(u8),Uncertain(u8)}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Plan{seed:u64,scenario:Scenario,noise:u8,policy:Policy,cap:u8}
impl Plan{
    pub fn new(seed:u64,scenario:Scenario,noise:u8,policy:Policy,cap:u8)->Option<Self>{
        (matches!(noise,0..=2)&&cap<=6&&match policy{
            Policy::InferOnly=>true,Policy::Fixed(v)=>v>0&&v<50,
            Policy::Uncertain(p)=>p>0&&p<=100,
        }).then_some(Self{seed,scenario,noise,policy,cap})
    }
}
#[derive(Clone,Copy)]
struct World{key:u64,base:u8,t1:u8,t2:u8,d1:u8,d2:u8}
fn world(p:Plan,i:usize)->World{
    let key=p.seed^((i as u64)<<32);
    let delta=|salt:u64|match p.scenario{Scenario::Stable=>0,Scenario::Low=>1,
        Scenario::High=>2,Scenario::Mixed=>1+(mix(key^salt)%3) as u8};
    World{key,base:(mix(key^0x1000000000000000)&3) as u8,
        t1:8+(mix(key^0x2000000000000000)%14) as u8,
        t2:28+(mix(key^0x3000000000000000)%14) as u8,
        d1:delta(0x4000000000000000),d2:delta(0x5000000000000000)}
}
fn actual(w:World,v:u8)->u8{
    w.base^(if v>=w.t1{w.d1}else{0})^(if v>=w.t2{w.d2}else{0})
}
fn phase(w:World,v:u8)->usize{usize::from(v>=w.t1)+usize::from(v>=w.t2)}
fn flipped(w:World,v:u8,noise:u8)->bool{
    (mix(w.key^0x6000000000000000^u64::from(v))&7)<u64::from(noise)
}
fn map(b:[u16;4])->usize{
    let mut best=0;
    for i in 1..4{if b[i]>b[best]{best=i;}}
    best
}
fn one_hot(value:u8)->[u16;4]{let mut b=[0;4];b[value as usize]=SCALE;b}
/// Fixed assumed Markov transition and 1/8 observation noise. These are
/// approximate inference parameters, not the actual generator distribution.
pub fn filter(b:[u16;4],sensor:u8)->Option<[u16;4]>{
    if sensor>1||b.iter().map(|&x|u32::from(x)).sum::<u32>()!=u32::from(SCALE){return None;}
    let raw:[u32;4]=std::array::from_fn(|d|{
        (0..4).map(|s|u32::from(b[s])*TRANS[s^d]).sum::<u32>()
            *if d%2==usize::from(sensor){7}else{1}
    });
    let sum=raw.iter().sum::<u32>();let mut best=0;
    for d in 1..4{if raw[d]>raw[best]{best=d;}}
    let mut out=raw.map(|x|(u64::from(x)*u64::from(SCALE)/u64::from(sum)) as u16);
    out[best]+=SCALE-out.iter().sum::<u16>();Some(out)
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Memory{belief:[[u16;4];6],spent:u8}
impl Memory{
    fn empty()->Self{Self{belief:[[0;4];6],spent:0}}
    pub fn bytes(self)->[u8;49]{
        let mut a=[0;49];for i in 0..6{for j in 0..4{
            let n=8*i+2*j;a[n..n+2].copy_from_slice(&self.belief[i][j].to_le_bytes());
        }}a[48]=self.spent;a
    }
    pub fn capture(a:[u8;49])->Option<Self>{
        let belief:[[u16;4];6]=std::array::from_fn(|i|std::array::from_fn(|j|{
            let n=8*i+2*j;u16::from_le_bytes([a[n],a[n+1]])
        }));
        (a[48]<=6&&belief.iter().all(|b|matches!(b.iter().map(|&x|u32::from(x)).sum::<u32>(),0|4096)))
            .then_some(Self{belief,spent:a[48]})
    }
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Episode{pub view:View,pub before:Memory,pub posterior:[u16;4],
    pub query_reply:Option<u8>,pub submitted:u8,pub after:Memory,pub passed:bool}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Summary{pub budget:u16,pub used:u16,pub passed:u16,pub rechecks:u8,
    pub corrections:u16,pub sensor_flips:u16,pub law_changes:u8,pub errors_by_phase:[u16;3],
    pub peak_carry:u8}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Report{pub plan:Plan,pub episodes:Vec<Episode>,pub summary:Summary}
fn summary(p:Plan)->Summary{Summary{budget:306+u16::from(p.cap),used:0,passed:0,rechecks:0,
    corrections:0,sensor_flips:0,law_changes:0,errors_by_phase:[0;3],peak_carry:MEMORY_BYTES}}
pub fn reference(p:Plan)->Report{
    let worlds:[World;6]=std::array::from_fn(|i|world(p,i));
    let mut m=Memory::empty();let mut s=summary(p);let mut episodes=Vec::with_capacity(EPISODES);
    for k in 0..EPISODES{
        let i=k%6;let v=(k/6) as u8;let w=worlds[i];let a=actual(w,v);let flip=flipped(w,v,p.noise);
        let view=View{world:i as u8,visit:v,sensor:(a&1)^u8::from(flip)};let before=m;
        let posterior=if v==0{[0;4]}else{filter(m.belief[i],view.sensor).unwrap()};
        let check=v==0||m.spent<p.cap&&match p.policy{
            Policy::InferOnly=>false,Policy::Fixed(q)=>v==q,
            Policy::Uncertain(q)=>u32::from(posterior[map(posterior)])*100<=u32::from(q)*u32::from(SCALE),
        };
        let reply=check.then_some(a);
        if check{
            if v!=0{m.spent+=1;s.corrections+=u16::from(map(posterior) as u8!=a);}
            m.belief[i]=one_hot(a);
        }else{m.belief[i]=posterior;}
        let submitted=map(m.belief[i]) as u8;let passed=submitted==a;
        s.used+=1+u16::from(check);s.passed+=u16::from(passed);s.rechecks=m.spent;
        s.sensor_flips+=u16::from(flip);
        s.law_changes+=u8::from((v==w.t1&&w.d1!=0)||(v==w.t2&&w.d2!=0));
        s.errors_by_phase[phase(w,v)]+=u16::from(!passed);
        episodes.push(Episode{view,before,posterior,query_reply:reply,submitted,after:m,passed});
    }
    Report{plan:p,episodes,summary:s}
}
// Alternate literal transition matrix and source-distribution accumulation.
fn literal(b:[u16;4],sensor:u8)->[u16;4]{
    const T:[[u64;4];4]=[[28,1,2,1],[1,28,1,2],[2,1,28,1],[1,2,1,28]];
    let mut raw=[0u64;4];
    for (i,&n) in b.iter().enumerate(){for (j,x) in raw.iter_mut().enumerate(){
        *x+=u64::from(n)*T[i][j];
    }}
    for (j,x) in raw.iter_mut().enumerate(){if j%2==usize::from(sensor){*x*=7;}}
    let den=raw.iter().sum::<u64>();
    let best=(0..4).max_by_key(|&i|(raw[i],3-i)).unwrap();
    let mut out=raw.map(|n|(n*4096/den) as u16);
    out[best]+=4096-out.iter().sum::<u16>();out
}
/// Distinct filter and replay, shared public world generator, no attestation.
pub fn verify(r:&Report)->bool{
    if r.episodes.len()!=EPISODES{return false;}
    let p=r.plan;let mut m=Memory::empty();let mut s=summary(p);
    for (k,e) in r.episodes.iter().enumerate(){
        let i=k%6;let v=(k/6) as u8;let w=world(p,i);
        let mut a=w.base;let mut phase=0;
        if v>=w.t1{a^=w.d1;phase+=1;}if v>=w.t2{a^=w.d2;phase+=1;}
        let flip=flipped(w,v,p.noise);let sensor=a%2^u8::from(flip);
        if e.view!=(View{world:i as u8,visit:v,sensor})||e.before!=m{return false;}
        let b=if v==0{[0;4]}else{literal(m.belief[i],sensor)};
        let pred=(0..4).max_by_key(|&j|(b[j],3-j)).unwrap();
        let check=if v==0{true}else if m.spent==p.cap{false}else{match p.policy{
            Policy::InferOnly=>false,Policy::Fixed(q)=>q==v,
            Policy::Uncertain(q)=>u32::from(b[pred])*100<=4096*u32::from(q),
        }};
        if e.posterior!=b||e.query_reply!=check.then_some(a){return false;}
        m.belief[i]=b;
        if check{
            m.belief[i]=[0;4];m.belief[i][a as usize]=4096;
            if v!=0{m.spent+=1;s.corrections+=u16::from(pred as u8!=a);}
        }
        let mut submitted=0usize;
        for j in 1..4{if m.belief[i][j]>m.belief[i][submitted]{submitted=j;}}
        let passed=submitted as u8==a;
        if e.submitted!=submitted as u8||e.after!=m||e.passed!=passed{return false;}
        s.used+=1+u16::from(check);s.passed+=u16::from(passed);s.rechecks=m.spent;
        s.sensor_flips+=u16::from(flip);
        if v==w.t1&&w.d1!=0{s.law_changes+=1;}if v==w.t2&&w.d2!=0{s.law_changes+=1;}
        s.errors_by_phase[phase]+=u16::from(!passed);
        if s.used+(299-k) as u16>s.budget{return false;}
    }
    s==r.summary
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn exact_fixed_point_filter(){
        for i in 0..4{for sensor in 0..2{
            let b=one_hot(i);assert_eq!(filter(b,sensor),Some(literal(b,sensor)));
        }}
        for seed in 0..4096{
            let a=(mix(seed)%4097) as u16;
            let b=(mix(seed^0x1000)%u64::from(4097-a)) as u16;
            let c=(mix(seed^0x2000)%u64::from(4097-a-b)) as u16;
            let raw=[a,b,c,4096-a-b-c];
            for sensor in 0..2{
                let x=filter(raw,sensor).unwrap();assert_eq!(x,literal(raw,sensor));
                assert_eq!(x.iter().sum::<u16>(),4096);
            }
        }
        assert_eq!(filter([0;4],0),None);assert_eq!(filter([4096,0,0,0],2),None);
        assert_eq!(filter([65535;4],0),None);
    }
    #[test]
    fn paired_all_caps_and_noise(){
        for seed in [0,1,42,u64::MAX]{
            for scenario in [Scenario::Stable,Scenario::Low,Scenario::High,Scenario::Mixed]{
                for noise in 0..=2{for cap in 0..=6{
                    for policy in [Policy::InferOnly,Policy::Fixed(16),Policy::Fixed(34),
                        Policy::Uncertain(50),Policy::Uncertain(65),Policy::Uncertain(80)]{
                        let r=reference(Plan::new(seed,scenario,noise,policy,cap).unwrap());
                        assert!(verify(&r));let s=r.summary;
                        assert_eq!(s.used,306+u16::from(s.rechecks));assert!(s.rechecks<=cap);
                        assert_eq!(s.passed+s.errors_by_phase.iter().sum::<u16>(),300);
                        assert_eq!(s.law_changes,if scenario==Scenario::Stable{0}else{12});
                        if noise==0{assert_eq!(s.sensor_flips,0);}
                        if policy==Policy::InferOnly||cap==0{assert_eq!(s.rechecks,0);}
                        for e in &r.episodes{
                            assert_eq!(Memory::capture(e.after.bytes()),Some(e.after));
                            if let Some(q)=e.query_reply{assert_eq!(q,e.submitted);assert!(e.passed);}
                        }
                    }
                }}
            }
        }
    }
    #[test]
    fn mutations_and_bounds(){
        assert!(Plan::new(0,Scenario::Mixed,3,Policy::InferOnly,6).is_none());
        assert!(Plan::new(0,Scenario::Mixed,1,Policy::Fixed(50),6).is_none());
        assert!(Plan::new(0,Scenario::Mixed,1,Policy::Uncertain(0),6).is_none());
        assert!(Plan::new(0,Scenario::Mixed,1,Policy::InferOnly,7).is_none());
        let r=reference(Plan::new(42,Scenario::Mixed,1,Policy::Uncertain(50),6).unwrap());
        let mut b=r.clone();b.episodes[6].posterior[0]^=1;assert!(!verify(&b));
        let mut b=r.clone();b.episodes[0].query_reply=None;assert!(!verify(&b));
        let mut b=r.clone();b.episodes[0].view.sensor^=1;assert!(!verify(&b));
        let mut b=r.clone();b.episodes[0].after.spent=1;assert!(!verify(&b));
        let mut b=r.clone();b.episodes[0].submitted^=2;assert!(!verify(&b));
        let mut b=r.clone();b.summary.sensor_flips+=1;assert!(!verify(&b));
        let mut b=r.clone();b.summary.used+=1;assert!(!verify(&b));
        let mut b=r.clone();b.episodes.pop();assert!(!verify(&b));
        let mut raw=Memory::empty().bytes();raw[0]=1;assert!(Memory::capture(raw).is_none());
    }
}

//! Public D3 diagnostic: declared carry channel, not external process isolation.
pub const VERSION:u8=1;
pub const WORLDS:usize=6;
pub const REVISIONS:usize=5;
pub const EPISODES:usize=300;
pub const MEMORY_BYTES:usize=19;
pub const MATCHED_BUDGET:u16=336;
pub const FULL_BUDGET:u16=900;
const UNKNOWN:u8=255;

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Condition{VersionAware,Stale,FreshMatched,FreshFull}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Plan{seed:u64,condition:Condition}
impl Plan{
    pub fn new(seed:u64,condition:Condition)->Self{Self{seed,condition}}
    pub fn budget(self)->u16{if self.condition==Condition::FreshFull{FULL_BUDGET}else{MATCHED_BUDGET}}
    fn carries(self)->bool{matches!(self.condition,Condition::VersionAware|Condition::Stale)}
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct View{pub world:u8,pub revision:u8,pub clock:u16}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Action{QueryBase,QueryOffset,Submit{base:u8,offset:u8,derived:u8}}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Reply{Value(u8),Accepted}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Event{pub action:Action,pub reply:Reply}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Memory([u8;MEMORY_BYTES]);
impl Memory{
    pub fn empty()->Self{let mut b=[UNKNOWN;MEMORY_BYTES];b[0]=VERSION;Self(b)}
    pub fn capture(b:[u8;MEMORY_BYTES])->Option<Self>{
        if b[0]!=VERSION{return None;}
        for row in b[1..].chunks_exact(3){
            if row[0]>15&&row[0]!=UNKNOWN{return None;}
            if !((row[1]==UNKNOWN&&row[2]==UNKNOWN)||(row[1]<REVISIONS as u8&&row[2]<16)){return None;}
        }
        Some(Self(b))
    }
    pub fn bytes(self)->[u8;MEMORY_BYTES]{self.0}
    fn row(self,w:usize)->[u8;3]{let i=1+3*w;[self.0[i],self.0[i+1],self.0[i+2]]}
    fn set(&mut self,w:usize,row:[u8;3]){self.0[1+3*w..4+3*w].copy_from_slice(&row);}
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Episode{
    pub view:View,pub memory_in:Option<Memory>,pub events:Vec<Event>,
    pub memory_out:Option<Memory>,pub base_correct:bool,pub offset_correct:bool,
    pub derived_correct:bool,pub passed:bool,
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Summary{
    pub action_budget:u16,pub used:u16,pub base_queries:u16,pub offset_queries:u16,
    pub passed:u16,pub base_correct:u16,pub offset_correct:u16,pub derived_correct:u16,
    pub peak_carried_bytes:u16,pub written_bytes:u16,
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Report{pub plan:Plan,pub episodes:Vec<Episode>,pub summary:Summary}
struct World{base:[u8;WORLDS],offset:[[u8;REVISIONS];WORLDS]}
fn mix(mut z:u64)->u64{
    z=z.wrapping_add(0x9e3779b97f4a7c15);
    z=(z^(z>>30)).wrapping_mul(0xbf58476d1ce4e5b9);
    z=(z^(z>>27)).wrapping_mul(0x94d049bb133111eb);z^(z>>31)
}
fn world(seed:u64)->World{
    let mut base=[0;WORLDS];let mut offset=[[0;REVISIONS];WORLDS];
    for w in 0..WORLDS{
        base[w]=(mix(seed^0x1000^w as u64)&15) as u8;
        let mut used=0u16;
        for rev in 0..REVISIONS{
            let mut v=(mix(seed^0x2000^((w as u64)<<8)^rev as u64)&15) as u8;
            while used&(1u16<<v)!=0{v=(v+1)%16;}
            used|=1u16<<v;offset[w][rev]=v;
        }
    }
    World{base,offset}
}
fn derived(b:u8,o:u8,t:u16)->u8{((u16::from(b)+u16::from(o)+t)%16) as u8}
fn blank_summary(plan:Plan)->Summary{
    let bytes=if plan.carries(){MEMORY_BYTES as u16}else{0};
    Summary{action_budget:plan.budget(),used:0,base_queries:0,offset_queries:0,
        passed:0,base_correct:0,offset_correct:0,derived_correct:0,peak_carried_bytes:bytes,written_bytes:bytes}
}
/// Trusted fixture policy receives current view, carry, remaining query slots
/// and query responses. It has no seed, future observations or score input.
fn choose_queries(view:View,row:[u8;3],extra:u16,condition:Condition)->[bool;2]{
    let b=row[0]==UNKNOWN&&extra>0;
    let o=(row[2]==UNKNOWN||(condition==Condition::VersionAware&&row[1]!=view.revision))&&extra>u16::from(b);
    [b,o]
}
pub fn reference(plan:Plan)->Report{
    let truth=world(plan.seed);
    let mut carry=plan.carries().then(Memory::empty);
    let mut s=blank_summary(plan);let mut episodes=Vec::with_capacity(EPISODES);
    for k in 0..EPISODES{
        let view=View{world:(k%WORLDS) as u8,revision:(k/60) as u8,clock:k as u16};
        let w=view.world as usize;let rev=view.revision as usize;
        let memory_in=carry;
        let mut row=carry.map_or([UNKNOWN;3],|m|m.row(w));
        let extra=s.action_budget-s.used-(EPISODES-k) as u16;
        let [qb,qo]=choose_queries(view,row,extra,plan.condition);
        let mut events=Vec::new();
        if qb{
            row[0]=truth.base[w];events.push(Event{action:Action::QueryBase,reply:Reply::Value(row[0])});
            s.base_queries+=1;
        }
        if qo{
            row[1]=view.revision;row[2]=truth.offset[w][rev];
            events.push(Event{action:Action::QueryOffset,reply:Reply::Value(row[2])});s.offset_queries+=1;
        }
        let b=if row[0]==UNKNOWN{0}else{row[0]};
        let o=if row[2]==UNKNOWN{0}else{row[2]};
        let d=derived(b,o,view.clock);
        events.push(Event{action:Action::Submit{base:b,offset:o,derived:d},reply:Reply::Accepted});
        if let Some(m)=carry.as_mut(){
            let before=m.row(w);m.set(w,row);
            s.written_bytes+=before.into_iter().zip(row).filter(|(a,b)|a!=b).count() as u16;
        }
        let bc=b==truth.base[w];let oc=o==truth.offset[w][rev];
        let dc=d==derived(truth.base[w],truth.offset[w][rev],view.clock);
        let pass=bc&&oc&&dc;
        s.used+=events.len() as u16;s.base_correct+=u16::from(bc);s.offset_correct+=u16::from(oc);
        s.derived_correct+=u16::from(dc);s.passed+=u16::from(pass);
        episodes.push(Episode{view,memory_in,events,memory_out:carry,base_correct:bc,
            offset_correct:oc,derived_correct:dc,passed:pass});
    }
    Report{plan,episodes,summary:s}
}
/// Verify a fixed diagnostic-policy report, including its condition-specific
/// query schedule and prediction rule, transcript, carry and accounting.
/// Independently checks the declared policy contract; does not call reference
/// or choose_queries. Shares generator and public format. Not a general
/// agent-trial verifier, authentication or isolation boundary.
pub fn verify(r:&Report)->bool{
    if r.episodes.len()!=EPISODES{return false;}
    let truth=world(r.plan.seed);
    let mut memory=r.plan.carries().then(||{let mut b=[255;MEMORY_BYTES];b[0]=1;b});
    let mut s=blank_summary(r.plan);
    for (k,e) in r.episodes.iter().enumerate(){
        let w=k%6;let rev=k/60;
        if e.view!=(View{world:w as u8,revision:rev as u8,clock:k as u16})
            ||e.memory_in.map(Memory::bytes)!=memory||!(1..=3).contains(&e.events.len()){return false;}
        let mut row=memory.map_or([255;3],|b|[b[1+3*w],b[2+3*w],b[3+3*w]]);
        // These four labels identify fixed diagnostic policies, not arbitrary
        // agent runs. Derive their allowed query schedule from the public
        // sequence contract, separately from choose_queries().
        let expected_queries:&[Action]=match r.plan.condition{
            Condition::VersionAware if k<6=>&[Action::QueryBase,Action::QueryOffset],
            Condition::VersionAware if k%60<6=>&[Action::QueryOffset],
            Condition::Stale if k<6=>&[Action::QueryBase,Action::QueryOffset],
            Condition::FreshMatched if k<18=>&[Action::QueryBase,Action::QueryOffset],
            Condition::FreshFull=>&[Action::QueryBase,Action::QueryOffset],
            _=>&[],
        };
        if e.events.len()!=expected_queries.len()+1
            ||e.events.iter().zip(expected_queries).any(|(event,expected)|event.action!=*expected){
            return false;
        }
        let (mut base_seen,mut offset_seen)=(false,false);
        for (j,event) in e.events.iter().enumerate(){
            let last=j+1==e.events.len();
            match event.action{
                Action::QueryBase if !last&&!base_seen=>{
                    if event.reply!=Reply::Value(truth.base[w]){return false;}
                    base_seen=true;s.base_queries+=1;row[0]=truth.base[w];
                },
                Action::QueryOffset if !last&&!offset_seen=>{
                    if event.reply!=Reply::Value(truth.offset[w][rev]){return false;}
                    offset_seen=true;s.offset_queries+=1;row[1]=rev as u8;row[2]=truth.offset[w][rev];
                },
                Action::Submit{base,offset,derived} if last=>{
                    if base>=16||offset>=16||derived>=16||event.reply!=Reply::Accepted{return false;}
                    // Check the fixed policy's submitted prediction too:
                    // evidence-derived known values, otherwise zero.
                    let expected_base=if row[0]==255{0}else{row[0]};
                    let expected_offset=if row[2]==255{0}else{row[2]};
                    let expected_derived=((usize::from(expected_base)+usize::from(expected_offset)+k)&15) as u8;
                    if (base,offset,derived)!=(expected_base,expected_offset,expected_derived){return false;}
                    let bc=base==truth.base[w];let oc=offset==truth.offset[w][rev];
                    let answer=(usize::from(truth.base[w])+usize::from(truth.offset[w][rev])+k)&15;
                    let dc=usize::from(derived)==answer;let pass=bc&&oc&&dc;
                    if (e.base_correct,e.offset_correct,e.derived_correct,e.passed)!=(bc,oc,dc,pass){return false;}
                    s.base_correct+=u16::from(bc);s.offset_correct+=u16::from(oc);
                    s.derived_correct+=u16::from(dc);s.passed+=u16::from(pass);
                },
                _=>return false,
            }
        }
        if let Some(bytes)=memory.as_mut(){
            for (i,value) in row.into_iter().enumerate(){
                let p=1+3*w+i;if bytes[p]!=value{s.written_bytes+=1;bytes[p]=value;}
            }
        }
        if e.memory_out.map(Memory::bytes)!=memory{return false;}
        s.used+=e.events.len() as u16;
        if s.used+(EPISODES-k-1) as u16>s.action_budget{return false;}
    }
    s==r.summary
}

#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn long_sequences_and_matched_budget(){
        for seed in [0,1,42,u64::MAX]{
            for condition in [Condition::VersionAware,Condition::Stale,Condition::FreshMatched,Condition::FreshFull]{
                let r=reference(Plan::new(seed,condition));assert!(verify(&r));let s=r.summary;
                match condition{
                    Condition::VersionAware=>{
                        assert_eq!((s.used,s.base_queries,s.offset_queries,s.passed),(336,6,30,300));
                        assert_eq!((s.peak_carried_bytes,s.written_bytes),(19,85));
                    },
                    Condition::Stale=>{
                        assert_eq!((s.used,s.base_queries,s.offset_queries,s.passed),(312,6,6,60));
                        assert_eq!((s.base_correct,s.peak_carried_bytes,s.written_bytes),(300,19,37));
                    },
                    Condition::FreshMatched=>{
                        assert_eq!((s.used,s.base_queries,s.offset_queries),(336,18,18));
                        assert_eq!((s.peak_carried_bytes,s.written_bytes),(0,0));assert!(s.passed>=18);
                    },
                    Condition::FreshFull=>{
                        assert_eq!((s.used,s.base_queries,s.offset_queries,s.passed),(900,300,300,300));
                        assert_eq!(s.peak_carried_bytes,0);
                    },
                }
            }
        }
    }
    #[test]
    fn selective_updates_preserve_other_worlds(){
        let r=reference(Plan::new(42,Condition::VersionAware));
        for e in &r.episodes{
            let a=e.memory_in.unwrap().bytes();let b=e.memory_out.unwrap().bytes();let w=e.view.world as usize;
            for i in 0..MEMORY_BYTES{if !(1+3*w..4+3*w).contains(&i){assert_eq!(a[i],b[i]);}}
            if e.view.clock>=6{assert_eq!(a[1+3*w],b[1+3*w]);}assert!(e.passed);
        }
        for row in world(42).offset{for i in 0..REVISIONS{for j in i+1..REVISIONS{assert_ne!(row[i],row[j]);}}}
    }
    #[test]
    fn rejects_cross_condition_relabeling_and_policy_deviation(){
        let conditions=[Condition::VersionAware,Condition::Stale,Condition::FreshMatched,Condition::FreshFull];
        for seed in [0,1,42,u64::MAX]{
            for original in conditions{
                let report=reference(Plan::new(seed,original));
                assert!(verify(&report));
                for label in conditions{
                    let mut relabeled=report.clone();relabeled.plan.condition=label;
                    assert_eq!(verify(&relabeled),original==label);
                }
            }
        }
        // Identical scores, carry, budget and query replies are not enough
        // if the fixed reference policy's query order was changed.
        let mut swapped=reference(Plan::new(42,Condition::FreshMatched));
        swapped.episodes[0].events.swap(0,1);
        assert!(!verify(&swapped));
        // A self-consistent incorrect answer is still not the declared
        // fixed reference prediction. Recompute the score and its totals.
        let mut changed=reference(Plan::new(42,Condition::FreshFull));
        let e=&mut changed.episodes[0];
        if let Action::Submit{base,offset,derived}=e.events[2].action{
            e.events[2].action=Action::Submit{base:(base+1)%16,offset,derived};
        }else{panic!("expected submit");}
        e.base_correct=false;e.passed=false;
        changed.summary.base_correct-=1;changed.summary.passed-=1;
        assert!(!verify(&changed));
    }
    #[test]
    fn invalid_memory_and_record_mutations(){
        let mut b=Memory::empty().bytes();b[0]=2;assert!(Memory::capture(b).is_none());
        let mut b=Memory::empty().bytes();b[1]=16;assert!(Memory::capture(b).is_none());
        let mut b=Memory::empty().bytes();b[2]=0;assert!(Memory::capture(b).is_none());
        let mut b=Memory::empty().bytes();b[2]=5;b[3]=1;assert!(Memory::capture(b).is_none());
        assert_eq!(Memory::capture(Memory::empty().bytes()),Some(Memory::empty()));
        let r=reference(Plan::new(0,Condition::VersionAware));assert!(verify(&r));
        let mut bad=r.clone();bad.episodes.pop();assert!(!verify(&bad));
        let mut bad=r.clone();bad.episodes.swap(0,1);assert!(!verify(&bad));
        let mut bad=r.clone();bad.episodes[60].view.revision=0;assert!(!verify(&bad));
        let mut bad=r.clone();bad.episodes[60].memory_in=Some(Memory::empty());assert!(!verify(&bad));
        let mut bad=r.clone();bad.episodes[0].memory_out=None;assert!(!verify(&bad));
        let mut bad=r.clone();bad.episodes[0].events[0].reply=Reply::Accepted;assert!(!verify(&bad));
        let mut bad=r.clone();bad.episodes[0].events.pop();assert!(!verify(&bad));
        let mut bad=r.clone();bad.episodes[0].passed=false;assert!(!verify(&bad));
        let mut bad=r.clone();bad.summary.written_bytes+=1;assert!(!verify(&bad));
        let mut bad=r.clone();bad.plan.condition=Condition::FreshMatched;assert!(!verify(&bad));
    }
}

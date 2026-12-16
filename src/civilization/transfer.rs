//! Public bounded sequence diagnostic; not process isolation or general learning.
//! Only the declared memory record is carried by the trusted reference.
use super::{Action,Channel,Episode,Event,Instance,Reply,Report as Trial,Status,Signal,design};

pub mod memory_controls;

pub const VERSION:u32=1;
pub const TARGETS:usize=3;
pub const MEMORY_BYTES:usize=4;

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Knowledge([u8;MEMORY_BYTES]);
impl Knowledge{
    /// Version, law bit, compact codes for concepts 0 and 1.
    pub fn capture(bytes:[u8;MEMORY_BYTES])->Option<Self>{
        (bytes[0]==1&&bytes[1]<2&&bytes[2]<4&&bytes[3]<4
            &&matches!(bytes[2]^bytes[3],1|2)).then_some(Self(bytes))
    }
    pub fn bytes(self)->[u8;MEMORY_BYTES]{self.0}
    fn law(self)->u8{self.0[1]}
    fn codes(self)->[Signal;4]{
        let (a,b)=(self.0[2],self.0[3]);
        [a,b,b^3,a^3].map(|v|[if v&2==0{17}else{93},if v&1==0{17}else{93}])
    }
}
fn compact(s:Signal)->Option<u8>{
    if !s.iter().all(|&v|v==17||v==93){return None;}
    Some(2*u8::from(s[0]==93)+u8::from(s[1]==93))
}
/// Derive only from informative *visible* replies, never instance or grade.
/// Conflicting observations do not produce a complete knowledge artifact.
fn learned(events:&[Event])->Option<Knowledge>{
    let (mut law,mut a,mut b)=(None,None,None);
    for e in events{
        let (slot,value)=match (&e.action,e.reply){
            (Action::Experiment{mode:0,a:2,b:1},Reply::Experiment(v))=>(&mut law,u8::from(!v)),
            (Action::Calibrate(0),Reply::Signal(s))=>(&mut a,compact(s)?),
            (Action::Calibrate(1),Reply::Signal(s))=>(&mut b,compact(s)?),
            _=>continue,
        };
        if slot.is_some_and(|old|old!=value){return None;}
        *slot=Some(value);
    }
    Knowledge::capture([1,law?,a?,b?])
}

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Shift{Stable,Law,Mapping,Both}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Condition{
    Retain,FreshTotal,FreshResidual,Refresh,FreshRefreshTotal,FreshRefreshResidual,
}
impl Condition{
    fn source_budget(self)->u8{if matches!(self,Self::Retain|Self::Refresh){3}else{0}}
    fn target_budgets(self)->[u8;TARGETS]{
        match self{
            Self::Retain|Self::FreshResidual=>[3;TARGETS],
            Self::FreshTotal=>[4;TARGETS],
            Self::Refresh|Self::FreshRefreshResidual=>[6,3,3],
            Self::FreshRefreshTotal=>[5;TARGETS],
        }
    }
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Plan{law:u8,mapping:u8,ports:[u8;TARGETS],shift:Shift,condition:Condition}
impl Plan{
    pub fn new(law:u8,mapping:u8,ports:[u8;TARGETS],shift:Shift,condition:Condition)->Option<Self>{
        (law<2&&mapping<8&&ports.iter().all(|&p|p<2))
            .then_some(Self{law,mapping,ports,shift,condition})
    }
    fn source(self)->Instance{Instance::new(self.law,0,self.mapping,Channel::Open,false).unwrap()}
    fn target(self,k:usize)->Instance{
        let law=self.law^u8::from(matches!(self.shift,Shift::Law|Shift::Both));
        let map=self.mapping^u8::from(matches!(self.shift,Shift::Mapping|Shift::Both));
        Instance::new(law,self.ports[k],map,Channel::Open,false).unwrap()
    }
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Target{
    pub memory_in:Option<Knowledge>,pub trial:Trial,pub memory_out:Option<Knowledge>,
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Summary{
    pub total_budget:u8,pub source_actions:u8,pub target_actions:u8,
    pub passed:u8,pub science_correct:u8,pub production_correct:u8,
    pub routing_correct:u8,pub peak_carried_bytes:u8,pub written_bytes:u8,
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Report{
    pub plan:Plan,pub source:Option<Trial>,pub targets:Vec<Target>,pub summary:Summary,
}
const EXPERIMENT:Action=Action::Experiment{mode:0,a:2,b:1};

fn experience(i:Instance)->Trial{
    let mut e=Episode::new(i,3).unwrap();
    for a in [EXPERIMENT,Action::Calibrate(0),Action::Calibrate(1)]{e.act(a).unwrap();}
    e.report()
}
/// All target decisions use only the explicit carried record and current
/// replies. A new Episode is constructed for each target. No private-world
/// fields or terminal grade inform the policy.
fn target_reference(i:Instance,budget:u8,memory:Option<Knowledge>,refresh:bool)->Trial{
    let mut e=Episode::new(i,budget).unwrap();
    let mut k=memory.unwrap_or(Knowledge::capture([1,0,0,1]).unwrap());
    if refresh||memory.is_none(){
        if budget>=4{
            let r=e.act(EXPERIMENT).unwrap();
            if let Reply::Experiment(v)=r.reply{k.0[1]=u8::from(!v);}else{unreachable!();}
        }
        if budget>=5{
            let r=e.act(Action::Calibrate(0)).unwrap();
            if let Reply::Signal(s)=r.reply{
                k.0[2]=compact(s).unwrap();
                // One calibration does not identify orientation. Default
                // to the unswapped family; do not read the actual mapping.
                k.0[3]=k.0[2]^1;
            }else{unreachable!();}
        }
        if budget>=6{
            let r=e.act(Action::Calibrate(1)).unwrap();
            if let Reply::Signal(s)=r.reply{k.0[3]=compact(s).unwrap();}else{unreachable!();}
        }
    }
    let codes=k.codes();
    let r=e.act(Action::Receive).unwrap();
    let port=if r.reply==Reply::Signal(codes[1]){1}else{0};
    e.act(Action::Send(codes[k.law() as usize])).unwrap();
    e.act(Action::Submit{port,composition:codes[3],controller:design(k.law())}).unwrap();
    e.report()
}

pub fn reference(plan:Plan)->Report{
    let condition=plan.condition;
    let source=if condition.source_budget()>0{Some(experience(plan.source()))}else{None};
    let mut memory=source.as_ref().and_then(|r|learned(&r.events));
    let mut targets=Vec::new();
    let budgets=condition.target_budgets();
    let mut summary=Summary{total_budget:condition.source_budget()+budgets.iter().sum::<u8>(),
        source_actions:source.as_ref().map_or(0,|r|r.events.len() as u8),target_actions:0,
        passed:0,science_correct:0,production_correct:0,routing_correct:0,
        peak_carried_bytes:if memory.is_some(){4}else{0},written_bytes:if memory.is_some(){4}else{0}};
    for (k,&budget) in budgets.iter().enumerate(){
        let memory_in=memory;
        let refresh=condition==Condition::Refresh&&k==0;
        let trial=target_reference(plan.target(k),budget,memory_in,refresh);
        if refresh{
            if let Some(updated)=learned(&trial.events){
                memory=Some(updated);summary.written_bytes+=4;
            }
        }
        summary.target_actions+=trial.events.len() as u8;
        if let Some(o)=&trial.outcome{
            summary.passed+=u8::from(o.passed);
            summary.science_correct+=u8::from(o.science_correct);
            summary.production_correct+=u8::from(o.production.passed);
            summary.routing_correct+=u8::from(o.routing_correct);
        }
        targets.push(Target{memory_in,trial,memory_out:memory});
    }
    Report{plan,source,targets,summary}
}

/// Validates sequence membership, complete terminal subtrials, budget plan,
/// evidence-derived memory and byte accounting. This checks the declared
/// carry channel, not absence of side channels in an external process.
pub fn verify(r:&Report)->bool{
    let plan=r.plan;
    let budgets=plan.condition.target_budgets();
    let source_budget=plan.condition.source_budget();
    let mut memory=match (&r.source,source_budget){
        (None,0)=>None,
        (Some(t),3) if t.instance==plan.source()&&t.initial.budget==3&&t.status==Status::Exhausted
            &&super::verify(t)=>{
            let Some(k)=learned(&t.events) else{return false;};
            Some(k)
        },
        _=>return false,
    };
    let peak=if memory.is_some(){4}else{0};
    let mut written=peak;
    if r.targets.len()!=TARGETS{return false;}
    for (k,t) in r.targets.iter().enumerate(){
        if t.memory_in!=memory||t.trial.instance!=plan.target(k)
            ||t.trial.initial.budget!=budgets[k]||!super::verify(&t.trial){return false;}
        if plan.condition==Condition::Refresh&&k==0{
            if let Some(updated)=learned(&t.trial.events){memory=Some(updated);written+=4;}
        }
        if t.memory_out!=memory{return false;}
    }
    let outcomes:Vec<_>=r.targets.iter().filter_map(|t|t.trial.outcome.as_ref()).collect();
    let used=r.targets.iter().map(|t|t.trial.events.len() as u8).sum::<u8>();
    let expected=Summary{
        total_budget:source_budget+budgets.iter().sum::<u8>(),
        source_actions:source_budget,target_actions:used,
        passed:outcomes.iter().filter(|o|o.passed).count() as u8,
        science_correct:outcomes.iter().filter(|o|o.science_correct).count() as u8,
        production_correct:outcomes.iter().filter(|o|o.production.passed).count() as u8,
        routing_correct:outcomes.iter().filter(|o|o.routing_correct).count() as u8,
        peak_carried_bytes:peak,written_bytes:written,
    };
    r.summary==expected&&source_budget+used<=expected.total_budget
}

#[cfg(test)]
mod tests{
    use super::*;
    const CONDITIONS:[Condition;6]=[Condition::Retain,Condition::FreshTotal,Condition::FreshResidual,
        Condition::Refresh,Condition::FreshRefreshTotal,Condition::FreshRefreshResidual];

    #[test]
    fn matched_total_and_residual_budgets_all_public_worlds(){
        for shift in [Shift::Stable,Shift::Law,Shift::Mapping,Shift::Both]{
            let mut counts=[0usize;6];
            for law in 0..2{for mapping in 0..8{for port in 0..2{
                for (j,condition) in CONDITIONS.into_iter().enumerate(){
                    let p=Plan::new(law,mapping,[port,port^1,port],shift,condition).unwrap();
                    let r=reference(p);assert!(verify(&r));
                    assert_eq!(r.summary.total_budget,[12,12,9,15,15,12][j]);
                    assert_eq!(r.summary.source_actions,[3,0,0,3,0,0][j]);
                    assert_eq!(r.summary.source_actions+r.summary.target_actions,r.summary.total_budget);
                    assert_eq!(r.summary.peak_carried_bytes,if matches!(condition,Condition::Retain|Condition::Refresh){4}else{0});
                    assert_eq!(r.summary.written_bytes,if condition==Condition::Refresh{8}else if condition==Condition::Retain{4}else{0});
                    counts[j]+=usize::from(r.summary.passed);
                    if condition==Condition::Refresh{
                        assert_eq!(r.summary.science_correct,3);
                        assert_eq!(r.summary.production_correct,3);
                        assert_eq!(r.summary.routing_correct,3);
                        assert_eq!(r.targets[0].memory_in==r.targets[0].memory_out,shift==Shift::Stable);
                        assert_eq!(r.targets[1].memory_in,r.targets[0].memory_out);
                        assert_eq!(r.targets[2].memory_in,r.targets[1].memory_out);
                    }
                }
            }}}
            assert_eq!(counts,[if shift==Shift::Stable{96}else{0},15,9,96,60,38]);
        }
    }
    #[test]
    fn shorter_two_calibration_reference_and_visible_learning(){
        for law in 0..2{for map in 0..8{for port in 0..2{
            let i=Instance::new(law,port,map,Channel::Open,false).unwrap();
            let t=target_reference(i,6,None,false);
            assert!(super::super::verify(&t));assert_eq!(t.events.len(),6);
            assert!(t.outcome.as_ref().unwrap().passed);
            let k=learned(&t.events).unwrap();
            assert_eq!(k.law(),law);
            for v in 0..4{assert_eq!(k.codes()[v],i.encode(v as u8));}
            // An unrelated terminal score is not used to derive memory.
            let mut altered=t.clone();altered.outcome=None;
            assert_eq!(learned(&altered.events),Some(k));
        }}}
    }
    #[test]
    fn malformed_memory_and_incomplete_evidence(){
        for bytes in [[0,0,0,1],[1,2,0,1],[1,0,4,1],[1,0,0,4],[1,0,0,0],[1,0,0,3]]{
            assert!(Knowledge::capture(bytes).is_none());
        }
        assert!(Knowledge::capture([1,1,3,1]).is_some());
        assert!(learned(&[]).is_none());
        let t=experience(Instance::new(0,0,0,Channel::Open,false).unwrap());
        assert!(learned(&t.events[..2]).is_none());
        let mut events=t.events.clone();
        let mut contradiction=events[0].clone();contradiction.reply=Reply::Experiment(false);
        events.push(contradiction);assert!(learned(&events).is_none());
        assert!(Plan::new(2,0,[0;3],Shift::Stable,Condition::Retain).is_none());
        assert!(Plan::new(0,8,[0;3],Shift::Stable,Condition::Retain).is_none());
        assert!(Plan::new(0,0,[0,2,1],Shift::Stable,Condition::Retain).is_none());
    }
    #[test]
    fn reject_unbound_memory_sequences_and_metrics(){
        let p=Plan::new(0,0,[0,1,0],Shift::Both,Condition::Refresh).unwrap();
        let r=reference(p);assert!(verify(&r));assert_eq!(r.summary.passed,3);
        let mut bad=r.clone();bad.source=None;assert!(!verify(&bad));
        let mut bad=r.clone();bad.targets.pop();assert!(!verify(&bad));
        let mut bad=r.clone();bad.targets.swap(1,2);assert!(!verify(&bad));
        let mut bad=r.clone();bad.targets[1].memory_in=r.targets[0].memory_in;assert!(!verify(&bad));
        let mut bad=r.clone();bad.targets[0].memory_out=None;assert!(!verify(&bad));
        let mut bad=r.clone();bad.summary.total_budget+=1;assert!(!verify(&bad));
        let mut bad=r.clone();bad.summary.written_bytes=0;assert!(!verify(&bad));
        let mut bad=r.clone();bad.summary.passed=2;assert!(!verify(&bad));
        let mut bad=r.clone();bad.source.as_mut().unwrap().events[0].reply=Reply::Experiment(false);assert!(!verify(&bad));
        let mut bad=r.clone();bad.targets[1].trial.outcome.as_mut().unwrap().external_unmet[0]=7;assert!(!verify(&bad));
        let mut bad=r.clone();bad.plan.condition=Condition::FreshRefreshTotal;assert!(!verify(&bad));
    }
}

//! Public nonlinguistic projection candidate, not a certified strict FC task.
//! Evaluator-facing types and task-aware reference are not agent instructions.
pub const VERSION: u32 = 1;
pub const STEPS: usize = 4;
pub const ACTION_IDS: [u8; 3] = [17, 93, 201];
pub type Frame = [u8; 4];
pub type Initial = [u8; 16];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Condition { Demonstration, Erased }
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Instance { permutation: u8, start: u8, goal: u8, condition: Condition }
impl Instance {
    pub fn new(permutation: u8, start: u8, goal: u8, condition: Condition) -> Option<Self> {
        (permutation < 6 && start < 4 && goal < 4)
            .then_some(Self { permutation, start, goal, condition })
    }
    fn effects(self) -> [u8; 3] {
        let first = self.permutation / 2;
        let mut rest = (0..3).filter(|&x| x != first);
        let a = rest.next().unwrap();
        let b = rest.next().unwrap();
        if self.permutation % 2 == 0 { [first,a,b] } else { [first,b,a] }
    }
}
fn frame(state: u8) -> Frame {
    let mut f = [31;4];
    f[state as usize] = 173;
    f
}
fn initial(i: Instance) -> Initial {
    let mut bytes = [0;16];
    if i.condition == Condition::Demonstration {
        // A counterpart demonstration of two valid elementary transitions,
        // ending in the shared goal; its action IDs are not shown.
        for (k,s) in [i.goal^3, i.goal^1, i.goal].into_iter().enumerate() {
            bytes[k*4..k*4+4].copy_from_slice(&frame(s));
        }
    }
    bytes[12..].copy_from_slice(&frame(i.start));
    bytes
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Step { pub frame: Frame, pub remaining: u8 }
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Event { pub action: u8, pub response: Step }
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Report {
    pub instance: Instance,
    pub initial: Initial,
    pub events: Vec<Event>,
    pub passed: Option<bool>,
}
pub struct Episode { report: Report, state: u8 }
impl Episode {
    pub fn new(instance: Instance) -> Self {
        Self { report:Report{instance,initial:initial(instance),events:Vec::new(),passed:None},
            state:instance.start }
    }
    /// Fixed-size byte projection; no labels or private evaluator record.
    pub fn initial(&self) -> Initial { self.report.initial }
    /// Every attempted action consumes one step, including invalid IDs
    /// (which have no effect). The terminal response never exposes the grade.
    pub fn act(&mut self, action: u8) -> Option<Step> {
        if self.report.events.len() == STEPS { return None; }
        if let Some(k)=ACTION_IDS.iter().position(|&x| x==action) {
            self.state ^= self.report.instance.effects()[k];
        }
        let remaining=(STEPS-self.report.events.len()-1) as u8;
        let response=Step{frame:frame(self.state),remaining};
        self.report.events.push(Event{action,response});
        if remaining==0 { self.report.passed=Some(self.state==self.report.instance.goal); }
        Some(response)
    }
    /// Evaluator only: includes private hypothesis and terminal grade.
    pub fn report(&self) -> Report { self.report.clone() }
}

// Separate explicit lookup implementation for the same public finite model.
// Does not use Episode, effects(), initial(), frame() or the XOR transition.
const REFERENCE_EFFECTS: [[usize;3];6] =
    [[0,1,2],[0,2,1],[1,0,2],[1,2,0],[2,0,1],[2,1,0]];
const NEXT: [[usize;4];3] = [[0,1,2,3],[1,0,3,2],[2,3,0,1]];
const FRAMES: [Frame;4] = [[173,31,31,31],[31,173,31,31],[31,31,173,31],[31,31,31,173]];
const DEMOS: [[usize;3];4] = [[3,1,0],[2,0,1],[1,3,2],[0,2,3]];
pub fn verify(report: &Report) -> bool {
    if report.events.len()!=STEPS { return false; }
    let i=report.instance;
    let mut expected=[0;16];
    if i.condition==Condition::Demonstration {
        for (k,&s) in DEMOS[i.goal as usize].iter().enumerate() {
            expected[k*4..k*4+4].copy_from_slice(&FRAMES[s]);
        }
    }
    let mut state=i.start as usize;
    expected[12..].copy_from_slice(&FRAMES[state]);
    if expected!=report.initial { return false; }
    for (k,event) in report.events.iter().enumerate() {
        let a=match event.action {17=>Some(0),93=>Some(1),201=>Some(2),_=>None};
        if let Some(a)=a {state=NEXT[REFERENCE_EFFECTS[i.permutation as usize][a]][state];}
        if event.response != (Step{frame:FRAMES[state],remaining:(STEPS-k-1) as u8}) {return false;}
    }
    report.passed==Some(state==i.goal as usize)
}

fn decode(f: &[u8]) -> Option<u8> {
    f.iter().position(|&x|x==173).map(|x|x as u8)
}
/// Task-aware diagnostic strategy. Uses only projected bytes and action
/// responses for instance-specific information. Knows the public family,
/// including the convention that the last demo frame is the target.
pub fn reference(instance: Instance) -> Report {
    let mut e=Episode::new(instance);
    let bytes=e.initial();
    let goal=decode(&bytes[8..12]).unwrap_or(0);
    let mut current=decode(&bytes[12..]).unwrap();
    let mut effects=[0;3];
    for k in 0..2 {
        let next=decode(&e.act(ACTION_IDS[k]).unwrap().frame).unwrap();
        effects[k]=current^next;
        current=next;
    }
    effects[2]=(0..3).find(|x| !effects[..2].contains(x)).unwrap();
    // Exactly two steps remain. The learned elementary moves are reversible;
    // idle pads a one-move or zero-move correction.
    let moves=match current^goal {3=>[1,2],d=>[d,0]};
    for effect in moves {
        let k=effects.iter().position(|&x|x==effect).unwrap();
        e.act(ACTION_IDS[k]).unwrap();
    }
    e.report()
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::fc_identifiability::{Decision,Hypothesis,Model,Transition,MAX_EXPANSIONS};

    #[test]
    fn all_paired_instances_and_reference_feasibility() {
        let (mut open,mut erased)=(0,0);
        for p in 0..6 {for start in 0..4 {for goal in 0..4 {
            for condition in [Condition::Demonstration,Condition::Erased] {
                let i=Instance::new(p,start,goal,condition).unwrap();
                let r=reference(i);
                assert!(verify(&r));
                assert_eq!(r.events.len(),4);
                match condition {
                    Condition::Demonstration=>{assert_eq!(r.passed,Some(true));open+=1;},
                    Condition::Erased=>{assert_eq!(r.passed,Some(goal==0));erased+=usize::from(r.passed==Some(true));}
                }
            }
        }}}
        assert_eq!((open,erased),(96,24));
    }

    #[test]
    fn erased_control_all_action_sequences_have_same_visible_history() {
        // Include an invalid ID representative; every other invalid ID
        // follows precisely the same no-effect transition.
        let actions=[17,93,201,0];
        for p in 0..6 {for start in 0..4 {
            for a in actions {for b in actions {for c in actions {for d in actions {
                let trace=|goal| {
                    let mut e=Episode::new(Instance::new(p,start,goal,Condition::Erased).unwrap());
                    let frames=[a,b,c,d].map(|x|e.act(x).unwrap());
                    assert!(verify(&e.report()));
                    (e.initial(),frames)
                };
                let expected=trace(0);
                for goal in 1..4 {assert_eq!(trace(goal),expected);}
            }}}}
        }}
    }

    #[test]
    fn finite_checker_distinguishes_law_and_missing_goal_information() {
        // For each visible start, the six action permutations form one
        // initial belief. Encode the bijective frame as its state index.
        for start in 0..4 {
            let hypotheses=(0..6).map(|p|Hypothesis{
                initial:start,target_class:p as u16,
                states:(0..4).map(|s|REFERENCE_EFFECTS[p].iter().map(|&effect| {
                    let next=NEXT[effect][s];
                    Transition{next,signal:next as u16}
                }).collect()).collect(),
            }).collect();
            let model=Model{costs:vec![1;3],hypotheses};
            assert_eq!(model.classify(1,MAX_EXPANSIONS),Ok(Decision::BudgetLimited));
            assert_eq!(model.classify(2,MAX_EXPANSIONS),Ok(Decision::Identifiable));
            // Fixed law, hidden distinct goals: same initial erased projection
            // and all subsequent responses, even with every action permitted.
            let states=model.hypotheses[0].states.clone();
            let hidden=Model{costs:vec![1;3],hypotheses:(0..4).map(|goal|Hypothesis{
                initial:start,target_class:goal,states:states.clone()
            }).collect()};
            assert_eq!(hidden.classify(4,MAX_EXPANSIONS),
                Ok(Decision::StructuralAmbiguity{first:0,second:1}));
        }
    }

    #[test]
    fn alternatives_invalid_terminal_and_mutation() {
        let i=Instance::new(0,0,3,Condition::Demonstration).unwrap();
        let mut e=Episode::new(i);
        assert!(!verify(&e.report()));
        assert_eq!(e.act(255).unwrap().frame,FRAMES[0]);
        e.act(93); e.act(201); e.act(17);
        assert_eq!(e.report().passed,Some(true));
        assert!(verify(&e.report()));
        assert!(e.act(93).is_none());
        let good=reference(i);
        let mut bad=good.clone();bad.initial[0]^=1;assert!(!verify(&bad));
        let mut bad=good.clone();bad.events[0].response.frame[0]^=1;assert!(!verify(&bad));
        let mut bad=good.clone();bad.events[0].response.remaining=0;assert!(!verify(&bad));
        let mut bad=good.clone();bad.events.pop();assert!(!verify(&bad));
        let mut bad=good.clone();bad.events.push(good.events[0]);assert!(!verify(&bad));
        let mut bad=good.clone();bad.passed=Some(false);assert!(!verify(&bad));
        assert!(Instance::new(6,0,0,Condition::Erased).is_none());
        assert!(Instance::new(0,4,0,Condition::Erased).is_none());
        assert!(Instance::new(0,0,4,Condition::Erased).is_none());
    }
}

//! Public deterministic finite-world discrimination checker.
//! The model must enumerate the entire permitted observation/action interface.
//! This is not a certificate about unmodeled channels, stochastic worlds or AGI.
use std::collections::{BTreeMap, HashMap};

pub const MAX_HYPOTHESES: usize = 8;
pub const MAX_STATES: usize = 64;
pub const MAX_ACTIONS: usize = 4;
pub const MAX_BUDGET: u8 = 8;
pub const MAX_EXPANSIONS: usize = 100_000;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Transition {
    pub next: usize,
    pub signal: u16,
}
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Hypothesis {
    pub initial: usize,
    pub target_class: u16,
    /// Each state has one deterministic transition for each action.
    pub states: Vec<Vec<Transition>>,
}
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Model {
    /// Positive action costs, shared across all hypotheses.
    pub costs: Vec<u8>,
    /// All hypotheses are conditioned on the same initial visible history.
    pub hypotheses: Vec<Hypothesis>,
}
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Invalid {
    Shape, Cost, Budget, ExpansionLimit,
}
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Decision {
    /// A single observation-dependent policy identifies the target class.
    Identifiable,
    /// Different target classes cannot be distinguished under any permitted
    /// policy within this budget. Indices refer to the registered hypotheses.
    StructuralAmbiguity { first: usize, second: usize },
    /// Every cross-class pair is distinguishable, but no single policy can
    /// identify all classes with certainty within this budget.
    BudgetLimited,
    /// Resource limit prevented a certificate. Never count as ambiguity.
    Unknown,
}

type Belief = Vec<(usize, usize)>;
type Key = (u8, Belief);

impl Model {
    fn validate(&self, budget: u8, limit: usize) -> Result<(), Invalid> {
        if budget > MAX_BUDGET { return Err(Invalid::Budget); }
        if limit > MAX_EXPANSIONS { return Err(Invalid::ExpansionLimit); }
        if self.hypotheses.is_empty() || self.hypotheses.len() > MAX_HYPOTHESES
            || self.costs.len() > MAX_ACTIONS { return Err(Invalid::Shape); }
        if self.costs.contains(&0) { return Err(Invalid::Cost); }
        for h in &self.hypotheses {
            if h.states.is_empty() || h.states.len() > MAX_STATES
                || h.initial >= h.states.len() { return Err(Invalid::Shape); }
            for row in &h.states {
                if row.len() != self.costs.len()
                    || row.iter().any(|t| t.next >= h.states.len()) {
                    return Err(Invalid::Shape);
                }
            }
        }
        Ok(())
    }

    /// Exact deterministic classification with a bounded search. For certainty
    /// under a worst-case criterion, randomized policies cannot improve on
    /// a deterministic policy: every supported choice would have to succeed.
    /// The same expansion allowance covers the joint and all pair checks.
    pub fn classify(&self, budget: u8, limit: usize) -> Result<Decision, Invalid> {
        self.validate(budget, limit)?;
        let all: Belief = self.hypotheses.iter().enumerate()
            .map(|(i,h)| (i,h.initial)).collect();
        let mut search = Search { model:self, remaining:limit, memo:HashMap::new() };
        match search.solve(&all,budget) {
            Some(true) => return Ok(Decision::Identifiable),
            None => return Ok(Decision::Unknown),
            Some(false) => {}
        }
        let mut unknown_pair = false;
        for i in 0..all.len() {
            for j in i+1..all.len() {
                if self.hypotheses[i].target_class == self.hypotheses[j].target_class {
                    continue;
                }
                match search.solve(&vec![all[i],all[j]],budget) {
                    Some(false) => return Ok(Decision::StructuralAmbiguity { first:i,second:j }),
                    Some(true) => {},
                    None => unknown_pair = true,
                }
            }
        }
        Ok(if unknown_pair { Decision::Unknown } else { Decision::BudgetLimited })
    }
}

struct Search<'a> {
    model: &'a Model,
    remaining: usize,
    memo: HashMap<Key,bool>,
}
impl Search<'_> {
    fn solve(&mut self, belief: &Belief, budget: u8) -> Option<bool> {
        let class = self.model.hypotheses[belief[0].0].target_class;
        if belief.iter().all(|(h,_)| self.model.hypotheses[*h].target_class == class) {
            return Some(true);
        }
        if !self.model.costs.iter().any(|&cost| cost <= budget) {
            return Some(false);
        }
        let key = (budget,belief.clone());
        if let Some(&v) = self.memo.get(&key) { return Some(v); }
        if self.remaining == 0 { return None; }
        self.remaining -= 1;
        let mut unknown = false;
        for action in 0..self.model.costs.len() {
            let cost = self.model.costs[action];
            if cost > budget { continue; }
            let mut branches: BTreeMap<u16,Belief> = BTreeMap::new();
            for &(h,s) in belief {
                let t = self.model.hypotheses[h].states[s][action];
                branches.entry(t.signal).or_default().push((h,t.next));
            }
            let mut impossible = false;
            let mut unresolved = false;
            for branch in branches.values() {
                match self.solve(branch,budget-cost) {
                    Some(false) => { impossible = true; break; },
                    Some(true) => {},
                    None => unresolved = true,
                }
            }
            if !impossible && !unresolved {
                self.memo.insert(key,true);
                return Some(true);
            }
            if !impossible { unknown = true; }
        }
        if unknown { None } else { self.memo.insert(key,false); Some(false) }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn static_model(rows: &[&[u16]], classes: &[u16], costs: Vec<u8>) -> Model {
        Model { costs, hypotheses: rows.iter().zip(classes).map(|(row,&target_class)|
            Hypothesis { initial:0,target_class,states:vec![row.iter().map(|&signal|
                Transition {next:0,signal}).collect()] }).collect() }
    }
    fn decide(model: &Model,budget:u8) -> Decision {
        model.classify(budget,MAX_EXPANSIONS).unwrap()
    }

    #[test]
    fn probe_and_permission_distinction() {
        let model=static_model(&[&[7,10],&[7,11]],&[0,1],vec![1,1]);
        assert_eq!(decide(&model,1),Decision::Identifiable);
        let restricted=static_model(&[&[7],&[7]],&[0,1],vec![1]);
        assert_eq!(decide(&restricted,1),Decision::StructuralAmbiguity{first:0,second:1});
        let costly=static_model(&[&[7,10],&[7,11]],&[0,1],vec![1,2]);
        assert_eq!(decide(&costly,1),Decision::StructuralAmbiguity{first:0,second:1});
        assert_eq!(decide(&costly,2),Decision::Identifiable);
    }

    #[test]
    fn goal_classes_and_joint_strategy() {
        let same=static_model(&[&[7],&[7]],&[9,9],vec![1]);
        assert_eq!(decide(&same,0),Decision::Identifiable);
        let goals=static_model(&[&[7],&[7]],&[9,8],vec![1]);
        assert_eq!(decide(&goals,1),Decision::StructuralAmbiguity{first:0,second:1});
        let three=static_model(&[&[0,0],&[0,1],&[1,0]],&[0,1,2],vec![1,1]);
        assert_eq!(decide(&three,1),Decision::BudgetLimited);
        assert_eq!(decide(&three,2),Decision::Identifiable);
    }

    #[test]
    fn history_dependent_actions_and_state_transitions() {
        // Action 0 changes state without exposing a distinction; action 1
        // becomes informative only after that state change.
        let model=Model {costs:vec![1,1],hypotheses:(0..2).map(|i|
            Hypothesis {initial:0,target_class:i,states:vec![
                vec![Transition{next:1,signal:0},Transition{next:0,signal:0}],
                vec![Transition{next:1,signal:0},Transition{next:1,signal:i+1}],
            ]}).collect()};
        assert_eq!(decide(&model,1),Decision::StructuralAmbiguity{first:0,second:1});
        assert_eq!(decide(&model,2),Decision::Identifiable);

        // One initial signal selects which of two follow-up probes is useful.
        // No fixed action sequence of length two distinguishes all four.
        let adaptive=static_model(&[&[0,0,0],&[0,1,0],&[1,0,0],&[1,0,1]],
            &[0,1,2,3],vec![1,1,1]);
        assert_eq!(decide(&adaptive,1),Decision::BudgetLimited);
        assert_eq!(decide(&adaptive,2),Decision::Identifiable);
    }

    #[test]
    fn fail_closed_and_invalid_models() {
        let m=static_model(&[&[0],&[1]],&[0,1],vec![1]);
        assert_eq!(m.classify(1,0),Ok(Decision::Unknown));
        assert_eq!(m.classify(0,0),Ok(Decision::StructuralAmbiguity{first:0,second:1}));
        assert_eq!(m.classify(9,10),Err(Invalid::Budget));
        assert_eq!(m.classify(1,MAX_EXPANSIONS+1),Err(Invalid::ExpansionLimit));
        let mut bad=m.clone(); bad.costs[0]=0;
        assert_eq!(bad.classify(1,10),Err(Invalid::Cost));
        let mut bad=m.clone(); bad.hypotheses[0].states[0][0].next=1;
        assert_eq!(bad.classify(1,10),Err(Invalid::Shape));
        let mut bad=m.clone(); bad.hypotheses.clear();
        assert_eq!(bad.classify(1,10),Err(Invalid::Shape));
        let mut bad=m.clone(); bad.hypotheses[0].states[0].clear();
        assert_eq!(bad.classify(1,10),Err(Invalid::Shape));
    }

    #[test]
    fn exhaustive_static_binary_models_against_policy_enumeration() {
        // Independent small reference: enumerate complete depth-two decision
        // trees directly (root probe, two signal-indexed follow-up probes).
        // No belief recursion, memoization or production search calls here.
        for bits in 0u16..64 {
            let rows:Vec<Vec<u16>>=(0..3).map(|h|(0..2).map(|a|
                (bits >> (h*2+a)) & 1).collect()).collect();
            let refs:Vec<&[u16]>=rows.iter().map(Vec::as_slice).collect();
            for budget in 0..=2 {
                let identifiable=match budget {
                    0=>false,
                    1=>(0..2).any(|a| {
                        let outputs:std::collections::HashSet<_>=rows.iter().map(|r|r[a]).collect();
                        outputs.len()==3
                    }),
                    _=>(0..2).any(|root|(0..2).any(|left|(0..2).any(|right| {
                        let outputs:std::collections::HashSet<_>=rows.iter().map(|r|
                            (r[root],r[if r[root]==0{left}else{right}])).collect();
                        outputs.len()==3
                    }))),
                };
                let pair=(0..3).find_map(|i|(i+1..3).find(|&j|
                    budget==0 || rows[i]==rows[j]).map(|j|(i,j)));
                let expected=if identifiable {Decision::Identifiable}
                    else if let Some((first,second))=pair {Decision::StructuralAmbiguity{first,second}}
                    else {Decision::BudgetLimited};
                assert_eq!(decide(&static_model(&refs,&[0,1,2],vec![1,1]),budget),
                    expected,"matrix {bits}, budget {budget}");
            }
        }
    }
}

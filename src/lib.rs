//! Public deterministic development environments, not a secure evaluation runner.
use std::collections::HashSet;

pub mod factory;
pub mod change_detection;
pub mod fc_identifiability;
pub mod fc_exchange;
pub mod fc_joint;
pub mod fc_grammar;
pub mod fc_repair;
pub mod fc_uncertainty;
pub mod fc_opaque_goal;
pub mod causal_circuit;
pub mod causal_holdout;
pub mod production_network;
pub mod engineering_sites;
pub mod transformation;
pub mod typed_production;
pub mod civilization;
pub mod long_memory;
pub mod source_reconciliation;

/// Public pilot action/report/scoring contract version (not the proposed v1 benchmark).
pub const PILOT_PROTOCOL_VERSION: u32 = 2;
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Domain { Abstract, Causal, Memory, Engineering }
pub const DOMAINS: [Domain; 4] = [Domain::Abstract, Domain::Causal, Domain::Memory, Domain::Engineering];

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Action { Probe(u32), Advance, Submit(u32) }

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Observation {
    Abstract { examples: [(u32, u32); 2], target: u32 },
    Causal { target: u32 },
    Memory { event: Option<(u32, u32)>, index: u32, target_key: u32 },
    Engineering { demand: u32, max_capacity: u32 },
    Value(u32),
    Terminal,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Status { Running, Passed, Failed, Exhausted }
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Error { Terminal, Budget, InvalidAction }

/// Every action call returns its response and post-call status, even on error.
/// A final probe/advance can return a normal observation with Exhausted status.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ActionOutcome {
    pub response: Result<Observation, Error>,
    pub status: Status,
}
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Event {
    pub action: Action,
    pub outcome: ActionOutcome,
}
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Report {
    pub domain: Domain,
    pub seed: u64,
    pub budget: u32,
    pub used: u32,
    pub status: Status,
    pub events: Vec<Event>,
}

#[derive(Debug, Clone)]
pub struct Episode {
    domain: Domain, seed: u64, budget: u32, used: u32, status: Status,
    a: u32, b: u32, target: u32, index: u32, events: Vec<Event>,
}

// Versioned public generator: wrapping SplitMix64 mixing, not cryptographic.
fn mix(mut x: u64) -> u64 {
    x = x.wrapping_add(0x9e3779b97f4a7c15);
    x = (x ^ (x >> 30)).wrapping_mul(0xbf58476d1ce4e5b9);
    x = (x ^ (x >> 27)).wrapping_mul(0x94d049bb133111eb);
    x ^ (x >> 31)
}
impl Episode {
    pub fn new(domain: Domain, seed: u64, budget: u32) -> Self {
        let a = 1 + (mix(seed) % 8) as u32;
        let b = (mix(seed ^ 1) % 20) as u32;
        let target = 3 + (mix(seed ^ 2) % 8) as u32;
        Self { domain, seed, budget, used: 0,
            status: if budget == 0 { Status::Exhausted } else { Status::Running },
            a, b, target, index: 0, events: Vec::new() }
    }
    fn rule(&self, x: u32) -> u32 { self.a * x + self.b }
    fn memory_event(&self) -> Option<(u32,u32)> {
        match self.index {
            0 => Some((7,self.a)),
            1 => Some((9,self.target)),
            2 => Some((7,self.b)),
            3 => Some((5,self.a + self.b)),
            _ => None,
        }
    }
    pub fn observe(&self) -> Observation {
        if self.status != Status::Running { return Observation::Terminal; }
        match self.domain {
            Domain::Abstract => Observation::Abstract { examples: [(0,self.b),(1,self.rule(1))], target:self.target },
            Domain::Causal => Observation::Causal { target:self.target },
            Domain::Memory => Observation::Memory { event:self.memory_event(), index:self.index, target_key:7 },
            Domain::Engineering => Observation::Engineering { demand:self.target, max_capacity:16 },
        }
    }
    pub fn status(&self) -> Status { self.status }
    /// Terminal calls do not consume budget or enter the event trace.
    pub fn act(&mut self, action: Action) -> ActionOutcome {
        if self.status != Status::Running {
            return ActionOutcome {
                response: Err(if self.status == Status::Exhausted { Error::Budget } else { Error::Terminal }),
                status: self.status,
            };
        }
        self.used += 1; // Every attempted nonterminal action consumes budget.
        let result = match action {
            Action::Probe(x) if self.domain == Domain::Causal && x <= 16 => Ok(Observation::Value(self.rule(x))),
            Action::Probe(x) if self.domain == Domain::Engineering && x <= 16 => Ok(Observation::Value(x.saturating_sub(1))),
            Action::Advance if self.domain == Domain::Memory && self.index < 4 => {
                self.index += 1;
                Ok(self.observe())
            }
            Action::Submit(value) => {
                let accepted = match self.domain {
                    Domain::Abstract | Domain::Causal => value == self.rule(self.target),
                    Domain::Memory => self.index == 4 && value == self.b,
                    // Independent fault cases: lose zero or one capacity unit.
                    Domain::Engineering => value <= 16 && [0,1].iter().all(|loss| value.saturating_sub(*loss) >= self.target),
                };
                self.status = if accepted { Status::Passed } else { Status::Failed };
                Ok(Observation::Terminal)
            }
            _ => Err(Error::InvalidAction),
        };
        if self.used == self.budget && self.status == Status::Running { self.status = Status::Exhausted; }
        let outcome = ActionOutcome { response: result, status: self.status };
        self.events.push(Event { action, outcome: outcome.clone() });
        outcome
    }
    pub fn report(&self) -> Report {
        Report { domain:self.domain, seed:self.seed, budget:self.budget, used:self.used, status:self.status, events:self.events.clone() }
    }
}

/// Replay consistency check only; the same world implementation is reused.
pub fn verify_replay(report: &Report) -> bool {
    let mut e = Episode::new(report.domain, report.seed, report.budget);
    for event in &report.events {
        if e.status() != Status::Running || e.act(event.action) != event.outcome { return false; }
    }
    e.report() == *report
}

/// Trusted reference policy using public observations and actions, no hidden fields.
pub fn reference(domain: Domain, seed: u64, budget: u32) -> Report {
    let mut e = Episode::new(domain, seed, budget);
    let answer = match e.observe() {
        Observation::Abstract { examples: [(_, b), (_, y)], target } => Some((y-b)*target+b),
        Observation::Causal { target } => {
            let b = e.act(Action::Probe(0)).response;
            let y = e.act(Action::Probe(1)).response;
            match (b,y) { (Ok(Observation::Value(b)),Ok(Observation::Value(y))) => Some((y-b)*target+b), _ => None }
        }
        Observation::Memory { .. } => {
            let mut last = None;
            while let Observation::Memory { event, index, target_key } = e.observe() {
                if let Some((k,v)) = event { if k == target_key { last = Some(v); } }
                if index == 4 { break; }
                if e.act(Action::Advance).response.is_err() { break; }
            }
            last
        }
        Observation::Engineering { demand, .. } => Some(demand+1),
        _ => None,
    };
    if let Some(answer) = answer {
        if e.status() == Status::Running { let _ = e.act(Action::Submit(answer)); }
    }
    e.report()
}

/// A public pilot trial is uniquely identified by its domain and seed.
/// Repeated trials at identical seeds and mixed budgets are not supported by this pilot.
pub type TrialId = (Domain, u64);

/// Domain-balanced descriptive scores for an externally fixed trial plan and one budget.
/// Rejects empty domains, duplicate planned or reported trials, missing/unexpected trials,
/// budget mismatches, running reports and replay inconsistencies. The caller must fix
/// the plan before execution; this API does not prove preregistration or authenticity.
/// This is not an official eight-domain score.
pub fn pilot_mean(plan: &[TrialId], budget: u32, reports: &[Report]) -> Option<f64> {
    if plan.len() != reports.len() { return None; }
    let mut remaining: HashSet<TrialId> = plan.iter().copied().collect();
    if remaining.len() != plan.len() { return None; }
    let mut counts = [0usize; DOMAINS.len()];
    let mut passed = [0usize; DOMAINS.len()];
    for report in reports {
        if report.budget != budget
            || !remaining.remove(&(report.domain, report.seed))
            || report.status == Status::Running
            || !verify_replay(report)
        { return None; }
        let i = DOMAINS.iter().position(|d| *d == report.domain)?;
        counts[i] += 1;
        if report.status == Status::Passed { passed[i] += 1; }
    }
    if !remaining.is_empty() || counts.contains(&0) { return None; }
    let sum: f64 = passed.iter().zip(counts.iter())
        .map(|(&p, &n)| p as f64 / n as f64).sum();
    Some(sum / DOMAINS.len() as f64)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn reference_passes_across_seeds() {
        for seed in 0..256 {
            for domain in DOMAINS {
                let r = reference(domain, seed, 32);
                assert_eq!(r.status, Status::Passed);
                assert!(verify_replay(&r));
                assert_eq!(r, reference(domain, seed, 32));
            }
        }
    }
    #[test]
    fn wrong_answers_and_terminal_rejection() {
        for d in DOMAINS {
            let mut e = Episode::new(d, 9, 2);
            assert_eq!(e.act(Action::Submit(u32::MAX)), ActionOutcome { response: Ok(Observation::Terminal), status: Status::Failed });
            assert_eq!(e.status(), Status::Failed);
            assert_eq!(e.act(Action::Submit(0)), ActionOutcome { response: Err(Error::Terminal), status: Status::Failed });
            assert_eq!(e.report().used, 1);
            assert!(verify_replay(&e.report()));
        }
    }
    #[test]
    fn zero_and_exact_budget() {
        let mut e = Episode::new(Domain::Causal, 0, 0);
        assert_eq!(e.act(Action::Probe(0)), ActionOutcome { response: Err(Error::Budget), status: Status::Exhausted });
        assert_eq!(e.report().used, 0);
        assert_eq!(reference(Domain::Causal, 0, 2).status, Status::Exhausted);
        assert_eq!(reference(Domain::Causal, 0, 3).status, Status::Passed);
        assert_eq!(reference(Domain::Memory, 0, 4).status, Status::Exhausted);
        assert_eq!(reference(Domain::Memory, 0, 5).status, Status::Passed);
    }
    #[test]
    fn invalid_actions_cost_and_tampering_fails() {
        let mut e = Episode::new(Domain::Abstract, 0, 1);
        assert_eq!(e.act(Action::Probe(u32::MAX)), ActionOutcome { response: Err(Error::InvalidAction), status: Status::Exhausted });
        assert_eq!(e.status(), Status::Exhausted);
        let mut r = e.report();
        assert!(verify_replay(&r));
        r.status = Status::Passed;
        assert!(!verify_replay(&r));
        let mut r = reference(Domain::Causal, 0, 3);
        r.events[0].outcome.response = Ok(Observation::Value(999));
        assert!(!verify_replay(&r));
    }
    #[test]
    fn engineering_alternative_and_boundary() {
        let mut e = Episode::new(Domain::Engineering, 7, 1);
        let Observation::Engineering { demand, .. } = e.observe() else { panic!() };
        e.act(Action::Submit(demand)).response.unwrap();
        assert_eq!(e.status(), Status::Failed);
        let mut e = Episode::new(Domain::Engineering, 7, 1);
        e.act(Action::Submit(16)).response.unwrap();
        assert_eq!(e.status(), Status::Passed);
    }
    #[test]
    fn aggregation_requires_all_domains() {
        let plan: Vec<_> = DOMAINS.iter().map(|&d| (d, 0)).collect();
        let r: Vec<_> = plan.iter().map(|&(d, s)| reference(d, s, 32)).collect();
        assert_eq!(pilot_mean(&plan, 32, &r), Some(1.0));
        assert_eq!(pilot_mean(&plan, 32, &r[..3]), None);
        assert_eq!(pilot_mean(&plan[..3], 32, &r[..3]), None);
        let r: Vec<_> = plan.iter().map(|&(d, s)| reference(d, s, 0)).collect();
        assert_eq!(pilot_mean(&plan, 0, &r), Some(0.0));
        assert_eq!(pilot_mean(&[], 0, &[]), None);
    }
    #[test]
    fn aggregation_rejects_selection_and_duplication() {
        let mut plan: Vec<_> = DOMAINS.iter().map(|&d| (d, 0)).collect();
        plan.push((Domain::Abstract, 1));
        let mut reports: Vec<_> = plan.iter().map(|&(d, s)| reference(d, s, 32)).collect();
        let mut failed = Episode::new(Domain::Abstract, 1, 32);
        failed.act(Action::Submit(u32::MAX));
        reports[4] = failed.report();
        assert_eq!(pilot_mean(&plan, 32, &reports), Some(0.875));
        let mut reversed = reports.clone();
        reversed.reverse();
        assert_eq!(pilot_mean(&plan, 32, &reversed), Some(0.875));
        let mut forged = reports.clone();
        forged.extend(std::iter::repeat_n(reports[0].clone(), 8));
        assert!(forged.iter().all(verify_replay));
        assert_eq!(pilot_mean(&plan, 32, &forged), None);
        let mut duplicate = reports.clone();
        duplicate[4] = reports[0].clone();
        assert_eq!(pilot_mean(&plan, 32, &duplicate), None);
        let mut duplicate_plan = plan.clone();
        duplicate_plan[4] = plan[0];
        assert_eq!(pilot_mean(&duplicate_plan, 32, &duplicate), None);
        let mut unexpected = reports.clone();
        unexpected[4] = reference(Domain::Abstract, 2, 32);
        assert_eq!(pilot_mean(&plan, 32, &unexpected), None);
        let mut wrong_budget = reports.clone();
        wrong_budget[4] = reference(Domain::Abstract, 1, 33);
        assert!(verify_replay(&wrong_budget[4]));
        assert_eq!(pilot_mean(&plan, 32, &wrong_budget), None);
        let mut running = reports.clone();
        running[4] = Episode::new(Domain::Abstract, 1, 32).report();
        assert!(verify_replay(&running[4]));
        assert_eq!(pilot_mean(&plan, 32, &running), None);
        let mut tampered = reports.clone();
        tampered[4].status = Status::Passed;
        assert_eq!(pilot_mean(&plan, 32, &tampered), None);
    }
    #[test]
    fn action_outcomes_bind_post_transition_status() {
        let mut e = Episode::new(Domain::Causal, 0, 2);
        assert_eq!(e.act(Action::Probe(0)), ActionOutcome { response: Ok(Observation::Value(5)), status: Status::Running });
        assert_eq!(e.act(Action::Probe(1)), ActionOutcome { response: Ok(Observation::Value(13)), status: Status::Exhausted });
        assert_eq!(e.observe(), Observation::Terminal);
        let mut r = e.report();
        assert!(verify_replay(&r));
        assert_eq!(e.act(Action::Probe(2)), ActionOutcome { response: Err(Error::Budget), status: Status::Exhausted });
        assert_eq!(e.report(), r);
        r.events[1].outcome.status = Status::Running;
        assert!(!verify_replay(&r));
        let mut e = Episode::new(Domain::Memory, 0, 1);
        assert_eq!(e.act(Action::Advance), ActionOutcome {
            response: Ok(Observation::Memory { event: Some((9,9)), index: 1, target_key: 7 }),
            status: Status::Exhausted,
        });
        assert_eq!(e.observe(), Observation::Terminal);
        assert!(verify_replay(&e.report()));
        let mut e = Episode::new(Domain::Abstract, 0, 1);
        assert_eq!(e.act(Action::Submit(77)), ActionOutcome { response: Ok(Observation::Terminal), status: Status::Passed });
        assert_eq!(e.act(Action::Advance), ActionOutcome { response: Err(Error::Terminal), status: Status::Passed });
        assert_eq!(e.report().used, 1);
    }
    #[test]
    fn fixed_public_known_answers() {
        // Golden fixtures computed separately with unsigned 64-bit wrapping arithmetic;
        // neither reference(), mix(), rule() nor verify_replay() derives these expectations.
        for (seed, a, b, target, answer) in [(0, 8, 5, 9, 77), (42, 6, 0, 5, 30), (u64::MAX, 1, 13, 8, 21)] {
            let mut e = Episode::new(Domain::Abstract, seed, 1);
            assert_eq!(e.observe(), Observation::Abstract { examples: [(0,b),(1,a+b)], target });
            assert_eq!(e.act(Action::Submit(answer)).status, Status::Passed);
            let mut e = Episode::new(Domain::Causal, seed, 3);
            assert_eq!(e.observe(), Observation::Causal { target });
            assert_eq!(e.act(Action::Probe(0)).response, Ok(Observation::Value(b)));
            assert_eq!(e.act(Action::Probe(1)).response, Ok(Observation::Value(a+b)));
            assert_eq!(e.act(Action::Submit(answer)).status, Status::Passed);
            let mut e = Episode::new(Domain::Memory, seed, 5);
            for (index, event) in [Some((7,a)), Some((9,target)), Some((7,b)), Some((5,a+b)), None].into_iter().enumerate() {
                assert_eq!(e.observe(), Observation::Memory { event, index: index as u32, target_key: 7 });
                if index < 4 { assert_eq!(e.act(Action::Advance).status, Status::Running); }
            }
            assert_eq!(e.act(Action::Submit(b)).status, Status::Passed);
            let mut e = Episode::new(Domain::Engineering, seed, 1);
            assert_eq!(e.observe(), Observation::Engineering { demand: target, max_capacity: 16 });
            assert_eq!(e.act(Action::Submit(target+1)).status, Status::Passed);
            let mut e = Episode::new(Domain::Engineering, seed, 1);
            assert_eq!(e.act(Action::Submit(target)).status, Status::Failed);
        }
    }
}

//! Public deterministic development environments, not a secure evaluation runner.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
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

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Event {
    pub action: Action,
    pub response: Result<Observation, Error>,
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
    pub fn act(&mut self, action: Action) -> Result<Observation, Error> {
        if self.status != Status::Running {
            return Err(if self.status == Status::Exhausted { Error::Budget } else { Error::Terminal });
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
        self.events.push(Event { action, response:result.clone() });
        result
    }
    pub fn report(&self) -> Report {
        Report { domain:self.domain, seed:self.seed, budget:self.budget, used:self.used, status:self.status, events:self.events.clone() }
    }
}

/// Replay consistency check only; the same world implementation is reused.
pub fn verify_replay(report: &Report) -> bool {
    let mut e = Episode::new(report.domain, report.seed, report.budget);
    for event in &report.events {
        if e.status() != Status::Running || e.act(event.action) != event.response { return false; }
    }
    e.report() == *report
}

/// Trusted reference policy using public observations and actions, no hidden fields.
pub fn reference(domain: Domain, seed: u64, budget: u32) -> Report {
    let mut e = Episode::new(domain, seed, budget);
    let answer = match e.observe() {
        Observation::Abstract { examples: [(_, b), (_, y)], target } => Some((y-b)*target+b),
        Observation::Causal { target } => {
            let b = e.act(Action::Probe(0));
            let y = e.act(Action::Probe(1));
            match (b,y) { (Ok(Observation::Value(b)),Ok(Observation::Value(y))) => Some((y-b)*target+b), _ => None }
        }
        Observation::Memory { .. } => {
            let mut last = None;
            while let Observation::Memory { event, index, target_key } = e.observe() {
                if let Some((k,v)) = event { if k == target_key { last = Some(v); } }
                if index == 4 { break; }
                if e.act(Action::Advance).is_err() { break; }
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

/// Domain-balanced descriptive scores; rejects incomplete or invalid trial data.
/// Pilot supports four domains only and has no official eight-domain score.
pub fn pilot_mean(reports: &[Report]) -> Option<f64> {
    let mut sum = 0.0;
    for domain in DOMAINS {
        let mut count = 0;
        let mut passed = 0;
        for report in reports.iter().filter(|r| r.domain == domain) {
            if !verify_replay(report) || report.status == Status::Running { return None; }
            count += 1;
            if report.status == Status::Passed { passed += 1; }
        }
        if count == 0 { return None; }
        sum += f64::from(passed) / f64::from(count);
    }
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
            assert_eq!(e.act(Action::Submit(u32::MAX)), Ok(Observation::Terminal));
            assert_eq!(e.status(), Status::Failed);
            assert_eq!(e.act(Action::Submit(0)), Err(Error::Terminal));
            assert_eq!(e.report().used, 1);
            assert!(verify_replay(&e.report()));
        }
    }
    #[test]
    fn zero_and_exact_budget() {
        let mut e = Episode::new(Domain::Causal, 0, 0);
        assert_eq!(e.act(Action::Probe(0)), Err(Error::Budget));
        assert_eq!(e.report().used, 0);
        assert_eq!(reference(Domain::Causal, 0, 2).status, Status::Exhausted);
        assert_eq!(reference(Domain::Causal, 0, 3).status, Status::Passed);
        assert_eq!(reference(Domain::Memory, 0, 4).status, Status::Exhausted);
        assert_eq!(reference(Domain::Memory, 0, 5).status, Status::Passed);
    }
    #[test]
    fn invalid_actions_cost_and_tampering_fails() {
        let mut e = Episode::new(Domain::Abstract, 0, 1);
        assert_eq!(e.act(Action::Probe(u32::MAX)), Err(Error::InvalidAction));
        assert_eq!(e.status(), Status::Exhausted);
        let mut r = e.report();
        assert!(verify_replay(&r));
        r.status = Status::Passed;
        assert!(!verify_replay(&r));
        let mut r = reference(Domain::Causal, 0, 3);
        r.events[0].response = Ok(Observation::Value(999));
        assert!(!verify_replay(&r));
    }
    #[test]
    fn engineering_alternative_and_boundary() {
        let mut e = Episode::new(Domain::Engineering, 7, 1);
        let Observation::Engineering { demand, .. } = e.observe() else { panic!() };
        e.act(Action::Submit(demand)).unwrap();
        assert_eq!(e.status(), Status::Failed);
        let mut e = Episode::new(Domain::Engineering, 7, 1);
        e.act(Action::Submit(16)).unwrap();
        assert_eq!(e.status(), Status::Passed);
    }
    #[test]
    fn aggregation_requires_all_domains() {
        let r: Vec<_> = DOMAINS.iter().map(|d| reference(*d, 0, 32)).collect();
        assert_eq!(pilot_mean(&r), Some(1.0));
        assert_eq!(pilot_mean(&r[..3]), None);
        let r: Vec<_> = DOMAINS.iter().map(|d| reference(*d, 0, 0)).collect();
        assert_eq!(pilot_mean(&r), Some(0.0));
    }
}

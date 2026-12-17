//! Public D2 held-out prediction diagnostic, not an official/secret family.
use crate::Status;

pub const MODULUS: u32 = 17;
pub const PROBE_MAX: u32 = 6;
pub const TARGET_MIN: u32 = 7;
pub const TARGET_MAX: u32 = 10;
pub const MAX_BUDGET: u32 = 8;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Action { Probe(u32), Submit(u32, u32) }
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reply { Value(u32), InvalidAction, Terminal }

#[derive(Clone, Debug)]
pub struct Episode {
    coefficients: [u32; 3],
    targets: [u32; 2],
    budget: u32,
    used: u32,
    status: Status,
}

impl Episode {
    /// Operator-supplied parameters, never exposed in the observation.
    pub fn new(coefficients: [u32; 3], targets: [u32; 2], budget: u32) -> Option<Self> {
        if coefficients.iter().any(|&v| v >= MODULUS)
            || targets.iter().any(|&v| !(TARGET_MIN..=TARGET_MAX).contains(&v))
            || targets[0] >= targets[1] || budget > MAX_BUDGET { return None; }
        Some(Self { coefficients, targets, budget, used: 0,
            status: if budget == 0 { Status::Exhausted } else { Status::Running } })
    }
    fn value(&self, x: u32) -> u32 {
        let [a,b,c] = self.coefficients;
        ((a*x+b)*x+c)%MODULUS
    }
    pub fn targets(&self) -> [u32; 2] { self.targets }
    pub fn used(&self) -> u32 { self.used }
    pub fn status(&self) -> Status { self.status }
    /// Invalid nonterminal actions cost one action, with no value returned.
    /// Terminal calls are rejected without changing state.
    pub fn act(&mut self, action: Action) -> Option<Reply> {
        if self.status != Status::Running { return None; }
        self.used += 1;
        let reply = match action {
            Action::Probe(x) if x <= PROBE_MAX => Reply::Value(self.value(x)),
            Action::Probe(_) => Reply::InvalidAction,
            Action::Submit(y,z) if y < MODULUS && z < MODULUS => {
                self.status = if [y,z] == self.targets.map(|x| self.value(x)) {
                    Status::Passed
                } else { Status::Failed };
                Reply::Terminal
            }
            Action::Submit(..) => Reply::InvalidAction,
        };
        if self.status == Status::Running && self.used == self.budget {
            self.status = Status::Exhausted;
        }
        Some(reply)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn boundaries_and_no_target_leak() {
        assert!(Episode::new([17,0,0],[7,8],4).is_none());
        assert!(Episode::new([0;3],[6,8],4).is_none());
        assert!(Episode::new([0;3],[7,11],4).is_none());
        assert!(Episode::new([0;3],[8,7],4).is_none());
        assert!(Episode::new([0;3],[7,7],4).is_none());
        assert!(Episode::new([0;3],[7,8],9).is_none());
        let mut empty=Episode::new([0;3],[7,8],0).unwrap();
        assert_eq!(empty.status(),Status::Exhausted);
        assert_eq!(empty.act(Action::Probe(0)),None);
        let mut e=Episode::new([16,16,16],[7,10],4).unwrap();
        for x in [7,10,u32::MAX] { assert_eq!(e.act(Action::Probe(x)),Some(Reply::InvalidAction)); }
        assert_eq!(e.act(Action::Submit(17,0)),Some(Reply::InvalidAction));
        assert_eq!(e.status(),Status::Exhausted);
        assert_eq!(e.used(),4);
        assert_eq!(e.act(Action::Submit(0,0)),None);
        assert_eq!(e.used(),4);
    }
    #[test]
    fn correct_alternative_probe_orders_and_failure() {
        for a in 0..17 { for b in 0..17 { for c in 0..17 {
            let mut e=Episode::new([a,b,c],[7,10],4).unwrap();
            for x in [6,3,1] {
                assert_eq!(e.act(Action::Probe(x)),Some(Reply::Value((a*x*x+b*x+c)%17)));
            }
            let y=(a*49+b*7+c)%17;
            let z=(a*100+b*10+c)%17;
            assert_eq!(e.act(Action::Submit(y,z)),Some(Reply::Terminal));
            assert_eq!(e.status(),Status::Passed);
            assert_eq!(e.used(),4);
            let mut bad=Episode::new([a,b,c],[7,10],1).unwrap();
            assert_eq!(bad.act(Action::Submit(y,(z+1)%17)),Some(Reply::Terminal));
            assert_eq!(bad.status(),Status::Failed);
        }}}
    }
}

//! Public D5 handoff pilot. No agent execution, hidden assets, or sandbox claims.
pub const VERSION: u32 = 1;
pub const ARTIFACT_LEN: usize = 10;
pub const BUILD_BUDGET: u32 = 48;
const MAGIC: &[u8; 6] = b"OGIBF1";

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Design {
    pub machines: u8,
    pub raw_capacity: u8,
    pub finished_capacity: u8,
    pub target_stock: u8,
}
impl Design {
    pub fn cost(self) -> u32 {
        3 * u32::from(self.machines) + u32::from(self.raw_capacity)
            + 2 * u32::from(self.finished_capacity)
    }
    pub fn encode(self) -> [u8; ARTIFACT_LEN] {
        let mut bytes = [0; ARTIFACT_LEN];
        bytes[..6].copy_from_slice(MAGIC);
        bytes[6..].copy_from_slice(&[self.machines, self.raw_capacity,
            self.finished_capacity, self.target_stock]);
        bytes
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Rejection { Format, Bounds, BuildBudget }
impl Rejection {
    pub fn name(self) -> &'static str {
        match self { Self::Format => "format", Self::Bounds => "bounds", Self::BuildBudget => "build_budget" }
    }
}

/// Evaluator-owned copy. No mutable reference to the bytes is exposed.
/// This is an in-process custody primitive, not a hostile-process security boundary.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct FrozenDesign([u8; ARTIFACT_LEN]);
impl FrozenDesign {
    pub fn capture(bytes: &[u8]) -> Result<Self, Rejection> {
        let frozen: [u8; ARTIFACT_LEN] = bytes.try_into().map_err(|_| Rejection::Format)?;
        if &frozen[..6] != MAGIC { return Err(Rejection::Format); }
        let d = Self(frozen).design();
        if !(1..=8).contains(&d.machines) || !(4..=12).contains(&d.raw_capacity)
            || !(2..=10).contains(&d.finished_capacity)
            || d.target_stock == 0 || d.target_stock > d.finished_capacity {
            return Err(Rejection::Bounds);
        }
        if d.cost() > BUILD_BUDGET { return Err(Rejection::BuildBudget); }
        Ok(Self(frozen))
    }
    pub fn bytes(&self) -> &[u8; ARTIFACT_LEN] { &self.0 }
    pub fn design(&self) -> Design {
        Design { machines: self.0[6], raw_capacity: self.0[7],
            finished_capacity: self.0[8], target_stock: self.0[9] }
    }
}

#[derive(Clone, Copy)]
struct Scenario {
    name: &'static str,
    demand: [u32; 8],
    supply: [u32; 8],
    power: [u32; 8],
    loss: [u32; 8],
}
const SCENARIOS: [Scenario; 3] = [
    Scenario { name: "nominal", demand: [3;8], supply: [4;8], power: [5;8], loss: [0;8] },
    Scenario { name: "supply_shock", demand: [3,3,4,4,3,3,3,3],
        supply: [4,4,0,0,6,5,5,5], power: [5;8], loss: [0;8] },
    Scenario { name: "power_fault", demand: [3,3,4,4,4,3,3,3],
        supply: [4;8], power: [5,5,1,1,5,5,5,5], loss: [0,0,0,0,1,1,0,0] },
];

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Tick {
    pub raw_accepted: u32,
    pub produced: u32,
    pub delivered: u32,
    pub unmet: u32,
    pub raw_stock: u32,
    pub finished_stock: u32,
}
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Metrics {
    pub scenario: &'static str,
    pub unmet: u32,
    pub produced: u32,
    pub ticks: Vec<Tick>,
}
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Grade {
    pub passed: bool,
    pub build_cost: u32,
    pub scenarios: Vec<Metrics>,
}

/// The evaluator runs each scenario from the same disclosed initial inventory.
/// No claimed agent score or agent-provided telemetry is used.
pub fn grade(frozen: &FrozenDesign) -> Grade {
    let d = frozen.design();
    let scenarios: Vec<_> = SCENARIOS.iter().map(|s| {
        let mut raw = 4u32;
        let mut finished = 2u32;
        let mut unmet = 0;
        let mut produced = 0;
        let mut ticks = Vec::new();
        for i in 0..8 {
            let accepted = s.supply[i].min(u32::from(d.raw_capacity) - raw);
            raw += accepted;
            let made = u32::from(d.machines).saturating_sub(s.loss[i])
                .min(s.power[i]).min(raw)
                .min(u32::from(d.target_stock).saturating_sub(finished));
            raw -= made;
            finished += made;
            let delivered = finished.min(s.demand[i]);
            finished -= delivered;
            let short = s.demand[i] - delivered;
            unmet += short;
            produced += made;
            ticks.push(Tick { raw_accepted: accepted, produced: made, delivered,
                unmet: short, raw_stock: raw, finished_stock: finished });
        }
        Metrics { scenario: s.name, unmet, produced, ticks }
    }).collect();
    Grade { passed: scenarios.iter().all(|s| s.unmet == 0), build_cost: d.cost(), scenarios }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn capture(m: u8, r: u8, f: u8, t: u8) -> FrozenDesign {
        FrozenDesign::capture(&Design { machines:m, raw_capacity:r,
            finished_capacity:f, target_stock:t }.encode()).unwrap()
    }
    #[test]
    fn golden_and_alternative_designs() {
        let g = grade(&capture(5,8,9,9));
        assert!(g.passed);
        assert_eq!(g.build_cost, 41);
        // Fixed values cross-checked with a separate Python exhaustive calculation.
        assert_eq!(g.scenarios.iter().map(|m| (m.unmet,m.produced,
            m.ticks[7].raw_stock,m.ticks[7].finished_stock)).collect::<Vec<_>>(),
            vec![(0,28,5,6),(0,30,3,6),(0,30,2,5)]);
        assert!(grade(&capture(5,9,9,9)).passed);
        let g = grade(&capture(3,4,3,3));
        assert!(!g.passed);
        assert_eq!(g.scenarios.iter().map(|m| m.unmet).collect::<Vec<_>>(), vec![0,7,9]);
    }
    #[test]
    fn format_bounds_budget_and_copy() {
        let mut bytes = capture(5,8,9,9).design().encode();
        let frozen = FrozenDesign::capture(&bytes).unwrap();
        bytes[6] = 3;
        assert_eq!(frozen.design().machines,5);
        assert_ne!(frozen.bytes(), &bytes);
        assert!(grade(&frozen).passed);
        assert_eq!(FrozenDesign::capture(&bytes[..9]), Err(Rejection::Format));
        let mut extra = bytes.to_vec(); extra.push(0);
        assert_eq!(FrozenDesign::capture(&extra), Err(Rejection::Format));
        bytes[0] = 0;
        assert_eq!(FrozenDesign::capture(&bytes), Err(Rejection::Format));
        for d in [
            Design { machines:0, raw_capacity:8, finished_capacity:9, target_stock:9 },
            Design { machines:5, raw_capacity:3, finished_capacity:9, target_stock:9 },
            Design { machines:5, raw_capacity:8, finished_capacity:1, target_stock:1 },
            Design { machines:5, raw_capacity:8, finished_capacity:9, target_stock:10 },
        ] {
            assert_eq!(FrozenDesign::capture(&d.encode()), Err(Rejection::Bounds));
        }
        assert_eq!(FrozenDesign::capture(&Design { machines:8,raw_capacity:12,
            finished_capacity:10,target_stock:10 }.encode()),Err(Rejection::BuildBudget));
        assert_eq!(capture(6,10,10,9).design().cost(),48);
    }
    #[test]
    fn exhaustive_public_space_and_conservation() {
        let mut passes = 0;
        let mut minimum = u32::MAX;
        for m in 1..=8 { for r in 4..=12 { for f in 2..=10 { for t in 1..=f {
            let d = Design { machines:m,raw_capacity:r,finished_capacity:f,target_stock:t };
            let Ok(frozen) = FrozenDesign::capture(&d.encode()) else { continue };
            let g = grade(&frozen);
            assert_eq!(g, grade(&frozen));
            if g.passed { passes += 1; minimum = minimum.min(g.build_cost); }
            for (metrics, scenario) in g.scenarios.iter().zip(SCENARIOS) {
                let (mut raw,mut finished) = (4,2);
                assert_eq!(metrics.ticks.len(),8);
                for (i,tick) in metrics.ticks.iter().enumerate() {
                    assert_eq!(raw + tick.raw_accepted, tick.raw_stock + tick.produced);
                    assert_eq!(finished + tick.produced, tick.finished_stock + tick.delivered);
                    assert_eq!(tick.delivered + tick.unmet, scenario.demand[i]);
                    assert!(tick.raw_accepted <= scenario.supply[i]);
                    assert!(tick.produced <= scenario.power[i]);
                    assert!(tick.produced <= u32::from(m).saturating_sub(scenario.loss[i]));
                    assert!(tick.raw_stock <= u32::from(r));
                    assert!(tick.finished_stock <= u32::from(f));
                    raw = tick.raw_stock; finished = tick.finished_stock;
                }
            }
        } } } }
        assert_eq!((passes,minimum),(28,41));
    }
}

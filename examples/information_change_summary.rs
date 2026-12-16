use ogib::change_detection::hybrid::{Scenario,information::{self,Plan,Policy}};
fn main(){
    for scenario in [Scenario::Stable,Scenario::Detectable,Scenario::Aliased,Scenario::Mixed]{
        for policy in [Policy::InferOnly,Policy::Gain{threshold:1},Policy::Gain{threshold:2},
            Policy::Gain{threshold:4},Policy::Gain{threshold:6},Policy::Gain{threshold:8},Policy::Gain{threshold:10}]{
            let (mut pass,mut used,mut rechecks)=(0u32,0u32,0u32);let mut errors=[0u32;3];
            for seed in 0..64{
                let r=information::reference(Plan::new(seed,scenario,policy,6).unwrap());let s=r.summary;
                pass+=u32::from(s.passed);used+=u32::from(s.used);rechecks+=u32::from(s.rechecks);
                for (a,b) in errors.iter_mut().zip(s.errors){*a+=u32::from(b);}
            }
            println!("{scenario:?} {policy:?} pass={pass}/19200 actions={used} rechecks={rechecks} errors={errors:?}");
        }
    }
}

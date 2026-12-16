use ogib::change_detection::hybrid::{Scenario,pooled::{self,Plan,Policy}};
fn main(){
    let policies=[Policy::Local(25),Policy::Local(37),Policy::Local(39),
        Policy::Pool{early:25,reserve:0},Policy::Pool{early:25,reserve:1},
        Policy::Pool{early:25,reserve:2},Policy::Pool{early:25,reserve:3},
        Policy::Pool{early:25,reserve:4},Policy::Pool{early:25,reserve:5},Policy::Pool{early:25,reserve:6}];
    for scenario in [Scenario::Stable,Scenario::Detectable,Scenario::Aliased,Scenario::Mixed]{
        for policy in policies{
            let (mut pass,mut used,mut repeats,mut corrections)=(0u32,0u32,0u32,0u32);
            let mut errors=[0u32;3];
            for seed in 0..64{
                let r=pooled::reference(Plan::new(seed,scenario,policy,6).unwrap());
                assert!(pooled::verify(&r));let s=r.summary;
                pass+=u32::from(s.passed);used+=u32::from(s.used);repeats+=u32::from(s.repeated);
                corrections+=u32::from(s.corrections);
                for (a,b) in errors.iter_mut().zip(s.errors_by_kind){*a+=u32::from(b);}
            }
            println!("{scenario:?} {policy:?} pass={pass}/19200 actions={used} repeated={repeats} corrections={corrections} errors={errors:?}");
        }
    }
}

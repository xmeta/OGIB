use ogib::change_detection::noisy::{self,Plan,Policy,Scenario};
fn main(){
    for scenario in [Scenario::Stable,Scenario::Low,Scenario::High,Scenario::Mixed]{
        for noise in 0..=2{
            for policy in [Policy::InferOnly,Policy::Fixed(16),Policy::Fixed(34),
                Policy::Uncertain(50),Policy::Uncertain(65),Policy::Uncertain(80)]{
                let (mut passed,mut used,mut flips,mut corrections)=(0u32,0u32,0u32,0u32);
                let mut errors=[0u32;3];
                for seed in 0..64{
                    let r=noisy::reference(Plan::new(seed,scenario,noise,policy,6).unwrap());
                    assert!(noisy::verify(&r));let s=r.summary;
                    passed+=u32::from(s.passed);used+=u32::from(s.used);
                    flips+=u32::from(s.sensor_flips);corrections+=u32::from(s.corrections);
                    for (a,b) in errors.iter_mut().zip(s.errors_by_phase){*a+=u32::from(b);}
                }
                println!("{scenario:?} noise={noise}/8 {policy:?} pass={passed}/19200 actions={used} flips={flips} corrections={corrections} errors={errors:?}");
            }
        }
    }
}

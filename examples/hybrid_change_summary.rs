//! Deterministic public paired diagnostic, not model performance.
use ogib::change_detection::hybrid::{self,Plan,Policy,Scenario};
fn main(){
    let policies=[Policy::Retain,Policy::Residual,Policy::Periodic(25),Policy::Periodic(30),
        Policy::Periodic(39),Policy::Hybrid(25),Policy::Hybrid(30),Policy::Hybrid(39)];
    println!("hybrid change public diagnostic: 64 seeds, 300 episodes/sequence; equal cap 312");
    for scenario in [Scenario::Stable,Scenario::Detectable,Scenario::Aliased,Scenario::Mixed]{
        for policy in policies{
            let (mut passed,mut queries,mut corrections,mut redundant,mut writes)=(0u32,0u32,0u32,0u32,0u32);
            let mut errors=[0u32;3];
            for seed in 0..64{
                let r=hybrid::reference(Plan::new(seed,scenario,policy).unwrap());assert!(hybrid::verify(&r));
                let s=r.summary;passed+=u32::from(s.passed);queries+=u32::from(s.queries);
                corrections+=u32::from(s.corrections);redundant+=u32::from(s.redundant_checks);
                writes+=u32::from(s.logical_writes);
                for (i,n) in errors.iter_mut().enumerate(){*n+=u32::from(s.errors_by_kind[i]);}
            }
            println!("{scenario:?} {policy:?} passed={passed}/19200 queries={queries} corrections={corrections} redundant={redundant} writes={writes} errors={errors:?}");
        }
    }
}

//! Operator-only summary of the existing public transfer reference.
//! No changes to historical transfer semantics.
use ogib::civilization::transfer::{self,Condition,Plan,Shift};
fn main(){
    for shift in [Shift::Stable,Shift::Law,Shift::Mapping,Shift::Both] {
        let mut counts=[0usize;6];
        for law in 0..2 {for m in 0..8 {for port in 0..2 {
            for (j,c) in [Condition::Retain,Condition::FreshTotal,Condition::FreshResidual,
                Condition::Refresh,Condition::FreshRefreshTotal,Condition::FreshRefreshResidual].into_iter().enumerate(){
                let p=Plan::new(law,m,[port,port^1,port],shift,c).unwrap();
                let r=transfer::reference(p);assert!(transfer::verify(&r));
                counts[j]+=usize::from(r.summary.passed);
            }
        }}}
        println!("{counts:?}");
    }
}

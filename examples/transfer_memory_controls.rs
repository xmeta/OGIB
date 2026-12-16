//! Public fixed-content intervention summary.
use ogib::civilization::transfer::{Shift,memory_controls::{self,Plan,Mode}};
fn main(){
    for shift in [Shift::Stable,Shift::Law,Shift::Mapping,Shift::Both]{
        for label in ["learned","random","oracle"]{
            let (mut sequences,mut passes,mut all,mut science,mut composition,mut route,mut production)=(0u32,0u32,0u32,0u32,0u32,0u32,0u32);
            for law in 0..2{for m in 0..8{for port in 0..2{
                for draw in 0..if label=="random"{16}else{1}{
                    let mode=match label{"learned"=>Mode::Learned,"random"=>Mode::Random(draw),_=>Mode::Oracle};
                    let r=memory_controls::reference(Plan::new(law,m,[port,port^1,port],shift,mode).unwrap());
                    assert!(memory_controls::verify(&r));let s=r.summary;
                    sequences+=1;passes+=u32::from(s.passed);all+=u32::from(s.all_passed);
                    science+=u32::from(s.science_correct);composition+=u32::from(s.composition_correct);
                    route+=u32::from(s.routing_correct);production+=u32::from(s.production_correct);
                }
            }}}
            println!("{shift:?} {label}: sequences={sequences} targets={} passes={passes} all_pass={all} science={science} composition={composition} routing={route} production={production}",3*sequences);
        }
    }
}

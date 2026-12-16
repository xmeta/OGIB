//! Operator-only public document export and frozen artifact grader.
use ogib::source_reconciliation as d;
use std::io::{self,Read};
fn run()->Option<bool>{
    let args:Vec<_>=std::env::args().collect();
    if args.len()!=4{return None;}
    let rows=d::generate(args[2].parse().ok()?,args[3].parse().ok()?)?;
    match args[1].as_str(){
        "documents"=>{
            for r in rows{println!("{}\t{}\t{}\t{}\t{}",r.id,r.key,r.authority,r.revision,r.value);}
            Some(true)
        },
        "grade"=>{
            let mut raw=Vec::new();io::stdin().take(17).read_to_end(&mut raw).ok()?;
            let a=d::decode(&raw)?;
            let g=d::grade(&rows,&a)?;
            println!("{} {} {} {}",u8::from(g[0]),u8::from(g[1]),u8::from(g[2]),u8::from(g[3]));
            Some(g.into_iter().all(|x|x))
        },_=>None
    }
}
fn main(){std::process::exit(match run(){Some(true)=>0,Some(false)=>1,None=>2});}

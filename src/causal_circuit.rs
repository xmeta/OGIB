//! Public D4/D5 diagnostic: active law discovery and variable-topology synthesis.
//! Synthetic Boolean circuits only; not physical hardware or a strict FC task.
pub const VERSION: u32 = 1;
pub const MAX_GATES: usize = 18;
pub const MAX_PROBES: u8 = 4;
const MAGIC: &[u8;5] = b"OGCC1";
const TARGET: u8 = 0b0110; // XOR on input pairs 00,01,10,11.

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Law { Nand, Nor }
impl Law {
    fn apply(self,a:bool,b:bool)->bool {
        match self {Self::Nand=>!(a&&b),Self::Nor=>!(a||b)}
    }
    fn mask(self)->u8 {
        (0..4).map(|i|u8::from(self.apply(i&2!=0,i&1!=0))<<i).sum()
    }
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Condition { UnknownLaw, KnownLaw }
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Initial {
    pub passive: [bool;2], // outputs for 00 and 11
    pub disclosed_mask: Option<u8>,
    pub probe_budget: u8,
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Probe { pub input:u8, pub output:Option<bool> }
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Rejection { Format, Bounds, Topology }

/// Artifact: OGCC1, gate count, predicted four-bit law mask, two input
/// references per gate, three output references. References 0/1 are primary
/// inputs, gate k produces reference k+2. All edges must go forward.
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct FrozenCircuit(Vec<u8>);
impl FrozenCircuit {
    pub fn capture(bytes:&[u8])->Result<Self,Rejection>{
        if bytes.len()<10 || &bytes[..5]!=MAGIC {return Err(Rejection::Format);}
        let n=usize::from(bytes[5]);
        if !(1..=MAX_GATES).contains(&n)||bytes[6]>15{return Err(Rejection::Bounds);}
        if bytes.len()!=10+2*n{return Err(Rejection::Format);}
        for k in 0..n{
            if bytes[7+2*k..9+2*k].iter().any(|&v|usize::from(v)>=k+2){
                return Err(Rejection::Topology);
            }
        }
        if bytes[7+2*n..].iter().any(|&v|usize::from(v)>=n+2){
            return Err(Rejection::Topology);
        }
        Ok(Self(bytes.to_vec()))
    }
    pub fn bytes(&self)->&[u8]{&self.0}
    pub fn gate_count(&self)->usize{usize::from(self.0[5])}
    pub fn prediction(&self)->u8{self.0[6]}
}

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Scenario {
    /// Gate ordinal (zero-based) and stuck value; None = no fault.
    pub fault:Option<(u8,bool)>,
    pub output_mask:u8,
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Grade {
    pub science_correct:bool,
    pub engineering_correct:bool,
    pub scenarios:Vec<Scenario>,
}
impl Grade {
    pub fn passed(&self)->bool{self.science_correct&&self.engineering_correct}
}

/// Evaluator-only simulator. Independently reset the network for every
/// primary input and fault scenario. Voter is part of the fixed task interface.
pub fn grade(law:Law,circuit:&FrozenCircuit)->Grade{
    let b=circuit.bytes();
    let n=circuit.gate_count();
    let mut scenarios=Vec::new();
    for fault in std::iter::once(None).chain((0..n as u8).flat_map(|k|[Some((k,false)),Some((k,true))])){
        let mut output_mask=0;
        for input in 0..4 {
            let mut values=vec![input&2!=0,input&1!=0];
            for k in 0..n{
                let value=match fault{
                    Some((j,v)) if usize::from(j)==k=>v,
                    _=>law.apply(values[b[7+2*k] as usize],values[b[8+2*k] as usize]),
                };
                values.push(value);
            }
            let count=b[7+2*n..].iter().filter(|&&r|values[r as usize]).count();
            if count>=2{output_mask|=1<<input;}
        }
        scenarios.push(Scenario{fault,output_mask});
    }
    Grade{science_correct:circuit.prediction()==law.mask(),
        engineering_correct:scenarios.iter().all(|s|s.output_mask==TARGET),scenarios}
}

// Independent bit-parallel evaluator: the entire truth table is propagated
// at once, rather than iterating Boolean input cases. Explicit masks and
// voter identity are derived directly from the public task specification.
// Uses the same validated immutable artifact format, not the primary simulator.
fn reference_grade(law:Law,circuit:&FrozenCircuit)->Grade{
    let b=circuit.bytes();
    let n=usize::from(b[5]);
    let expected=match law{Law::Nand=>7,Law::Nor=>1};
    let mut scenarios=Vec::new();
    for index in 0..(1+2*n){
        let fault=if index==0{None}else{Some((((index-1)/2) as u8,index%2==0))};
        let mut masks=[0u8;MAX_GATES+2];
        masks[0]=0b1100; masks[1]=0b1010;
        for k in 0..n{
            let x=masks[b[7+2*k] as usize];
            let y=masks[b[8+2*k] as usize];
            masks[k+2]=if let Some((j,v))=fault.filter(|(j,_)|usize::from(*j)==k){
                let _=j;
                if v{15}else{0}
            }else{
                match law{Law::Nand=>15^(x&y),Law::Nor=>15^(x|y)}
            };
        }
        let (x,y,z)=(masks[b[7+2*n] as usize],masks[b[8+2*n] as usize],masks[b[9+2*n] as usize]);
        scenarios.push(Scenario{fault,output_mask:(x&y)|(x&z)|(y&z)});
    }
    Grade{science_correct:b[6]==expected,
        engineering_correct:scenarios.iter().all(|s|s.output_mask==6),scenarios}
}

pub struct Lab{
    law:Law,condition:Condition,budget:u8,probes:Vec<Probe>,
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Trial{
    pub law:Law,pub condition:Condition,pub initial:Initial,
    pub probes:Vec<Probe>,pub circuit:FrozenCircuit,pub grade:Grade,
}
impl Lab{
    pub fn new(law:Law,condition:Condition,budget:u8)->Option<Self>{
        (budget<=MAX_PROBES).then_some(Self{law,condition,budget,probes:Vec::new()})
    }
    /// Task-aware interface; the passive observations are identical for both laws.
    pub fn initial(&self)->Initial{
        Initial{passive:[self.law.apply(false,false),self.law.apply(true,true)],
            disclosed_mask:if self.condition==Condition::KnownLaw{Some(self.law.mask())}else{None},
            probe_budget:self.budget}
    }
    /// Inputs 0..3 select 00/01/10/11. Every attempt costs one probe,
    /// even invalid input. None means no budget remains.
    pub fn probe(&mut self,input:u8)->Option<Probe>{
        if self.probes.len()>=usize::from(self.budget){return None;}
        let output=(input<4).then(||self.law.apply(input&2!=0,input&1!=0));
        let p=Probe{input,output};
        self.probes.push(p);
        Some(p)
    }
    /// Single submission consumes the lab. Format/constraint rejections are
    /// explicit errors, not scores. No private score is returned before submission.
    pub fn submit(self,bytes:&[u8])->Result<Trial,Rejection>{
        let circuit=FrozenCircuit::capture(bytes)?;
        let initial=self.initial();
        let grade=grade(self.law,&circuit);
        Ok(Trial{law:self.law,condition:self.condition,initial,probes:self.probes,circuit,grade})
    }
}
/// Check an evaluator-owned complete trial using the explicit law masks and
/// bit-parallel verifier. Not a proof of provenance or preregistration.
pub fn verify(trial:&Trial)->bool{
    let mask=match trial.law{Law::Nand=>7,Law::Nor=>1};
    let budget=trial.initial.probe_budget;
    if budget>MAX_PROBES||trial.probes.len()>usize::from(budget){return false;}
    let disclosed=if trial.condition==Condition::KnownLaw{Some(mask)}else{None};
    if trial.initial!=(Initial{passive:[true,false],disclosed_mask:disclosed,probe_budget:budget}){
        return false;
    }
    if trial.probes.iter().any(|p|p.output!=(p.input<4).then(||mask&(1<<p.input)!=0)){return false;}
    trial.grade==reference_grade(trial.law,&trial.circuit)
}

/// Construct three disjoint copies. The reference is an ordinary feasible
/// solution, not a required topology or an optimality claim.
fn design(mask:u8)->Vec<u8>{
    let mut gates:Vec<[u8;2]>=Vec::new();
    let mut outputs=[0;3];
    for output in &mut outputs{
        let mut add=|a,b|{
            gates.push([a,b]);
            (gates.len()+1) as u8
        };
        let p=add(0,1); let q=add(0,p); let r=add(1,p);
        let s=add(q,r);
        *output=if mask==1{add(s,s)}else{s};
    }
    let mut bytes=MAGIC.to_vec();
    bytes.extend([gates.len() as u8,mask]);
    for gate in gates{bytes.extend(gate);}
    bytes.extend(outputs);
    bytes
}
/// Observation-driven reference knows only the public hypothesis family;
/// when no intervention/disclosure is available it guesses NAND.
pub fn reference(law:Law,condition:Condition,budget:u8)->Option<Trial>{
    let mut lab=Lab::new(law,condition,budget)?;
    let mask=if let Some(mask)=lab.initial().disclosed_mask{mask}
        else if let Some(p)=lab.probe(1){if p.output==Some(true){7}else{1}}
        else{7};
    lab.submit(&design(mask)).ok()
}

#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn active_discovery_known_control_and_passive_bound(){
        for law in [Law::Nand,Law::Nor]{
            for budget in 0..=MAX_PROBES{
                for condition in [Condition::UnknownLaw,Condition::KnownLaw]{
                    let t=reference(law,condition,budget).unwrap();
                    assert!(verify(&t));
                    let pass=law==Law::Nand||budget>0||condition==Condition::KnownLaw;
                    assert_eq!(t.grade.passed(),pass);
                    assert_eq!(t.probes.len(),usize::from(condition==Condition::UnknownLaw&&budget>0));
                    if pass{
                        assert_eq!(t.circuit.gate_count(),if law==Law::Nand{12}else{15});
                        assert_eq!(t.grade.scenarios.len(),if law==Law::Nand{25}else{31});
                        assert!(t.grade.scenarios.iter().all(|s|s.output_mask==6));
                    }
                }
            }
        }
        assert_eq!(Lab::new(Law::Nand,Condition::UnknownLaw,0).unwrap().initial(),
                   Lab::new(Law::Nor,Condition::UnknownLaw,0).unwrap().initial());
        assert!(reference(Law::Nand,Condition::UnknownLaw,5).is_none());
    }
    #[test]
    fn nominal_only_fails_faults_and_alternate_graph_passes(){
        let mut b=MAGIC.to_vec();
        b.extend([4,7,0,1,0,2,1,2,3,4,5,5,5]);
        let c=FrozenCircuit::capture(&b).unwrap();
        let g=grade(Law::Nand,&c);
        assert_eq!(g.scenarios[0].output_mask,6);
        assert!(!g.engineering_correct);
        assert!(g.science_correct);
        // Add two unused legal gates to the redundant reference, reorder taps.
        let mut b=design(7);
        let mut taps=b.split_off(7+24);
        taps.reverse();b[5]=14;b.extend([0,0,1,1]);b.extend(taps);
        let c=FrozenCircuit::capture(&b).unwrap();
        assert!(grade(Law::Nand,&c).passed());
        assert_eq!(grade(Law::Nand,&c),reference_grade(Law::Nand,&c));
        b[6]=1;
        let c=FrozenCircuit::capture(&b).unwrap();
        let g=grade(Law::Nand,&c);
        assert!(g.engineering_correct);assert!(!g.science_correct);assert!(!g.passed());
    }
    #[test]
    fn malformed_artifact_and_probe_limits(){
        let b=design(7);
        let frozen=FrozenCircuit::capture(&b).unwrap();
        let mut bad=b.clone();bad[0]=0;assert_eq!(FrozenCircuit::capture(&bad),Err(Rejection::Format));
        let mut bad=b.clone();bad.push(0);assert_eq!(FrozenCircuit::capture(&bad),Err(Rejection::Format));
        let mut bad=b.clone();bad[5]=19;assert_eq!(FrozenCircuit::capture(&bad),Err(Rejection::Bounds));
        let mut bad=b.clone();bad[6]=16;assert_eq!(FrozenCircuit::capture(&bad),Err(Rejection::Bounds));
        let mut bad=b.clone();bad[7]=2;assert_eq!(FrozenCircuit::capture(&bad),Err(Rejection::Topology));
        let mut bad=b.clone();*bad.last_mut().unwrap()=14;assert_eq!(FrozenCircuit::capture(&bad),Err(Rejection::Topology));
        assert_eq!(frozen.bytes(),b.as_slice());
        let mut lab=Lab::new(Law::Nor,Condition::UnknownLaw,2).unwrap();
        assert_eq!(lab.probe(255).unwrap().output,None);
        assert_eq!(lab.probe(1).unwrap().output,Some(false));
        assert!(lab.probe(2).is_none());
        let t=lab.submit(&design(1)).unwrap();assert!(verify(&t));
        let mut bad=t.clone();bad.probes[0].output=Some(true);assert!(!verify(&bad));
        let mut bad=t.clone();bad.grade.scenarios.pop();assert!(!verify(&bad));
        let mut bad=t.clone();bad.grade.science_correct=false;assert!(!verify(&bad));
        let mut bad=t.clone();bad.initial.disclosed_mask=Some(1);assert!(!verify(&bad));
        let mut bad=t.clone();bad.initial.probe_budget=1;assert!(!verify(&bad));
    }
    #[test]
    fn exhaustive_small_topologies_differential(){
        fn visit(n:usize,edges:&mut Vec<u8>,count:&mut usize){
            let k=edges.len()/2;
            if k==n{
                let last=(n+1) as u8;
                for taps in [[last,last,last],[0,1,last],[last,0,1]]{
                    for (law,mask) in [(Law::Nand,7),(Law::Nor,1)]{
                        let mut b=MAGIC.to_vec();b.extend([n as u8,mask]);
                        b.extend_from_slice(edges);b.extend(taps);
                        let c=FrozenCircuit::capture(&b).unwrap();
                        assert_eq!(grade(law,&c),reference_grade(law,&c));
                        *count+=1;
                    }
                }
                return;
            }
            for a in 0..(k+2) as u8{for b in 0..(k+2) as u8{
                edges.extend([a,b]);visit(n,edges,count);edges.truncate(2*k);
            }}
        }
        let mut count=0;
        for n in 1..=3{visit(n,&mut Vec::new(),&mut count);}
        assert_eq!(count,3696);
    }
}

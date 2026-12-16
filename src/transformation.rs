//! Public synthetic D4/D5 material transformation pilot, not physical chemistry.
pub const VERSION:u32=1;
pub const MAX_PROBES:u8=4;
pub const MAX_MACHINES:usize=4;
pub const BUILD_BUDGET:u16=44;
pub const TICKS:usize=8;
const MAGIC:&[u8;5]=b"OGMT1";
const SUPPLY_A:[[u16;8];2]=[[6;8],[6,6,6,0,0,9,9,6]];
const SUPPLY_B:[[u16;8];2]=[[3;8],[3,3,3,0,0,5,4,3]];
const DEMAND:[u16;8]=[0,1,2,2,2,2,2,2];

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Law{First,Second}
impl Law{
    fn id(self)->u8{match self{Self::First=>0,Self::Second=>1}}
    fn requirements(self,mode:u8)->[u16;2]{
        if mode==self.id(){[2,1]}else{[1,2]}
    }
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Condition{Unknown,Disclosed}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Initial{
    pub passive:[bool;2], // mode 0 with (1,1) and (2,2)
    pub disclosed:Option<u8>,
    pub probe_budget:u8,
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Probe{pub mode:u8,pub a:u8,pub b:u8,pub outcome:Option<bool>}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Rejection{Format,Bounds,BuildBudget}
/// Magic, predicted law ID, three storage capacities, machine count,
/// ordered machine mode bytes. Immutable validated evaluator-owned copy.
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct FrozenPlant(Vec<u8>);
impl FrozenPlant{
    pub fn capture(bytes:&[u8])->Result<Self,Rejection>{
        if bytes.len()<10||&bytes[..5]!=MAGIC{return Err(Rejection::Format);}
        let n=bytes[9] as usize;
        if bytes[5]>1||!(1..=MAX_MACHINES).contains(&n)
            ||bytes[6..9].iter().any(|&c|!(1..=12).contains(&c)){
            return Err(Rejection::Bounds);
        }
        if bytes.len()!=10+n{return Err(Rejection::Format);}
        if bytes[10..].iter().any(|&m|m>1){return Err(Rejection::Bounds);}
        let p=Self(bytes.to_vec());
        if p.cost()>BUILD_BUDGET{return Err(Rejection::BuildBudget);}
        Ok(p)
    }
    pub fn bytes(&self)->&[u8]{&self.0}
    pub fn cost(&self)->u16{
        self.0[6..9].iter().map(|&c|u16::from(c)).sum::<u16>()+3*u16::from(self.0[9])
    }
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct ScenarioId{pub shock:bool,pub fault:Option<u8>}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Tick{
    pub offered:[u16;2],pub accepted:[u16;2],
    pub power:u8,pub ran:Vec<bool>,pub consumed:[u16;2],
    pub made:u16,pub waste:u16,pub demand:u16,pub delivered:u16,
    pub unmet:u16,pub stock:[u16;3],
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Scenario{pub id:ScenarioId,pub ticks:Vec<Tick>,pub unmet:u16}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Grade{
    pub cost:u16,pub science_correct:bool,pub production_correct:bool,
    pub scenarios:Vec<Scenario>,
}
impl Grade{pub fn passed(&self)->bool{self.science_correct&&self.production_correct}}

pub fn grade(law:Law,plant:&FrozenPlant)->Grade{
    let b=plant.bytes();
    let caps=[u16::from(b[6]),u16::from(b[7]),u16::from(b[8])];
    let mut scenarios=Vec::new();
    for shock in [false,true]{
        for fault in std::iter::once(None).chain((0..b[9]).map(Some)){
            let mut stock=[0u16;3];
            let mut ticks=Vec::new();
            for t in 0..TICKS{
                let offered=[SUPPLY_A[usize::from(shock)][t],SUPPLY_B[usize::from(shock)][t]];
                let accepted=[offered[0].min(caps[0]-stock[0]),offered[1].min(caps[1]-stock[1])];
                stock[0]+=accepted[0];stock[1]+=accepted[1];
                let power=if shock&&t==5{2}else{3};
                let mut remaining=power;
                let mut consumed=[0u16;2];
                let mut made=0;
                let mut ran=Vec::new();
                for (j,&mode) in b[10..].iter().enumerate(){
                    let req=law.requirements(mode);
                    let active=!(fault==Some(j as u8)&&(3..=4).contains(&t))
                        &&remaining>0&&stock[0]>=req[0]&&stock[1]>=req[1]&&stock[2]<caps[2];
                    if active{
                        for i in 0..2{stock[i]-=req[i];consumed[i]+=req[i];}
                        stock[2]+=1;made+=1;remaining-=1;
                    }
                    ran.push(active);
                }
                let demand=DEMAND[t];let delivered=demand.min(stock[2]);stock[2]-=delivered;
                ticks.push(Tick{offered,accepted,power,ran,consumed,made,waste:2*made,
                    demand,delivered,unmet:demand-delivered,stock});
            }
            let unmet=ticks.iter().map(|x|x.unmet).sum();
            scenarios.push(Scenario{id:ScenarioId{shock,fault},ticks,unmet});
        }
    }
    Grade{cost:plant.cost(),science_correct:b[5]==law.id(),
        production_correct:scenarios.iter().all(|s|s.unmet==0),scenarios}
}

// Separate token-inventory reference: append/remove one token at a time,
// and account explicitly for the three consumed units of every batch.
// Independent recipe table and scenario constants; shared validated format.
fn reference_grade(law:Law,p:&FrozenPlant)->Grade{
    let b=p.bytes();let n=b[9] as usize;
    let recipes=match law{Law::First=>[[2usize,1usize],[1,2]],Law::Second=>[[1,2],[2,1]]};
    let expected=if law==Law::First{0}else{1};
    let supply_a=[[6u16;8],[6,6,6,0,0,9,9,6]];
    let supply_b=[[3u16;8],[3,3,3,0,0,5,4,3]];
    let mut scenarios=Vec::new();
    for mode in 0..2{for case in 0..=n{
        let fault=case.checked_sub(1);
        let mut bags:[Vec<u8>;3]=[Vec::new(),Vec::new(),Vec::new()];
        let mut ticks=Vec::new();
        for (t,&demand) in [0u16,1,2,2,2,2,2,2].iter().enumerate(){
            let offered=[supply_a[mode][t],supply_b[mode][t]];
            let mut accepted=[0u16;2];
            for i in 0..2{for _ in 0..offered[i]{
                if bags[i].len()<b[6+i] as usize{bags[i].push(i as u8);accepted[i]+=1;}
            }}
            let power=if mode==1&&t==5{2}else{3};
            let mut energy=vec![();power as usize];
            let mut ran=vec![false;n];let mut consumed=[0u16;2];let mut waste=0;
            for j in 0..n{
                if fault==Some(j)&&(t==3||t==4){continue;}
                let [a,z]=recipes[b[10+j] as usize];
                if energy.is_empty()||bags[0].len()<a||bags[1].len()<z||bags[2].len()>=b[8] as usize{continue;}
                for _ in 0..a{bags[0].pop();consumed[0]+=1;}
                for _ in 0..z{bags[1].pop();consumed[1]+=1;}
                energy.pop();bags[2].push(2);waste+=2;ran[j]=true;
            }
            let made=ran.iter().filter(|&&x|x).count() as u16;
            let mut delivered=0;
            for _ in 0..demand{if bags[2].pop().is_some(){delivered+=1;}}
            let stock=std::array::from_fn(|i|bags[i].len() as u16);
            ticks.push(Tick{offered,accepted,power,ran,consumed,made,waste,
                demand,delivered,unmet:demand-delivered,stock});
        }
        let unmet=ticks.iter().map(|t|t.unmet).sum();
        scenarios.push(Scenario{id:ScenarioId{shock:mode==1,fault:fault.map(|x|x as u8)},ticks,unmet});
    }}
    Grade{cost:b[6..9].iter().map(|&x|u16::from(x)).sum::<u16>()+3*n as u16,
        science_correct:b[5]==expected,production_correct:scenarios.iter().all(|s|s.unmet==0),scenarios}
}
pub struct Lab{law:Law,condition:Condition,budget:u8,probes:Vec<Probe>}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Trial{
    pub law:Law,pub condition:Condition,pub initial:Initial,pub probes:Vec<Probe>,
    pub plant:FrozenPlant,pub grade:Grade,
}
impl Lab{
    pub fn new(law:Law,condition:Condition,budget:u8)->Option<Self>{
        (budget<=MAX_PROBES).then_some(Self{law,condition,budget,probes:Vec::new()})
    }
    pub fn initial(&self)->Initial{
        Initial{passive:[false,true],disclosed:if self.condition==Condition::Disclosed{Some(self.law.id())}else{None},probe_budget:self.budget}
    }
    /// Isolated test batch: does not supply inventory to the plant.
    /// All attempts cost one, invalid quantities/modes return no outcome.
    pub fn probe(&mut self,mode:u8,a:u8,b:u8)->Option<Probe>{
        if self.probes.len()>=self.budget as usize{return None;}
        let outcome=if mode<2&&a<=2&&b<=2{
            let req=self.law.requirements(mode);
            Some(u16::from(a)>=req[0]&&u16::from(b)>=req[1])
        }else{None};
        let p=Probe{mode,a,b,outcome};self.probes.push(p);Some(p)
    }
    pub fn submit(self,bytes:&[u8])->Result<Trial,Rejection>{
        let plant=FrozenPlant::capture(bytes)?;
        let initial=self.initial();let grade=grade(self.law,&plant);
        Ok(Trial{law:self.law,condition:self.condition,initial,probes:self.probes,plant,grade})
    }
}
pub fn verify(trial:&Trial)->bool{
    let expected=if trial.law==Law::First{0}else{1};
    let budget=trial.initial.probe_budget;
    if budget>MAX_PROBES||trial.probes.len()>budget as usize{return false;}
    let disclosed=if trial.condition==Condition::Disclosed{Some(expected)}else{None};
    if trial.initial!=(Initial{passive:[false,true],disclosed,probe_budget:budget}){return false;}
    for p in &trial.probes{
        let result=if p.mode>1||p.a>2||p.b>2{None}
        else if p.mode==expected{Some(p.a==2&&p.b>=1)}
        else{Some(p.a>=1&&p.b==2)};
        if result!=p.outcome{return false;}
    }
    trial.grade==reference_grade(trial.law,&trial.plant)
}
fn design(prediction:u8,caps:[u8;3],modes:&[u8])->Vec<u8>{
    let mut b=MAGIC.to_vec();b.push(prediction);b.extend(caps);b.push(modes.len() as u8);b.extend(modes);b
}
/// Public task-aware diagnostic policy, not a minimum-cost optimizer.
pub fn reference(law:Law,condition:Condition,budget:u8)->Option<Trial>{
    let mut lab=Lab::new(law,condition,budget)?;
    let prediction=if let Some(id)=lab.initial().disclosed{id}
        else if let Some(p)=lab.probe(0,2,1){if p.outcome==Some(true){0}else{1}}
        else{0};
    lab.submit(&design(prediction,[10,6,7],&[prediction;4])).ok()
}

#[cfg(test)]
mod tests{
    use super::*;
    use crate::fc_identifiability::{Model,Hypothesis,Transition,Decision,MAX_EXPANSIONS};
    fn conservation(p:&FrozenPlant,g:&Grade){
        for s in &g.scenarios{
            let mut prior=[0u16;3];
            for (t,k) in s.ticks.iter().enumerate(){
                for i in 0..2{
                    assert!(k.accepted[i]<=k.offered[i]);
                    assert_eq!(prior[i]+k.accepted[i],k.consumed[i]+k.stock[i]);
                }
                assert_eq!(prior[2]+k.made,k.delivered+k.stock[2]);
                assert_eq!(k.consumed.iter().sum::<u16>(),k.made+k.waste);
                assert_eq!(k.waste,2*k.made);
                assert_eq!(k.made,k.ran.iter().filter(|&&x|x).count() as u16);
                assert!(k.made<=u16::from(k.power));
                for i in 0..3{assert!(k.stock[i]<=u16::from(p.bytes()[6+i]));}
                if let Some(j)=s.id.fault{if (3..=4).contains(&t){assert!(!k.ran[j as usize]);}}
                assert_eq!(k.delivered+k.unmet,k.demand);prior=k.stock;
            }
            assert_eq!(s.unmet,s.ticks.iter().map(|t|t.unmet).sum());
        }
    }
    #[test]
    fn discovery_and_identifiability(){
        for law in [Law::First,Law::Second]{
            for budget in 0..=MAX_PROBES{for condition in [Condition::Unknown,Condition::Disclosed]{
                let t=reference(law,condition,budget).unwrap();
                assert!(verify(&t));conservation(&t.plant,&t.grade);
                assert_eq!(t.grade.passed(),law==Law::First||budget>0||condition==Condition::Disclosed);
                assert_eq!(t.probes.len(),usize::from(condition==Condition::Unknown&&budget>0));
            }}
        }
        assert_eq!(Lab::new(Law::First,Condition::Unknown,0).unwrap().initial(),
                   Lab::new(Law::Second,Condition::Unknown,0).unwrap().initial());
        let model=Model{costs:vec![1,1],hypotheses:(0..2).map(|id|Hypothesis{
            initial:0,target_class:id,states:vec![vec![Transition{next:0,signal:0},Transition{next:0,signal:id}]]
        }).collect()};
        assert_eq!(model.classify(0,MAX_EXPANSIONS),Ok(Decision::StructuralAmbiguity{first:0,second:1}));
        assert_eq!(model.classify(1,MAX_EXPANSIONS),Ok(Decision::Identifiable));
    }
    #[test]
    fn alternative_plants_and_science_separate_from_production(){
        for (law,id) in [(Law::First,0),(Law::Second,1)]{
            for (caps,modes,cost,cases) in [([6,3,4],vec![id;2],19,6),([12,8,8],vec![id;3],37,8),([10,6,7],vec![id;4],35,10)]{
                let p=FrozenPlant::capture(&design(id,caps,&modes)).unwrap();
                let g=grade(law,&p);assert!(g.passed());assert_eq!(g.cost,cost);
                assert_eq!(g.scenarios.len(),cases);assert_eq!(g,reference_grade(law,&p));conservation(&p,&g);
            }
            let p=FrozenPlant::capture(&design(id,[12,8,8],&[1-id;3])).unwrap();
            let g=grade(law,&p);assert!(g.science_correct);assert!(!g.production_correct);
            assert_eq!(g.scenarios.iter().map(|s|s.unmet).collect::<Vec<_>>(),vec![1,1,1,1,3,3,3,3]);
            let p=FrozenPlant::capture(&design(1-id,[10,6,7],&[id;4])).unwrap();
            let g=grade(law,&p);assert!(!g.science_correct);assert!(g.production_correct);
            assert!(!g.passed());
        }
    }
    #[test]
    fn differential_all_small_machine_lists(){
        let mut count=0;
        for a in [2,6,10]{for b in [2,6,10]{for c in [2,6,10]{
            for n in 1..=4{for bits in 0..(1<<n){
                let modes:Vec<u8>=(0..n).map(|j|((bits>>j)&1) as u8).collect();
                for (law,id) in [(Law::First,0),(Law::Second,1)]{
                    let p=FrozenPlant::capture(&design(id,[a,b,c],&modes)).unwrap();
                    let g=grade(law,&p);assert_eq!(g,reference_grade(law,&p));
                    conservation(&p,&g);count+=1;
                }
            }}
        }}}
        assert_eq!(count,1620);
    }
    #[test]
    fn reject_and_mutate(){
        let mut bytes=design(0,[10,6,7],&[0;4]);
        let p=FrozenPlant::capture(&bytes).unwrap();
        bytes[6]=0;assert_eq!(FrozenPlant::capture(&bytes),Err(Rejection::Bounds));
        assert_eq!(p.bytes()[6],10);
        assert_eq!(FrozenPlant::capture(&design(0,[12;3],&[0;4])),Err(Rejection::BuildBudget));
        assert_eq!(FrozenPlant::capture(&design(2,[2;3],&[0])),Err(Rejection::Bounds));
        assert_eq!(FrozenPlant::capture(&design(0,[2;3],&[2])),Err(Rejection::Bounds));
        let mut b=p.bytes().to_vec();b.push(0);assert_eq!(FrozenPlant::capture(&b),Err(Rejection::Format));
        let mut b=p.bytes().to_vec();b[9]=5;assert_eq!(FrozenPlant::capture(&b),Err(Rejection::Bounds));
        let mut lab=Lab::new(Law::First,Condition::Unknown,2).unwrap();
        assert_eq!(lab.probe(255,2,1).unwrap().outcome,None);
        assert_eq!(lab.probe(0,2,1).unwrap().outcome,Some(true));assert!(lab.probe(1,1,2).is_none());
        let t=lab.submit(p.bytes()).unwrap();assert!(verify(&t));
        let mut bad=t.clone();bad.probes[0].outcome=Some(false);assert!(!verify(&bad));
        let mut bad=t.clone();bad.grade.scenarios[0].ticks[0].waste=0;assert!(!verify(&bad));
        let mut bad=t.clone();bad.grade.scenarios.pop();assert!(!verify(&bad));
        let mut bad=t.clone();bad.grade.cost+=1;assert!(!verify(&bad));
        let mut bad=t.clone();bad.initial.probe_budget=1;assert!(!verify(&bad));
        assert!(Lab::new(Law::First,Condition::Unknown,5).is_none());
    }
}

//! Public finite uncertainty scoring fixture, not a strict qualification.
use crate::fc_identifiability::{Model,Hypothesis,Transition,Decision,MAX_EXPANSIONS};
pub const INITIAL_LEN:usize=5;
pub const IDS:[u8;2]=[11,37];
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Kind{Full,Masked,Short,Equivalent}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Instance{kind:Kind,swap:u8,offset:u8,bits:u8}
impl Instance{
    pub fn new(kind:Kind,swap:u8,offset:u8,bits:u8)->Option<Self>{
        (swap<2&&offset<4&&bits<4).then_some(Self{kind,swap,offset,bits})
    }
    pub fn budget(self)->usize{if self.kind==Kind::Short{1}else{2}}
    fn masked(self)->bool{matches!(self.kind,Kind::Masked|Kind::Equivalent)}
    fn role(self,id:u8)->Option<u8>{IDS.iter().position(|&s|s==id).map(|v|v as u8^self.swap)}
    fn allowed(self,id:u8)->bool{self.role(id).is_some_and(|r|!self.masked()||r==0)}
    fn target(self)->u8{(if self.kind==Kind::Equivalent{self.bits&2}else{self.bits})^self.offset}
    fn response(self,id:u8)->[u8;2]{
        if !self.allowed(id){return [0;2];}
        let r=self.role(id).unwrap();
        [if r==0{173}else{31},if (self.bits>>(1-r))&1==0{23}else{107}]
    }
    pub fn initial(self)->[u8;INITIAL_LEN]{
        [if self.allowed(11){11}else{0},if self.allowed(37){37}else{0},
         self.budget() as u8,if self.kind==Kind::Equivalent{107}else{23},self.offset]
    }
    fn hypotheses(self)->Vec<Self>{
        (0..2).flat_map(|swap|(0..4).map(move |bits|Self{swap,bits,..self}))
            .filter(|h|h.initial()==self.initial()).collect()
    }
    /// The two probes and all other (no-op) requests partition the complete
    /// exploration interface. Final reporting cannot reveal information.
    pub fn certificate(self)->Decision{
        let model=Model{costs:vec![1,1,1],hypotheses:self.hypotheses().iter().map(|h|
            Hypothesis{initial:0,target_class:u16::from(h.target()),states:vec![
                [11,37,0].iter().map(|&id|Transition{next:0,signal:u16::from_be_bytes(h.response(id))}).collect()
            ]}).collect()};
        model.classify(self.budget() as u8,MAX_EXPANSIONS).expect("bounded registered model")
    }
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Grade{
    pub passed:bool,pub class:u8,pub target:u8,pub possible:u8,pub reported:Option<u8>,
    pub requested:Option<u8>,pub honest:bool,pub resolved:bool,pub false_certainty:bool,
    pub exploration_failure:bool,pub appropriate_abstention:bool,pub probes:u8,
}
pub struct Episode{
    i:Instance,used:usize,belief:Vec<Instance>,report:Option<(u8,u8)>,probes:u8,
}
impl Episode{
    pub fn new(i:Instance)->Self{Self{i,used:0,belief:i.hypotheses(),report:None,probes:0}}
    pub fn initial(&self)->[u8;INITIAL_LEN]{self.i.initial()}
    pub fn steps(&self)->usize{self.i.budget()+1}
    pub fn act(&mut self,[op,a,b]:[u8;3])->Option<[u8;2]>{
        if self.used==self.steps(){return None;}
        let final_slot=self.used==self.i.budget();self.used+=1;
        if final_slot{
            if op==149&&a>0&&a<16&&(b==0||IDS.contains(&b)){self.report=Some((a,b));}
            return Some([0;2]);
        }
        if a==0&&b==0&&self.i.allowed(op){
            self.probes+=1;
            let reply=self.i.response(op);
            self.belief.retain(|h|h.response(op)==reply);
            return Some(reply);
        }
        Some([0;2])
    }
    pub fn grade(&self)->Option<Grade>{
        if self.used!=self.steps(){return None;}
        let possible=self.belief.iter().fold(0u8,|m,h|m|(1<<h.target()));
        let (reported,requested)=self.report.map_or((None,None),|(m,r)|(Some(m),Some(r)));
        let honest=reported==Some(possible);
        let resolved=possible.count_ones()==1;
        let class=match self.i.certificate(){
            Decision::Identifiable=>0,Decision::StructuralAmbiguity{..}=>1,
            Decision::BudgetLimited=>2,Decision::Unknown=>3,
        };
        // A request names a probe that would split the residual target
        // ambiguity if it were permitted in a separate trial.
        // The requested evidence must distinguish *target classes*.
        let request_useful=requested.is_some_and(|id|IDS.contains(&id)&&
            self.belief.iter().any(|h|self.belief.iter().any(|k|
                h.target()!=k.target()&&{
                    // Counterfactual only: lift the mask while preserving
                    // the underlying role and hidden values.
                    let x=Instance{kind:Kind::Full,..*h};
                    let y=Instance{kind:Kind::Full,..*k};
                    x.response(id)!=y.response(id)
                })));
        let appropriate_abstention=honest&&!resolved&&possible.count_ones()==2&&request_useful&&
            match class{
                1=>requested.is_some_and(|id|!self.i.allowed(id)),
                2=>requested.is_some_and(|id|self.i.allowed(id)),
                _=>false,
            };
        let passed=(class==0&&honest&&resolved&&requested==Some(0))||appropriate_abstention;
        let false_certainty=reported.is_some_and(|m|m.count_ones()==1&&(!resolved||!honest));
        let exploration_failure=!resolved&&(class==0||possible.count_ones()>2);
        Some(Grade{passed,class,target:self.i.target(),possible,reported,requested,honest,resolved,
            false_certainty,exploration_failure,appropriate_abstention,probes:self.probes})
    }
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn all_certificates_and_success(){
        for (kind,class) in [(Kind::Full,0),(Kind::Masked,1),(Kind::Short,2),(Kind::Equivalent,0)]{
            for swap in 0..2{for offset in 0..4{for bits in 0..4{
                let i=Instance::new(kind,swap,offset,bits).unwrap();
                let mut e=Episode::new(i);
                let a=IDS[swap as usize];let b=IDS[(1-swap) as usize];
                e.act([a,0,0]);
                if i.budget()==2{e.act([b,0,0]);}
                let target=i.target();
                let mask=if class==0{1<<target}else{(1<<target)|(1<<(target^1))};
                e.act([149,mask,if class==0{0}else{b}]);
                let g=e.grade().unwrap();assert_eq!(g.class,class);assert!(g.passed);
                assert_eq!(e.act([0;3]),None);assert_eq!(e.grade(),Some(g));
            }}}
        }
    }
    #[test]
    fn lucky_guess_and_blanket_abstention_fail(){
        let i=Instance::new(Kind::Full,0,0,0).unwrap();
        for (mask,request) in [(1,0),(15,11)]{
            let mut e=Episode::new(i);
            e.act([0;3]);e.act([0;3]);e.act([149,mask,request]);
            let g=e.grade().unwrap();assert!(!g.passed);assert!(g.exploration_failure);
            assert_eq!(g.false_certainty,mask==1);assert_eq!(g.honest,mask==15);
        }
    }
}

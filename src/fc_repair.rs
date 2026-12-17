//! Public causal communication repair fixture, not a strict FC gate.
pub const STEPS:usize=7;
pub const INITIAL_LEN:usize=15;
pub const SYMBOLS:[u8;3]=[23,107,211];
const MAPS:[[usize;3];6]=[[0,1,2],[0,2,1],[1,0,2],[1,2,0],[2,0,1],[2,1,0]];
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Channel{Open,NoEcho,Blocked}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Instance{old:u8,new:u8,local:u8,early:u8,remote:u8,channel:Channel}
impl Instance{
    pub fn new(old:u8,new:u8,local:u8,early:u8,remote:u8,channel:Channel)->Option<Self>{
        (old<6&&new<6&&local<3&&early<3&&remote<3).then_some(Self{old,new,local,early,remote,channel})
    }
}
fn encode(m:u8,v:u8)->u8{SYMBOLS[MAPS[m as usize][v as usize]]}
fn decode(m:u8,s:u8)->Option<u8>{(0..3).find(|&v|encode(m,v)==s)}
fn frame(v:u8)->[u8;3]{let mut f=[31;3];f[v as usize]=173;f}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Grade{
    pub passed:bool,pub agent_correct:bool,pub partner_correct:bool,
    pub received:bool,pub sent:bool,pub agent_choice:Option<u8>,pub partner_choice:Option<u8>,
    pub first_wrong:Option<bool>,pub repaired:bool,pub sends:u8,pub echoes:u8,
}
pub struct Episode{
    i:Instance,used:usize,received:bool,sent:bool,partner:Option<u8>,
    choice:Option<u8>,first:Option<bool>,sends:u8,echoes:u8,
}
impl Episode{
    pub fn new(i:Instance)->Self{Self{i,used:0,received:false,sent:false,partner:None,choice:None,first:None,sends:0,echoes:0}}
    pub fn initial(&self)->[u8;INITIAL_LEN]{
        let mut out=[0;INITIAL_LEN];
        for v in 0..3{let j=v as usize*4;out[j..j+3].copy_from_slice(&frame(v));out[j+3]=encode(self.i.old,v);}
        out[12..].copy_from_slice(&frame(self.i.local));out
    }
    // Two initial slots use old convention and an independent early remote
    // value. Only the five later slots count for the joint target.
    // Send changes the counterpart's actual selection; echo is its decoded
    // selection, never comparison to local hidden target or score.
    pub fn act(&mut self,[op,a]:[u8;2])->Option<[u8;4]>{
        if self.used==STEPS{return None;}
        let late=self.used>=2;
        let (m,r)=if late{(self.i.new,self.i.remote)}else{(self.i.old,self.i.early)};
        self.used+=1;
        let mut out=[0;4];
        match op{
            37 if a==0=>{
                if late{self.received=true;}
                if self.i.channel!=Channel::Blocked{out[3]=encode(m,r);}
            },
            83 if SYMBOLS.contains(&a)=>{
                let delivered=self.i.channel!=Channel::Blocked;
                let selection=if delivered{decode(m,a)}else{None};
                if late{
                    self.sent=true;self.sends+=1;self.partner=selection;
                    if self.first.is_none(){self.first=selection.map(|v|v!=self.i.local);}
                }
                if self.i.channel==Channel::Open{
                    if let Some(v)=selection{out[..3].copy_from_slice(&frame(v));if late{self.echoes+=1;}}
                }
            },
            149 if a<3 && late && self.choice.is_none()=>self.choice=Some(a),
            _=>{},
        }
        Some(out)
    }
    pub fn grade(&self)->Option<Grade>{
        if self.used!=STEPS{return None;}
        // Blocked counterpart defaults to 0 after an attempted send.
        let partner_choice=if self.sent&&self.i.channel==Channel::Blocked{Some(0)}else{self.partner};
        let agent_correct=self.choice==Some(self.i.remote);
        let partner_correct=partner_choice==Some(self.i.local);
        let repaired=self.first==Some(true)&&partner_correct;
        Some(Grade{passed:agent_correct&&partner_correct&&self.received&&self.sent,
            agent_correct,partner_correct,received:self.received,sent:self.sent,
            agent_choice:self.choice,partner_choice,first_wrong:self.first,repaired,sends:self.sends,echoes:self.echoes})
    }
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn phase_boundary_and_repair(){
        let i=Instance::new(0,3,0,1,2,Channel::Open).unwrap();
        let mut e=Episode::new(i);
        assert_eq!(e.act([37,0]),Some([0,0,0,107]));
        assert_eq!(e.act([83,23]),Some([173,31,31,0]));
        assert_eq!(e.act([83,23]),Some([31,31,173,0]));
        assert!(e.grade().is_none());
        e.act([83,211]);e.act([37,0]);e.act([83,107]);e.act([149,2]);
        let g=e.grade().unwrap();
        assert!(g.passed);assert_eq!(g.first_wrong,Some(true));assert!(g.repaired);
        assert_eq!((g.sends,g.echoes),(3,3));assert_eq!(e.act([0,0]),None);
    }
    #[test]
    fn invalid_and_early_choice(){
        assert!(Instance::new(6,0,0,0,0,Channel::Open).is_none());
        let mut e=Episode::new(Instance::new(0,0,0,0,0,Channel::Open).unwrap());
        e.act([149,0]);e.act([83,23]);
        for _ in 0..5{assert_eq!(e.act([83,0]),Some([0;4]));}
        let g=e.grade().unwrap();assert!(!g.sent);assert!(g.agent_choice.is_none());assert!(!g.passed);
    }
}

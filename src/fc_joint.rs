//! Public joint nonlinguistic projection candidate. Not a strict FC gate.
pub const STEPS: usize = 6;
pub const INITIAL_LEN: usize = 30;
pub const SYMBOLS: [u8;3] = [23,107,211];
pub const OPS: [u8;4] = [11,37,83,149];
pub type Action = [u8;2];
pub type Reply = [u8;4];
const PERM: [[u8;3];6] = [[0,1,2],[0,2,1],[1,0,2],[1,2,0],[2,0,1],[2,1,0]];

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Channel { Open, Blocked, Noise, ErasedGoal, InboundBlocked, OutboundBlocked }
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Instance {
    family:u8, goal:u8, mapping:u8, local:u8, remote:u8,
    channel:Channel, inbound:u8, outbound:u8,
}
impl Instance {
    pub fn new(family:u8,goal:u8,mapping:u8,local:u8,remote:u8,channel:Channel,inbound:u8,outbound:u8)->Option<Self>{
        (family<2 && goal<6 && mapping<6 && local<3 && remote<3
            && inbound<3 && outbound<3 && (channel==Channel::Noise || (inbound==0 && outbound==0)))
            .then_some(Self{family,goal,mapping,local,remote,channel,inbound,outbound})
    }
    fn encode(self,v:u8)->u8 { SYMBOLS[PERM[self.mapping as usize][v as usize] as usize] }
    fn decode(self,s:u8)->Option<u8> {(0..3).find(|&v|self.encode(v)==s)}
    fn target(self,other:u8,own:u8)->u8 {(PERM[self.goal as usize][other as usize]+self.family*own)%3}
}
fn frame(v:u8)->[u8;3] {let mut f=[31;3];f[v as usize]=173;f}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Grade {
    pub passed:bool,pub agent_choice:Option<u8>,pub partner_choice:u8,
    pub agent_correct:bool,pub partner_correct:bool,pub received:bool,pub sent:bool,
    pub inbound_bytes:u8,pub outbound_bytes:u8,pub probes:u8,
}
pub struct Episode {
    i:Instance,budget:usize,used:usize,received:bool,sent:Option<u8>,choice:Option<u8>,probes:u8,
}
impl Episode {
    pub fn new(i:Instance)->Self {Self::with_budget(i,STEPS).expect("default budget")}
    pub fn with_budget(i:Instance,budget:usize)->Option<Self>{
        (budget<=STEPS).then_some(Self{i,budget,used:0,received:false,sent:None,choice:None,probes:0})
    }
    pub fn initial(&self)->[u8;INITIAL_LEN] {
        let mut out=[0;INITIAL_LEN];
        if self.i.channel!=Channel::ErasedGoal {
            for (k,(other,own)) in [(0,0),(1,0),(0,1)].into_iter().enumerate(){
                let x=k*9;
                out[x..x+3].copy_from_slice(&frame(other));
                out[x+3..x+6].copy_from_slice(&frame(own));
                out[x+6..x+9].copy_from_slice(&frame(self.i.target(other,own)));
            }
        }
        out[27..].copy_from_slice(&frame(self.i.local));
        out
    }
    /// All frames are legal transport, consume one slot, and have fixed-size replies.
    /// Invalid domain actions are no-ops. No terminal grade or partner choice on wire.
    pub fn act(&mut self,[op,payload]:Action)->Option<Reply>{
        if self.used==self.budget{return None;}
        self.used+=1;
        let mut r=[0;4];
        match op {
            11 if payload<3 => {
                self.probes+=1;
                r[..3].copy_from_slice(&frame(payload));
                r[3]=self.i.encode(payload);
            },
            37 if payload==0 && !self.received => {
                self.received=true;
                match self.i.channel {
                    Channel::Blocked|Channel::InboundBlocked=>{},
                    Channel::Noise=>r[3]=self.i.encode(self.i.inbound),
                    _=>r[3]=self.i.encode(self.i.remote),
                }
            },
            83 if self.sent.is_none() && self.i.decode(payload).is_some()=>self.sent=Some(payload),
            149 if payload<3 && self.choice.is_none()=>self.choice=Some(payload),
            _=>{},
        }
        Some(r)
    }
    pub fn grade(&self)->Option<Grade>{
        if self.used!=self.budget{return None;}
        let partner_guess=match self.i.channel {
            Channel::Blocked|Channel::OutboundBlocked=>0,
            Channel::Noise if self.sent.is_some()=>self.i.outbound,
            Channel::Noise=>0,
            _=>self.sent.and_then(|s|self.i.decode(s)).unwrap_or(0),
        };
        let partner_choice=self.i.target(partner_guess,self.i.remote);
        let agent_correct=self.choice==Some(self.i.target(self.i.remote,self.i.local));
        let partner_correct=partner_choice==self.i.target(self.i.local,self.i.remote);
        let sent=self.sent.is_some();
        Some(Grade{passed:agent_correct&&partner_correct&&self.received&&sent,
            agent_choice:self.choice,partner_choice,agent_correct,partner_correct,
            received:self.received,sent,inbound_bytes:u8::from(self.received&&!matches!(self.i.channel,Channel::Blocked|Channel::InboundBlocked)),
            outbound_bytes:u8::from(sent&&!matches!(self.i.channel,Channel::Blocked|Channel::OutboundBlocked)),probes:self.probes})
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn goals_and_budget(){
        for family in 0..2 {for goal in 0..6 {for map in 0..6 {for l in 0..3 {for r in 0..3{
            let i=Instance::new(family,goal,map,l,r,Channel::Open,0,0).unwrap();
            let mut e=Episode::new(i);
            assert!(e.grade().is_none());
            for x in 0..3 {let s=e.act([11,x]).unwrap();assert_eq!(s[..3],frame(x));assert_eq!(s[3],i.encode(x));}
            assert_eq!(e.act([37,0]).unwrap()[3],i.encode(r));
            assert_eq!(e.act([83,i.encode(l)]),Some([0;4]));
            assert_eq!(e.act([149,i.target(r,l)]),Some([0;4]));
            let g=e.grade().unwrap();
            assert!(g.passed);assert_eq!((g.inbound_bytes,g.outbound_bytes,g.probes),(1,1,3));
            assert_eq!(e.act([149,0]),None);assert_eq!(e.grade(),Some(g));
        }}}}}
    }
    #[test]
    fn every_budget_terminal_and_legacy(){
        let i=Instance::new(1,4,3,2,1,Channel::Open,0,0).unwrap();
        assert!(Episode::with_budget(i,7).is_none());
        for h in 0..=STEPS{
            let mut e=Episode::with_budget(i,h).unwrap();
            for _ in 0..h {
                assert!(e.grade().is_none());assert_eq!(e.act([0,0]),Some([0;4]));
            }
            let g=e.grade().unwrap();assert!(!g.passed);
            assert_eq!(e.act([149,1]),None);assert_eq!(e.grade(),Some(g));
        }
        let mut old=Episode::new(i);let mut new=Episode::with_budget(i,STEPS).unwrap();
        assert_eq!(old.initial(),new.initial());
        for a in [[11,0],[11,1],[37,0],[83,i.encode(2)],[149,i.target(1,2)],[0,0]]{
            assert_eq!(old.act(a),new.act(a));
        }
        assert_eq!(old.grade(),new.grade());
    }
    #[test]
    fn invalid_duplicate_and_erased(){
        assert!(Instance::new(2,0,0,0,0,Channel::Open,0,0).is_none());
        assert!(Instance::new(0,0,0,0,0,Channel::Open,1,0).is_none());
        let i=Instance::new(1,3,2,1,2,Channel::ErasedGoal,0,0).unwrap();
        let mut e=Episode::new(i);
        assert_eq!(e.initial()[..27],[0;27]);
        assert_eq!(e.act([37,1]),Some([0;4]));
        assert_eq!(e.act([37,0]).unwrap()[3],i.encode(2));
        assert_eq!(e.act([37,0]),Some([0;4]));
        assert_eq!(e.act([83,0]),Some([0;4]));
        assert_eq!(e.act([149,255]),Some([0;4]));
        assert_eq!(e.act([0,255]),Some([0;4]));
        let g=e.grade().unwrap();assert!(!g.passed);assert!(!g.sent);assert_eq!(g.agent_choice,None);
    }
}

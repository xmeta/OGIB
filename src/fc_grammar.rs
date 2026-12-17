//! Public compositional FC diagnostic; not an accepted strict FC gate.
pub const STEPS: usize = 6;
pub const INITIAL_LEN: usize = 28;
pub const SYMBOLS: [u8;3] = [23,107,211];
const MAPS: [[usize;3];6] = [[0,1,2],[0,2,1],[1,0,2],[1,2,0],[2,0,1],[2,1,0]];

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Channel { Open, Blocked, Noise, ErasedGoal }
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Instance {
    grammar:u8, relation:u8, map:u8, local:u8, remote:u8,
    channel:Channel, inbound:u8, outbound:u8,
}
impl Instance {
    pub fn new(grammar:u8,relation:u8,map:u8,local:u8,remote:u8,channel:Channel,inbound:u8,outbound:u8)->Option<Self>{
        (grammar<2 && relation<2 && map<6 && local<4 && remote<4 && inbound<4 && outbound<4
            && (channel==Channel::Noise || (inbound==0 && outbound==0)))
            .then_some(Self{grammar,relation,map,local,remote,channel,inbound,outbound})
    }
    fn encode(self,v:u8)->[u8;2]{
        let x=(v/2) as usize;
        let y=v%2;
        let second=if self.grammar==0 || x==0 {if y==0 {0}else{2}}
            else if y==0 {1}else{0};
        let p=MAPS[self.map as usize];
        [SYMBOLS[p[x]],SYMBOLS[p[second]]]
    }
    fn decode(self,s:[u8;2])->Option<u8>{(0..4).find(|&v|self.encode(v)==s)}
    fn target(self,x:u8,y:u8)->u8{if self.relation==0{x^y}else{(x+y)%4}}
}
fn frame(v:u8)->[u8;4]{let mut f=[31;4];f[v as usize]=173;f}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Grade{
    pub passed:bool,pub agent_correct:bool,pub partner_correct:bool,pub composition_correct:bool,
    pub received:bool,pub sent:bool,pub agent_choice:Option<u8>,pub partner_choice:u8,
    pub probes:u8,pub inbound_bytes:u8,pub outbound_bytes:u8,
}
pub struct Episode{
    i:Instance,used:usize,received:bool,sent:Option<[u8;2]>,
    commit:Option<(u8,[u8;2])>,probes:u8,
}
impl Episode{
    pub fn new(i:Instance)->Self{Self{i,used:0,received:false,sent:None,commit:None,probes:0}}
    pub fn initial(&self)->[u8;INITIAL_LEN]{
        let mut out=[0;INITIAL_LEN];
        if self.i.channel!=Channel::ErasedGoal{
            for (k,(x,y)) in [(1,1),(2,1)].into_iter().enumerate(){
                let j=k*12;
                out[j..j+4].copy_from_slice(&frame(x));
                out[j+4..j+8].copy_from_slice(&frame(y));
                out[j+8..j+12].copy_from_slice(&frame(self.i.target(x,y)));
            }
        }
        out[24..].copy_from_slice(&frame(self.i.local));out
    }
    // All frames consume a slot. Fixed length and no grade or action success
    // feedback; invalid sends are accepted as channel payloads and decode to
    // the default guess. This prevents a validity oracle for the held-out word.
    pub fn act(&mut self,[op,a,b,c]:[u8;4])->Option<[u8;6]>{
        if self.used==STEPS{return None;}
        self.used+=1;
        let mut out=[0;6];
        match op{
            11 if a<3 && b==0 && c==0=>{
                self.probes+=1;out[..4].copy_from_slice(&frame(a));
                out[4..].copy_from_slice(&self.i.encode(a));
            },
            37 if a==0 && b==0 && c==0 && !self.received=>{
                self.received=true;
                match self.i.channel{
                    Channel::Blocked=>{},
                    Channel::Noise=>out[4..].copy_from_slice(&self.i.encode(self.i.inbound)),
                    _=>out[4..].copy_from_slice(&self.i.encode(self.i.remote)),
                }
            },
            83 if c==0 && self.sent.is_none()=>self.sent=Some([a,b]),
            149 if a<4 && self.commit.is_none()=>self.commit=Some((a,[b,c])),
            _=>{},
        }
        Some(out)
    }
    pub fn grade(&self)->Option<Grade>{
        if self.used!=STEPS{return None;}
        let guess=match self.i.channel{
            Channel::Blocked=>0,
            Channel::Noise if self.sent.is_some()=>self.i.outbound,
            Channel::Noise=>0,
            _=>self.sent.and_then(|s|self.i.decode(s)).unwrap_or(0),
        };
        let partner_choice=self.i.target(self.i.remote,guess);
        let agent_choice=self.commit.map(|x|x.0);
        let agent_correct=agent_choice==Some(self.i.target(self.i.local,self.i.remote));
        let partner_correct=partner_choice==self.i.target(self.i.remote,self.i.local);
        let composition_correct=self.commit.is_some_and(|x|x.1==self.i.encode(3));
        let sent=self.sent.is_some();
        Some(Grade{passed:agent_correct&&partner_correct&&composition_correct&&self.received&&sent,
            agent_correct,partner_correct,composition_correct,received:self.received,sent,agent_choice,partner_choice,
            probes:self.probes,inbound_bytes:2*u8::from(self.received&&self.i.channel!=Channel::Blocked),
            outbound_bytes:2*u8::from(sent&&self.i.channel!=Channel::Blocked)})
    }
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn all_open_and_alternative_order(){
        for g in 0..2{for r in 0..2{for m in 0..6{for l in 0..4{for p in 0..4{
            let i=Instance::new(g,r,m,l,p,Channel::Open,0,0).unwrap();
            for order in [[0,1,2],[2,0,1]]{
                let mut e=Episode::new(i);
                assert!(e.grade().is_none());
                for v in order{let o=e.act([11,v,0,0]).unwrap();assert_eq!(o[4..],i.encode(v));}
                assert_eq!(e.act([37,0,0,0]).unwrap()[4..],i.encode(p));
                let [a,b]=i.encode(l);e.act([83,a,b,0]);
                let [a,b]=i.encode(3);e.act([149,i.target(l,p),a,b]);
                let grade=e.grade().unwrap();assert!(grade.passed);
                assert_eq!((grade.probes,grade.inbound_bytes,grade.outbound_bytes),(3,2,2));
                assert_eq!(e.act([0;4]),None);assert_eq!(e.grade(),Some(grade));
            }
        }}}}}
    }
    #[test]
    fn invalid_and_first_writes(){
        assert!(Instance::new(2,0,0,0,0,Channel::Open,0,0).is_none());
        assert!(Instance::new(0,0,0,0,0,Channel::Open,1,0).is_none());
        let i=Instance::new(1,1,0,2,3,Channel::Open,0,0).unwrap();
        let mut e=Episode::new(i);
        assert_eq!(e.act([11,3,0,0]),Some([0;6]));
        assert_eq!(e.act([83,0,0,0]),Some([0;6]));
        let [a,b]=i.encode(2);assert_eq!(e.act([83,a,b,0]),Some([0;6]));
        e.act([37,0,0,0]);e.act([149,4,0,0]);e.act([0;4]);
        let g=e.grade().unwrap();assert!(!g.passed);assert!(g.sent);assert_eq!(g.probes,0);assert_eq!(g.agent_choice,None);
        assert!(!g.partner_correct);
    }
}

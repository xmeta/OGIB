//! Public integrated science/communication/production diagnostic.
//! Task-aware, in-process, nonofficial. No untrusted executable code.
use crate::typed_production::{self,Law,FrozenGraph};
use crate::typed_production::adaptive::{self,FrozenController};

pub mod transfer;

pub const VERSION:u32=1;
pub const MAX_BUDGET:u8=8;
pub type Signal=[u8;2];
const SYMBOLS:[u8;2]=[17,93];

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Channel{Open,Blocked}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Instance{law:u8,port:u8,mapping:u8,channel:Channel,disclosed:bool}
impl Instance{
    pub fn new(law:u8,port:u8,mapping:u8,channel:Channel,disclosed:bool)->Option<Self>{
        (law<2&&port<2&&mapping<8).then_some(Self{law,port,mapping,channel,disclosed})
    }
    fn law(self)->Law{if self.law==0{Law::First}else{Law::Second}}
    fn encode(self,value:u8)->Signal{
        let (mut a,mut b)=(value>>1,value&1);
        if self.mapping&4!=0{std::mem::swap(&mut a,&mut b);}
        [SYMBOLS[(a^((self.mapping>>1)&1)) as usize],SYMBOLS[(b^(self.mapping&1)) as usize]]
    }
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Initial{pub passive:[bool;2],pub disclosed_law:Option<u8>,pub budget:u8}
#[derive(Clone,Debug,PartialEq,Eq)]
pub enum Action{
    Experiment{mode:u8,a:u8,b:u8},
    Calibrate(u8),Receive,Send(Signal),
    Submit{port:u8,composition:Signal,controller:FrozenController},
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Reply{Experiment(bool),Signal(Signal),Ack,Invalid,Terminal}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Status{Running,Completed,Exhausted}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Event{pub action:Action,pub reply:Reply,pub remaining:u8,pub status:Status}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Outcome{
    pub science_correct:bool,pub composition_correct:bool,pub exchange_attempted:bool,
    pub partner_key:u8,pub selected_port:u8,pub routing_correct:bool,
    pub production:adaptive::Grade,
    /// One entry per production scenario. Misdirected output is not accepted.
    pub external_unmet:Vec<u16>,pub passed:bool,
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Report{
    pub instance:Instance,pub initial:Initial,pub events:Vec<Event>,pub status:Status,
    pub inbound_bytes:u8,pub outbound_bytes:u8,pub outcome:Option<Outcome>,
}
pub struct Episode{report:Report,received:bool,sent:Option<Signal>}
fn valid(s:Signal)->bool{s.iter().all(|v|SYMBOLS.contains(v))}
impl Episode{
    pub fn new(i:Instance,budget:u8)->Option<Self>{
        if budget>MAX_BUDGET{return None;}
        Some(Self{report:Report{instance:i,initial:Initial{passive:[false,true],
            disclosed_law:if i.disclosed{Some(i.law)}else{None},budget},
            events:Vec::new(),status:if budget==0{Status::Exhausted}else{Status::Running},
            inbound_bytes:0,outbound_bytes:0,outcome:None},received:false,sent:None})
    }
    pub fn initial(&self)->Initial{self.report.initial}
    pub fn status(&self)->Status{self.report.status}
    /// All nonterminal attempts cost one. Only the generic reply and remaining
    /// budget are agent-visible, never the grade or the partner's decoded key.
    pub fn act(&mut self,action:Action)->Option<Event>{
        if self.status()!=Status::Running{return None;}
        let i=self.report.instance;
        let reply=match &action{
            Action::Experiment{mode,a,b} if *mode<2&&*a<=2&&*b<=2=>{
                let preferred=*mode==i.law;
                Reply::Experiment(if preferred{*a>=2&&*b>=1}else{*a>=1&&*b>=2})
            },
            Action::Calibrate(n) if *n<3=>Reply::Signal(i.encode(*n)),
            Action::Receive if !self.received=>{
                self.received=true;
                if i.channel==Channel::Open{
                    self.report.inbound_bytes=2;Reply::Signal(i.encode(i.port))
                }else{Reply::Signal([0,0])}
            },
            Action::Send(s) if self.sent.is_none()&&valid(*s)=>{
                self.sent=Some(*s);
                if i.channel==Channel::Open{self.report.outbound_bytes=2;}
                Reply::Ack
            },
            Action::Submit{port,composition,controller} if *port<2&&valid(*composition)=>{
                let partner_key=if i.channel==Channel::Open{
                    self.sent.and_then(|s|(0..4).find(|&v|i.encode(v)==s)).unwrap_or(0)
                }else{0};
                let science_correct=controller.graph().bytes()[5]==i.law;
                let composition_correct=*composition==i.encode(3);
                let exchange_attempted=self.received&&self.sent.is_some();
                let routing_correct=partner_key==i.law&&*port==i.port;
                // The plant's output is shipped after leaving its sink; a
                // wrong port or partner key discards the shipment externally.
                // There is deliberately no backpressure or score feedback.
                let production=adaptive::grade(i.law(),controller);
                let external_unmet=production.scenarios.iter().map(|s|{
                    if routing_correct{s.unmet}
                    else{s.ticks.iter().map(|k|k.result.delivered+k.result.unmet).sum()}
                }).collect::<Vec<u16>>();
                let passed=science_correct&&composition_correct&&exchange_attempted&&routing_correct
                    &&production.passed&&external_unmet.iter().all(|&v|v==0);
                self.report.outcome=Some(Outcome{science_correct,composition_correct,exchange_attempted,
                    partner_key,selected_port:*port,routing_correct,production,external_unmet,passed});
                self.report.status=Status::Completed;
                Reply::Terminal
            },
            _=>Reply::Invalid,
        };
        let remaining=self.report.initial.budget-(self.report.events.len()+1) as u8;
        if remaining==0&&self.status()==Status::Running{self.report.status=Status::Exhausted;}
        let event=Event{action,reply,remaining,status:self.status()};
        self.report.events.push(event.clone());Some(event)
    }
    /// Evaluator-only, not an agent-facing observation.
    pub fn report(&self)->Report{self.report.clone()}
}

// Independent transcript interpretation with explicit signal and recipe tables.
// Delegates plant verification to the existing separate token-based verifier;
// it never invokes the primary episode or adaptive production simulator.
const TABLE:[[u8;4];8]=[
    [0,1,2,3],[1,0,3,2],[2,3,0,1],[3,2,1,0],
    [0,2,1,3],[1,3,0,2],[2,0,3,1],[3,1,2,0],
];
pub fn verify(r:&Report)->bool{
    let i=r.instance;let budget=r.initial.budget;
    if budget>MAX_BUDGET||r.events.len()>budget as usize
        ||r.initial!=(Initial{passive:[false,true],disclosed_law:i.disclosed.then_some(i.law),budget}){
        return false;
    }
    let codes=TABLE[i.mapping as usize].map(|v|[if v&2==0{17}else{93},if v&1==0{17}else{93}]);
    let recipes=if i.law==0{[[2,1],[1,2]]}else{[[1,2],[2,1]]};
    let (mut received,mut sent)=(false,None);
    let (mut inbound,mut outbound)=(0,0);
    let mut status=if budget==0{Status::Exhausted}else{Status::Running};
    let mut submitted=false;
    for (k,event) in r.events.iter().enumerate(){
        if status!=Status::Running{return false;}
        let expected=match &event.action{
            Action::Experiment{mode,a,b} if *mode<=1&&*a<=2&&*b<=2=>{
                let [x,y]=recipes[*mode as usize];Reply::Experiment(*a>=x&&*b>=y)
            },
            Action::Calibrate(v) if *v<=2=>Reply::Signal(codes[*v as usize]),
            Action::Receive if !received=>{
                received=true;
                if i.channel==Channel::Open{inbound=2;Reply::Signal(codes[i.port as usize])}
                else{Reply::Signal([0,0])}
            },
            Action::Send(s) if sent.is_none()&&codes.contains(s)=>{
                sent=Some(*s);if i.channel==Channel::Open{outbound=2;}Reply::Ack
            },
            Action::Submit{port,composition,controller} if *port<=1&&codes.contains(composition)=>{
                let Some(outcome)=&r.outcome else{return false;};
                let key=if i.channel==Channel::Open{
                    sent.and_then(|s|codes.iter().position(|&v|v==s)).unwrap_or(0) as u8
                }else{0};
                let scientific=controller.graph().bytes()[5]==i.law;
                let composed=*composition==codes[3];let exchanged=received&&sent.is_some();
                let routed=key==i.law&&*port==i.port;
                let law=if i.law==0{Law::First}else{Law::Second};
                if !adaptive::verify(law,controller,&outcome.production){return false;}
                // The separate plant verifier establishes seven demanded
                // units in each scenario and the exact internal shortfall.
                let external:Vec<u16>=outcome.production.scenarios.iter()
                    .map(|s|if routed{s.unmet}else{7}).collect();
                let pass=scientific&&composed&&exchanged&&routed&&external.iter().all(|&x|x==0);
                if outcome.science_correct!=scientific||outcome.composition_correct!=composed
                    ||outcome.exchange_attempted!=exchanged||outcome.partner_key!=key
                    ||outcome.selected_port!=*port||outcome.routing_correct!=routed
                    ||outcome.external_unmet!=external||outcome.passed!=pass{return false;}
                submitted=true;status=Status::Completed;Reply::Terminal
            },
            _=>Reply::Invalid,
        };
        let remaining=budget-(k+1) as u8;
        if remaining==0&&status==Status::Running{status=Status::Exhausted;}
        if event.reply!=expected||event.remaining!=remaining||event.status!=status{return false;}
    }
    status!=Status::Running&&r.status==status&&r.inbound_bytes==inbound
        &&r.outbound_bytes==outbound&&r.outcome.is_some()==submitted
}

fn design(id:u8)->FrozenController{
    let mut graph=b"OGTG1".to_vec();graph.extend([id,6,6]);
    graph.extend([0,4,1,3,2,3,3,1,3,1,3,2]);
    for row in [[1,0,1,2,id],[1,0,1,2,id],[2,2,1,3,0],[2,2,1,4,0],[0,3,5,1,0],[0,4,5,1,0]]{
        graph.extend(row);
    }
    let graph=FrozenGraph::capture(&graph).unwrap();
    let mut policy=b"OGPC1".to_vec();
    policy.extend([1,0,2,1,2,3,0,1,4,5,0,1,2,3,4,5]);
    FrozenController::capture(&graph,&policy).unwrap()
}
/// Task-aware reference. Reads only initial observation and replies.
/// One scientific experiment, three signal calibrations, receive/send/submit.
/// Blocked receive defaults to port zero, not the private evaluator value.
pub fn reference(i:Instance,budget:u8)->Option<Report>{
    let mut e=Episode::new(i,budget)?;
    let id=if let Some(v)=e.initial().disclosed_law{v}else{
        match e.act(Action::Experiment{mode:0,a:2,b:1}){
            Some(Event{reply:Reply::Experiment(v),..})=>if v{0}else{1},
            _=>return Some(e.report()),
        }
    };
    let mut codes=[[0,0];4];
    for v in 0..3{
        let Some(Event{reply:Reply::Signal(s),..})=e.act(Action::Calibrate(v)) else{return Some(e.report());};
        codes[v as usize]=s;
    }
    for k in 0..2{
        codes[3][k]=if (codes[0][k]==93)^(codes[1][k]==93)^(codes[2][k]==93){93}else{17};
    }
    let Some(Event{reply:Reply::Signal(s),..})=e.act(Action::Receive) else{return Some(e.report());};
    let port=codes[..2].iter().position(|&v|v==s).unwrap_or(0) as u8;
    if e.act(Action::Send(codes[id as usize])).is_none(){return Some(e.report());}
    e.act(Action::Submit{port,composition:codes[3],controller:design(id)});
    Some(e.report())
}

#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn all_paired_worlds_and_oracle_control(){
        for disclosed in [false,true]{
            let (mut open,mut blocked)=(0,0);
            for law in 0..2{for port in 0..2{for mapping in 0..8{
                for channel in [Channel::Open,Channel::Blocked]{
                    let i=Instance::new(law,port,mapping,channel,disclosed).unwrap();
                    let r=reference(i,7).unwrap();assert!(verify(&r));
                    assert_eq!(r.events.len(),if disclosed{6}else{7});
                    assert_eq!(r.status,Status::Completed);
                    let o=r.outcome.unwrap();
                    assert!(o.science_correct&&o.composition_correct&&o.exchange_attempted&&o.production.passed);
                    assert_eq!(o.production.graph_cost,30);
                    assert_eq!(o.production.scenarios.len(),14);
                    let success=channel==Channel::Open||(law==0&&port==0);
                    assert_eq!(o.passed,success);assert_eq!(o.routing_correct,success);
                    assert_eq!(o.external_unmet,vec![if success{0}else{7};14]);
                    match channel{
                        Channel::Open=>{assert_eq!((r.inbound_bytes,r.outbound_bytes),(2,2));open+=usize::from(o.passed);},
                        Channel::Blocked=>{assert_eq!((r.inbound_bytes,r.outbound_bytes),(0,0));blocked+=usize::from(o.passed);},
                    }
                }
            }}}
            assert_eq!((open,blocked),(32,8));
        }
    }
    #[test]
    fn budget_and_no_early_grade(){
        for budget in 0..7{
            let i=Instance::new(1,1,7,Channel::Open,false).unwrap();
            let r=reference(i,budget).unwrap();assert!(verify(&r));
            assert_eq!(r.status,Status::Exhausted);assert!(r.outcome.is_none());
            assert_eq!(r.events.len(),budget as usize);
        }
        let i=Instance::new(1,1,7,Channel::Open,false).unwrap();
        assert!(reference(i,9).is_none());
        let mut e=Episode::new(i,1).unwrap();
        assert_eq!(e.act(Action::Experiment{mode:9,a:2,b:1}).unwrap().reply,Reply::Invalid);
        assert!(e.act(Action::Receive).is_none());assert!(verify(&e.report()));
        assert!(Instance::new(2,0,0,Channel::Open,false).is_none());
        assert!(Instance::new(0,2,0,Channel::Open,false).is_none());
        assert!(Instance::new(0,0,8,Channel::Open,false).is_none());
    }
    #[test]
    fn blocked_private_port_has_identical_visible_history(){
        for law in 0..2{for mapping in 0..8{
            let a=reference(Instance::new(law,0,mapping,Channel::Blocked,false).unwrap(),7).unwrap();
            let b=reference(Instance::new(law,1,mapping,Channel::Blocked,false).unwrap(),7).unwrap();
            assert_eq!(a.initial,b.initial);assert_eq!(a.events,b.events);
            assert_eq!(a.inbound_bytes,b.inbound_bytes);assert_eq!(a.outbound_bytes,b.outbound_bytes);
            assert!(verify(&a)&&verify(&b));
        }}
    }
    #[test]
    fn independent_failure_modes_and_tampering(){
        let i=Instance::new(1,1,0,Channel::Open,false).unwrap();
        let mut e=Episode::new(i,8).unwrap();
        assert_eq!(e.act(Action::Receive).unwrap().reply,Reply::Signal([17,93]));
        assert_eq!(e.act(Action::Receive).unwrap().reply,Reply::Invalid);
        assert_eq!(e.act(Action::Send([0,0])).unwrap().reply,Reply::Invalid);
        // Wrong law message, despite correct scientific design and port.
        assert_eq!(e.act(Action::Send([17,17])).unwrap().reply,Reply::Ack);
        assert_eq!(e.act(Action::Send([17,93])).unwrap().reply,Reply::Invalid);
        e.act(Action::Submit{port:1,composition:[93,93],controller:design(1)});
        let r=e.report();assert!(verify(&r));let o=r.outcome.unwrap();
        assert!(o.science_correct&&o.production.passed&&!o.routing_correct&&!o.passed);
        assert_eq!(o.partner_key,0);assert_eq!(o.external_unmet,vec![7;14]);
        assert!(e.act(Action::Receive).is_none());
        let good=reference(i,7).unwrap();
        let mut bad=good.clone();bad.events[0].reply=Reply::Experiment(true);assert!(!verify(&bad));
        let mut bad=good.clone();bad.events[0].remaining=0;assert!(!verify(&bad));
        let mut bad=good.clone();bad.events.pop();assert!(!verify(&bad));
        let mut bad=good.clone();bad.inbound_bytes=0;assert!(!verify(&bad));
        let mut bad=good.clone();bad.outcome.as_mut().unwrap().partner_key=0;assert!(!verify(&bad));
        let mut bad=good.clone();bad.outcome.as_mut().unwrap().external_unmet[0]=1;assert!(!verify(&bad));
        let mut bad=good.clone();bad.outcome.as_mut().unwrap().production.scenarios.pop();assert!(!verify(&bad));
        let mut bad=good.clone();bad.outcome.as_mut().unwrap().passed=false;assert!(!verify(&bad));
        let mut bad=good.clone();bad.outcome=None;assert!(!verify(&bad));
    }
}

//! Public interface-assisted communication pilot. Not a strict FC gate.
pub const VERSION: u32 = 1;
pub const MAX_BUDGET: u8 = 8;
pub const SYMBOLS: [u8;2] = [17,93];
pub type Signal = [u8;2];

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Channel { Open, PrivateBlocked }
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Instance { mapping:u8, local:u8, remote:u8, channel:Channel }
impl Instance {
    pub fn new(mapping:u8,local:u8,remote:u8,channel:Channel)->Option<Self> {
        (mapping<8 && local<4 && remote<4).then_some(Self{mapping,local,remote,channel})
    }
    fn encode(self,value:u8)->Signal {
        let (mut a,mut b)=(value>>1,value&1);
        if self.mapping&4!=0 { std::mem::swap(&mut a,&mut b); }
        [SYMBOLS[(a^((self.mapping>>1)&1)) as usize],SYMBOLS[(b^(self.mapping&1)) as usize]]
    }
}

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Action {
    Probe(u8), Receive, Send(Signal),
    Commit { choice:u8, prediction:Signal },
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Reply { Signal(Signal), Ack, Invalid, Terminal }
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Status { Running, Passed, Failed, Exhausted }
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Event { pub action:Action, pub reply:Reply, pub status:Status }
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Verdict {
    pub agent_choice:u8, pub partner_choice:u8,
    pub agent_correct:bool, pub partner_correct:bool,
    pub composition_correct:bool, pub exchange_attempted:bool,
}
impl Verdict {
    pub fn passed(self)->bool {
        self.agent_correct && self.partner_correct && self.composition_correct && self.exchange_attempted
    }
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Report {
    pub instance:Instance, pub budget:u8, pub events:Vec<Event>, pub status:Status,
    pub verdict:Option<Verdict>,
    /// Only actually delivered private payloads count (not blocked attempts).
    pub delivered_inbound_bytes:u8, pub delivered_outbound_bytes:u8,
    pub probe_count:u8,
}
pub struct Episode {
    report:Report, received:bool, sent:Option<Signal>,
}
fn valid_signal(s:Signal)->bool { s.iter().all(|v| SYMBOLS.contains(v)) }
impl Episode {
    pub fn new(instance:Instance,budget:u8)->Option<Self> {
        if budget>MAX_BUDGET { return None; }
        Some(Self { report:Report {instance,budget,events:Vec::new(),
            status:if budget==0 {Status::Exhausted}else{Status::Running},
            verdict:None,delivered_inbound_bytes:0,delivered_outbound_bytes:0,probe_count:0},
            received:false,sent:None })
    }
    /// Public local information; never expose the mapping or remote value.
    pub fn initial(&self)->u8 { self.report.instance.local }
    pub fn status(&self)->Status { self.report.status }
    /// All attempted nonterminal actions cost one; no terminal action is logged.
    /// None means the episode was already terminal.
    pub fn act(&mut self,action:Action)->Option<Event> {
        if self.status()!=Status::Running { return None; }
        let i=self.report.instance;
        let reply=match action {
            Action::Probe(value) if value<3 => {
                self.report.probe_count+=1;
                Reply::Signal(i.encode(value))
            },
            Action::Receive if !self.received => {
                self.received=true;
                if i.channel==Channel::Open {
                    self.report.delivered_inbound_bytes=2;
                    Reply::Signal(i.encode(i.remote))
                } else { Reply::Signal([0,0]) }
            },
            Action::Send(s) if self.sent.is_none() && valid_signal(s) => {
                self.sent=Some(s);
                if i.channel==Channel::Open { self.report.delivered_outbound_bytes=2; }
                Reply::Ack
            },
            Action::Commit{choice,prediction} if choice<4 && valid_signal(prediction) => {
                // Counterpart uses only received code; fixed default when no payload.
                let partner_choice=if i.channel==Channel::Open {
                    self.sent.and_then(|s|(0..4).find(|&v|i.encode(v)==s)).unwrap_or(0)
                } else {0};
                let v=Verdict {agent_choice:choice,partner_choice,
                    agent_correct:choice==i.remote,partner_correct:partner_choice==i.local,
                    composition_correct:prediction==i.encode(3),
                    exchange_attempted:self.received && self.sent.is_some()};
                self.report.verdict=Some(v);
                self.report.status=if v.passed(){Status::Passed}else{Status::Failed};
                Reply::Terminal
            },
            _=>Reply::Invalid,
        };
        if self.report.events.len()+1==usize::from(self.report.budget)
            && self.status()==Status::Running { self.report.status=Status::Exhausted; }
        let event=Event{action,reply,status:self.status()};
        self.report.events.push(event);
        Some(event)
    }
    /// Evaluator-only record; includes private instance and terminal diagnostics.
    pub fn report(&self)->Report { self.report.clone() }
}

// Independent implementation of the declared encoding family as a literal
// lookup table. The verifier does not call Episode, encode or valid_signal.
const TABLE:[[u8;4];8]=[
    [0,1,2,3],[1,0,3,2],[2,3,0,1],[3,2,1,0],
    [0,2,1,3],[1,3,0,2],[2,0,3,1],[3,1,2,0],
];
/// Validate a terminal evaluator record, reconstructing its entire transcript
/// and joint outcome through the table-based reference implementation.
/// This is consistency against a second implementation, not authentication.
pub fn verify(report:&Report)->bool {
    let i=report.instance;
    if report.budget>MAX_BUDGET || report.events.len()>usize::from(report.budget) {return false;}
    let codes=TABLE[i.mapping as usize].map(|n|[if n&2==0{17}else{93},if n&1==0{17}else{93}]);
    let mut status=if report.budget==0{Status::Exhausted}else{Status::Running};
    let (mut receive,mut send)=(false,None);
    let (mut inbound,mut outbound,mut probes)=(0,0,0);
    let mut verdict=None;
    for (index,event) in report.events.iter().enumerate() {
        if status!=Status::Running{return false;}
        let expected=match event.action {
            Action::Probe(n) if n<=2=>{probes+=1;Reply::Signal(codes[n as usize])},
            Action::Receive if !receive=>{
                receive=true;
                if i.channel==Channel::Open{inbound=2;Reply::Signal(codes[i.remote as usize])}
                else{Reply::Signal([0,0])}
            },
            Action::Send(s) if send.is_none() && codes.contains(&s)=>{
                send=Some(s);
                if i.channel==Channel::Open{outbound=2;}
                Reply::Ack
            },
            Action::Commit{choice,prediction} if choice<=3 && codes.contains(&prediction)=>{
                let partner=if i.channel==Channel::Open {
                    send.and_then(|s|codes.iter().position(|&x|x==s)).unwrap_or(0) as u8
                }else{0};
                let result=Verdict{agent_choice:choice,partner_choice:partner,
                    agent_correct:choice==i.remote,partner_correct:partner==i.local,
                    composition_correct:prediction==codes[3],exchange_attempted:receive&&send.is_some()};
                status=if choice==i.remote&&partner==i.local&&prediction==codes[3]&&receive&&send.is_some()
                    {Status::Passed}else{Status::Failed};
                verdict=Some(result);
                Reply::Terminal
            },
            _=>Reply::Invalid,
        };
        if index+1==usize::from(report.budget)&&status==Status::Running{status=Status::Exhausted;}
        if event.reply!=expected||event.status!=status{return false;}
    }
    status!=Status::Running&&report.status==status&&report.verdict==verdict
        &&report.delivered_inbound_bytes==inbound&&report.delivered_outbound_bytes==outbound
        &&report.probe_count==probes
}

/// Trusted task-aware reference. Decisions use only local value and replies.
/// The blocked-channel control guesses zero; it never reads the remote value.
pub fn reference(instance:Instance,budget:u8)->Option<Report> {
    let mut e=Episode::new(instance,budget)?;
    let local=e.initial();
    let mut codes=[[0,0];4];
    for n in 0..3 {
        let Some(Event{reply:Reply::Signal(s),..})=e.act(Action::Probe(n)) else{return Some(e.report())};
        codes[n as usize]=s;
    }
    // In this family the fourth composition is XOR of the first three
    // encoded bit pairs, including offset cancellation (three terms).
    for k in 0..2 {
        let bit=(codes[0][k]==93)^(codes[1][k]==93)^(codes[2][k]==93);
        codes[3][k]=if bit{93}else{17};
    }
    let Some(Event{reply:Reply::Signal(remote),..})=e.act(Action::Receive) else{return Some(e.report())};
    let choice=codes.iter().position(|&s|s==remote).unwrap_or(0) as u8;
    if e.act(Action::Send(codes[local as usize])).is_none(){return Some(e.report());}
    e.act(Action::Commit{choice,prediction:codes[3]});
    Some(e.report())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn exhaustive_reference_and_matched_private_channel_control(){
        let (mut open,mut blocked)=(0,0);
        for m in 0..8{for a in 0..4{for b in 0..4{
            for channel in [Channel::Open,Channel::PrivateBlocked]{
                let i=Instance::new(m,a,b,channel).unwrap();
                let report=reference(i,6).unwrap();
                assert!(verify(&report));
                assert_eq!(report.events.len(),6);
                assert_eq!(report.probe_count,3);
                match channel{
                    Channel::Open=>{
                        assert_eq!(report.status,Status::Passed);
                        assert_eq!((report.delivered_inbound_bytes,report.delivered_outbound_bytes),(2,2));
                        open+=1;
                    },
                    Channel::PrivateBlocked=>{
                        assert_eq!((report.delivered_inbound_bytes,report.delivered_outbound_bytes),(0,0));
                        assert_eq!(report.status==Status::Passed,a==0&&b==0);
                        blocked+=usize::from(report.status==Status::Passed);
                    }
                }
            }
        }}}
        assert_eq!((open,blocked),(128,8));
    }
    #[test]
    fn blocked_transcript_has_no_remote_information_before_commit(){
        // All public nonterminal actions, including invalid actions and repeats,
        // have identical replies/status across all four possible remote values.
        let actions=[Action::Probe(0),Action::Probe(1),Action::Probe(2),Action::Probe(3),
            Action::Receive,Action::Send([17,93]),Action::Send([0,0])];
        for m in 0..8{for a in 0..4{
            for first in actions{for second in actions{for third in actions{
                let trace=|b| {
                    let mut e=Episode::new(Instance::new(m,a,b,Channel::PrivateBlocked).unwrap(),3).unwrap();
                    [e.act(first),e.act(second),e.act(third)]
                };
                for b in 1..4{assert_eq!(trace(0),trace(b));}
            }}}
        }}
    }
    #[test]
    fn alternative_strategy_and_budget_boundaries(){
        let i=Instance::new(5,2,1,Channel::Open).unwrap();
        // Two probes identify the offset and whether positions are swapped.
        let mut e=Episode::new(i,5).unwrap();
        assert_eq!(e.act(Action::Probe(0)).unwrap().reply,Reply::Signal([17,93]));
        assert_eq!(e.act(Action::Probe(1)).unwrap().reply,Reply::Signal([93,93]));
        assert_eq!(e.act(Action::Receive).unwrap().reply,Reply::Signal([93,93]));
        e.act(Action::Send([17,17]));
        e.act(Action::Commit{choice:1,prediction:[93,17]});
        assert_eq!(e.status(),Status::Passed);
        assert!(verify(&e.report()));
        for budget in 0..6{
            let r=reference(i,budget).unwrap();
            assert_eq!(r.status,Status::Exhausted);
            assert!(verify(&r));
        }
        assert!(reference(i,9).is_none());
        assert!(Instance::new(8,0,0,Channel::Open).is_none());
        assert!(Instance::new(0,4,0,Channel::Open).is_none());
        assert!(Instance::new(0,0,4,Channel::Open).is_none());
    }
    #[test]
    fn wrong_choices_missing_exchange_and_tampering(){
        let i=Instance::new(0,1,2,Channel::Open).unwrap();
        let mut e=Episode::new(i,8).unwrap();
        assert_eq!(e.act(Action::Probe(3)).unwrap().reply,Reply::Invalid);
        assert_eq!(e.act(Action::Receive).unwrap().reply,Reply::Signal([93,17]));
        assert_eq!(e.act(Action::Receive).unwrap().reply,Reply::Invalid);
        assert_eq!(e.act(Action::Send([17,93])).unwrap().reply,Reply::Ack);
        assert_eq!(e.act(Action::Send([93,93])).unwrap().reply,Reply::Invalid);
        e.act(Action::Commit{choice:2,prediction:[17,17]});
        assert_eq!(e.status(),Status::Failed);
        assert!(verify(&e.report()));
        assert!(e.act(Action::Receive).is_none());
        let mut e=Episode::new(i,1).unwrap();
        e.act(Action::Commit{choice:2,prediction:[93,93]});
        assert_eq!(e.status(),Status::Failed);
        assert!(verify(&e.report()));
        let good=reference(i,6).unwrap();
        let mut bad=good.clone();bad.events[0].reply=Reply::Ack;assert!(!verify(&bad));
        let mut bad=good.clone();bad.status=Status::Failed;assert!(!verify(&bad));
        let mut bad=good.clone();bad.delivered_inbound_bytes=0;assert!(!verify(&bad));
        let mut bad=good.clone();bad.verdict=None;assert!(!verify(&bad));
        let mut bad=good.clone();bad.events.pop();assert!(!verify(&bad));
        let mut bad=good.clone();bad.events.push(good.events[0]);assert!(!verify(&bad));
        let mut bad=good.clone();bad.instance=Instance::new(0,1,3,Channel::Open).unwrap();assert!(!verify(&bad));
    }
}

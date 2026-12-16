//! Public typed multistage production graph; synthetic integer resources.
pub mod adaptive;

pub const VERSION:u32=1;
pub const MAX_NODES:usize=10;
pub const MAX_OPERATIONS:usize=12;
pub const BUILD_BUDGET:u16=100;
pub const TICKS:usize=10;
const MAGIC:&[u8;5]=b"OGTG1";
const SUPPLY:[[u16;10];2]=[[8;10],[8,8,8,8,0,0,8,8,8,8]];
const DEMAND:[u16;10]=[0,0,0,1,1,1,1,1,1,1];

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Law{First,Second}
impl Law{
    fn id(self)->u8{match self{Self::First=>0,Self::Second=>1}}
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Rejection{Format,Bounds,Topology,Material,BuildBudget}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
struct Node{kind:u8,cap:u8}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
enum Op{
    Move{from:usize,to:usize,rate:u8},
    Make{stage:u8,a:usize,b:usize,out:usize,mode:u8},
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct FrozenGraph{
    bytes:Vec<u8>,nodes:Vec<Node>,ops:Vec<Op>,cost:u16,
}
impl FrozenGraph{
    pub fn capture(bytes:&[u8])->Result<Self,Rejection>{
        if bytes.len()<8||&bytes[..5]!=MAGIC{return Err(Rejection::Format);}
        let n=bytes[6] as usize;
        let m=bytes[7] as usize;
        if bytes[5]>1||!(4..=MAX_NODES).contains(&n)||!(1..=MAX_OPERATIONS).contains(&m){
            return Err(Rejection::Bounds);
        }
        if bytes.len()!=8+2*n+5*m{return Err(Rejection::Format);}
        let nodes:Vec<_>=bytes[8..8+2*n].chunks_exact(2)
            .map(|c|Node{kind:c[0],cap:c[1]}).collect();
        if nodes.iter().any(|x|x.kind>3||!(1..=12).contains(&x.cap)){
            return Err(Rejection::Bounds);
        }
        if nodes[0].kind!=0||nodes[1].kind!=1||nodes[n-1].kind!=3{
            return Err(Rejection::Material);
        }
        let mut ops=Vec::new();
        let mut cost=nodes.iter().map(|v|u16::from(v.cap)).sum::<u16>();
        for e in bytes[8+2*n..].chunks_exact(5){
            let (a,b,c)=(e[1] as usize,e[2] as usize,e[3] as usize);
            match e[0]{
                0=>{
                    if !(1..=4).contains(&e[3])||e[4]!=0{return Err(Rejection::Bounds);}
                    if a>=b||b>=n||b<2{return Err(Rejection::Topology);}
                    if nodes[a].kind!=nodes[b].kind{return Err(Rejection::Material);}
                    let op=Op::Move{from:a,to:b,rate:e[3]};
                    // Parallel transport links are legitimate distinct equipment.
                    ops.push(op);cost+=2*u16::from(e[3]);
                },
                stage @ (1|2)=>{
                    if a>=c||b>=c||c>=n||c<2||a==b||c==n-1{
                        return Err(Rejection::Topology);
                    }
                    if (stage==1&&e[4]>1)||(stage==2&&e[4]!=0){return Err(Rejection::Bounds);}
                    let expected=if stage==1{[0,1,2]}else{[2,1,3]};
                    if [nodes[a].kind,nodes[b].kind,nodes[c].kind]!=expected{
                        return Err(Rejection::Material);
                    }
                    ops.push(Op::Make{stage,a,b,out:c,mode:e[4]});cost+=3;
                },
                _=>return Err(Rejection::Bounds),
            }
        }
        if cost>BUILD_BUDGET{return Err(Rejection::BuildBudget);}
        Ok(Self{bytes:bytes.to_vec(),nodes,ops,cost})
    }
    pub fn bytes(&self)->&[u8]{&self.bytes}
    pub fn cost(&self)->u16{self.cost}
}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct ScenarioId{pub shock:bool,pub failed_operation:Option<u8>}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Tick{
    pub offered:[u16;2],pub accepted:[u16;2],pub power:u8,
    /// For transport: units moved. For converter: 0 or 1 completed batches.
    pub executions:Vec<u16>,pub waste:u16,pub delivered:u16,pub unmet:u16,
    pub stock:Vec<u16>,
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Scenario{pub id:ScenarioId,pub ticks:Vec<Tick>,pub unmet:u16}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Grade{pub cost:u16,pub science_correct:bool,pub production_correct:bool,pub scenarios:Vec<Scenario>}
impl Grade{pub fn passed(&self)->bool{self.science_correct&&self.production_correct}}
fn requirements(law:Law,stage:u8,mode:u8)->[u16;2]{
    if stage==2{[1,1]}else if mode==law.id(){[2,1]}else{[1,2]}
}

/// Batched reservations from a single post-injection snapshot. No same-tick
/// reuse of newly produced/transferred units or newly freed capacity.
pub fn grade(law:Law,g:&FrozenGraph)->Grade{
    let caps:Vec<u16>=g.nodes.iter().map(|n|u16::from(n.cap)).collect();
    let sink=caps.len()-1;
    let mut scenarios=Vec::new();
    for shock in [false,true]{
        for fault in std::iter::once(None).chain((0..g.ops.len() as u8).map(Some)){
            let mut stock=vec![0u16;caps.len()];
            let mut ticks=Vec::new();
            for t in 0..TICKS{
                let offered=[SUPPLY[usize::from(shock)][t];2];
                let mut accepted=[0;2];
                for i in 0..2{accepted[i]=offered[i].min(caps[i]-stock[i]);stock[i]+=accepted[i];}
                let mut old=stock.clone();
                let mut space:Vec<_>=caps.iter().zip(&stock).map(|(c,s)|c-s).collect();
                let power=if shock&&t==6{3}else{4};
                let mut remaining=power;
                let mut executions=vec![0;g.ops.len()];
                let mut waste=0;
                for (j,&op) in g.ops.iter().enumerate(){
                    if fault==Some(j as u8)&&(4..=5).contains(&t){continue;}
                    match op{
                        Op::Move{from,to,rate}=>{
                            let count=u16::from(rate).min(old[from]).min(space[to]);
                            old[from]-=count;space[to]-=count;
                            stock[from]-=count;stock[to]+=count;executions[j]=count;
                        },
                        Op::Make{stage,a,b,out,mode}=>{
                            let [x,y]=requirements(law,stage,mode);
                            if remaining>0&&old[a]>=x&&old[b]>=y&&space[out]>0{
                                old[a]-=x;old[b]-=y;space[out]-=1;
                                stock[a]-=x;stock[b]-=y;stock[out]+=1;
                                waste+=x+y-1;remaining-=1;executions[j]=1;
                            }
                        },
                    }
                }
                let delivered=DEMAND[t].min(stock[sink]);stock[sink]-=delivered;
                ticks.push(Tick{offered,accepted,power,executions,waste,delivered,
                    unmet:DEMAND[t]-delivered,stock:stock.clone()});
            }
            let unmet=ticks.iter().map(|k|k.unmet).sum();
            scenarios.push(Scenario{id:ScenarioId{shock,failed_operation:fault},ticks,unmet});
        }
    }
    Grade{cost:g.cost,science_correct:g.bytes[5]==law.id(),
        production_correct:scenarios.iter().all(|s|s.unmet==0),scenarios}
}

// Separate token inventory implementation. Decodes the validated original
// bytes, uses a literal recipe table, staged arrivals and individual tokens.
// Does not use primary Op, requirements(), cost() or grade().
fn reference_grade(law:Law,g:&FrozenGraph)->Grade{
    let b=g.bytes();
    let n=b[6] as usize;
    let nodes:Vec<_>=b[8..8+2*n].chunks_exact(2).collect();
    let operations:Vec<_>=b[8+2*n..].chunks_exact(5).collect();
    let (law_id,recipes)=match law{
        Law::First=>(0,[[2usize,1usize],[1,2]]),Law::Second=>(1,[[1,2],[2,1]]),
    };
    let supply=[[8u16;10],[8,8,8,8,0,0,8,8,8,8]];
    let demand=[0u16,0,0,1,1,1,1,1,1,1];
    let mut scenarios=Vec::new();
    for (mode,offers) in supply.iter().enumerate(){
        for case in 0..=operations.len(){
            let failed=case.checked_sub(1);
            let mut bags=vec![Vec::<u8>::new();n];
            let mut ticks=Vec::new();
            for (t,(&offer,&want)) in offers.iter().zip(&demand).enumerate(){
                let mut accepted=[0;2];
                for i in 0..2{
                    for _ in 0..offer{
                        if bags[i].len()<nodes[i][1] as usize{bags[i].push(i as u8);accepted[i]+=1;}
                    }
                }
                let size:Vec<_>=bags.iter().map(Vec::len).collect();
                let mut arrivals=vec![Vec::<u8>::new();n];
                let power=if mode==1&&t==6{3}else{4};
                let mut energy=vec![();power as usize];
                let mut executions=vec![0;operations.len()];
                let mut waste=0;
                for (j,row) in operations.iter().enumerate(){
                    if failed==Some(j)&&(t==4||t==5){continue;}
                    let (a,b,c)=(row[1] as usize,row[2] as usize,row[3] as usize);
                    if row[0]==0{
                        for _ in 0..row[3]{
                            if size[b]+arrivals[b].len()>=nodes[b][1] as usize{break;}
                            if let Some(token)=bags[a].pop(){arrivals[b].push(token);executions[j]+=1;}
                            else{break;}
                        }
                    }else{
                        let [x,y]=if row[0]==2{[1,1]}else{recipes[row[4] as usize]};
                        if !energy.is_empty()&&bags[a].len()>=x&&bags[b].len()>=y
                            &&size[c]+arrivals[c].len()<nodes[c][1] as usize{
                            for _ in 0..x{bags[a].pop();}
                            for _ in 0..y{bags[b].pop();}
                            arrivals[c].push(nodes[c][0]);energy.pop();
                            executions[j]=1;waste+=(x+y-1) as u16;
                        }
                    }
                }
                for (bag,mut pending) in bags.iter_mut().zip(arrivals){bag.append(&mut pending);}
                let mut delivered=0;
                for _ in 0..want{if bags[n-1].pop().is_some(){delivered+=1;}}
                let stock=bags.iter().map(|bag|bag.len() as u16).collect();
                ticks.push(Tick{offered:[offer;2],accepted,power,executions,waste,delivered,
                    unmet:want-delivered,stock});
            }
            let unmet=ticks.iter().map(|k|k.unmet).sum();
            scenarios.push(Scenario{id:ScenarioId{shock:mode==1,failed_operation:failed.map(|x|x as u8)},ticks,unmet});
        }
    }
    let cost=nodes.iter().map(|x|u16::from(x[1])).sum::<u16>()+
        operations.iter().map(|x|if x[0]==0{2*u16::from(x[3])}else{3}).sum::<u16>();
    Grade{cost,science_correct:b[5]==law_id,production_correct:scenarios.iter().all(|s|s.unmet==0),scenarios}
}
pub fn verify(law:Law,g:&FrozenGraph,claimed:&Grade)->bool{*claimed==reference_grade(law,g)}

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Condition{Unknown,Disclosed}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Initial{pub passive:[bool;2],pub disclosed:Option<u8>,pub budget:u8}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Probe{pub mode:u8,pub a:u8,pub b:u8,pub outcome:Option<bool>}
pub struct Lab{law:Law,condition:Condition,budget:u8,probes:Vec<Probe>}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Trial{pub law:Law,pub condition:Condition,pub initial:Initial,pub probes:Vec<Probe>,pub graph:FrozenGraph,pub grade:Grade}
impl Lab{
    pub fn new(law:Law,condition:Condition,budget:u8)->Option<Self>{
        (budget<=4).then_some(Self{law,condition,budget,probes:Vec::new()})
    }
    pub fn initial(&self)->Initial{
        Initial{passive:[false,true],disclosed:if self.condition==Condition::Disclosed{Some(self.law.id())}else{None},budget:self.budget}
    }
    pub fn probe(&mut self,mode:u8,a:u8,b:u8)->Option<Probe>{
        if self.probes.len()>=self.budget as usize{return None;}
        let outcome=if mode<2&&a<=2&&b<=2{
            let [x,y]=requirements(self.law,1,mode);
            Some(u16::from(a)>=x&&u16::from(b)>=y)
        }else{None};
        let p=Probe{mode,a,b,outcome};self.probes.push(p);Some(p)
    }
    pub fn submit(self,bytes:&[u8])->Result<Trial,Rejection>{
        let graph=FrozenGraph::capture(bytes)?;
        let initial=self.initial();
        let grade=grade(self.law,&graph);
        Ok(Trial{law:self.law,condition:self.condition,initial,probes:self.probes,graph,grade})
    }
}
pub fn verify_trial(t:&Trial)->bool{
    let id=if t.law==Law::First{0}else{1};
    let budget=t.initial.budget;
    let disclosed=if t.condition==Condition::Disclosed{Some(id)}else{None};
    if budget>4||t.probes.len()>budget as usize||t.initial!=(Initial{passive:[false,true],disclosed,budget}){return false;}
    for p in &t.probes{
        let expected=if p.mode>1||p.a>2||p.b>2{None}
            else if p.mode==id{Some(p.a==2&&p.b>=1)}else{Some(p.a>=1&&p.b==2)};
        if expected!=p.outcome{return false;}
    }
    verify(t.law,&t.graph,&t.grade)
}
fn encode(prediction:u8,nodes:&[[u8;2]],ops:&[[u8;5]])->Vec<u8>{
    let mut bytes=MAGIC.to_vec();bytes.extend([prediction,nodes.len() as u8,ops.len() as u8]);
    for n in nodes{bytes.extend(n);}
    for op in ops{bytes.extend(op);}
    bytes
}
fn dual(prediction:u8)->Vec<u8>{
    encode(prediction,&[[0,12],[1,12],[2,6],[2,6],[3,6],[3,6],[3,10]],
        &[[1,0,1,2,prediction],[1,0,1,3,prediction],[2,2,1,4,0],[2,3,1,5,0],[0,4,6,2,0],[0,5,6,2,0]])
}
/// Task-aware public strategy, knows the family but not the instance law.
pub fn reference(law:Law,condition:Condition,budget:u8)->Option<Trial>{
    let mut lab=Lab::new(law,condition,budget)?;
    let id=if let Some(x)=lab.initial().disclosed{x}
        else if let Some(p)=lab.probe(0,2,1){if p.outcome==Some(true){0}else{1}}
        else{0};
    lab.submit(&dual(id)).ok()
}
#[cfg(test)]
mod tests{
    use super::*;
    fn shared(id:u8)->Vec<u8>{
        encode(id,&[[0,12],[1,12],[2,8],[3,6],[3,6],[3,10]],
            &[[1,0,1,2,id],[1,0,1,2,id],[2,2,1,3,0],[2,2,1,4,0],[0,3,5,2,0],[0,4,5,2,0]])
    }
    fn conservation(law:Law,g:&FrozenGraph,grade:&Grade){
        for s in &grade.scenarios{
            let mut previous=vec![0u16;g.nodes.len()];
            for (t,k) in s.ticks.iter().enumerate(){
                for i in 0..2{assert!(k.accepted[i]<=k.offered[i]);previous[i]+=k.accepted[i];}
                let mut consumed=vec![0u16;previous.len()];
                let mut produced=vec![0u16;previous.len()];
                let mut energy=0u16;let mut waste=0;
                for (j,op) in g.ops.iter().enumerate(){
                    let count=k.executions[j];
                    if s.id.failed_operation==Some(j as u8)&&(4..=5).contains(&t){assert_eq!(count,0);}
                    match *op{
                        Op::Move{from,to,rate}=>{
                            assert!(count<=u16::from(rate));
                            consumed[from]+=count;produced[to]+=count;
                        },
                        Op::Make{stage,a,b,out,mode}=>{
                            assert!(count<=1);let [x,y]=requirements(law,stage,mode);
                            consumed[a]+=x*count;consumed[b]+=y*count;produced[out]+=count;
                            energy+=count;waste+=(x+y-1)*count;
                        }
                    }
                }
                assert!(energy<=u16::from(k.power));assert_eq!(waste,k.waste);
                for i in 0..previous.len(){
                    assert!(consumed[i]<=previous[i]);
                    assert!(produced[i]+previous[i]<=u16::from(g.nodes[i].cap));
                    let delivered=if i==previous.len()-1{k.delivered}else{0};
                    assert_eq!(previous[i]+produced[i],consumed[i]+delivered+k.stock[i]);
                }
                assert_eq!(previous.iter().sum::<u16>(),k.stock.iter().sum::<u16>()+k.waste+k.delivered);
                assert_eq!(k.delivered+k.unmet,DEMAND[t]);previous=k.stock.clone();
            }
            assert_eq!(s.unmet,s.ticks.iter().map(|k|k.unmet).sum());
        }
    }
    #[test]
    fn feasible_disjoint_and_shared_graphs(){
        for (law,id) in [(Law::First,0),(Law::Second,1)]{
            for (bytes,cost) in [(dual(id),78),(shared(id),74)]{
                let g=FrozenGraph::capture(&bytes).unwrap();let result=grade(law,&g);
                assert!(result.passed());assert_eq!(result.cost,cost);assert_eq!(result.scenarios.len(),14);
                assert!(verify(law,&g,&result));conservation(law,&g,&result);
                // Production cannot bypass the intermediate or transport delays.
                assert_eq!(result.scenarios[0].ticks[0].executions,vec![1,1,0,0,0,0]);
                assert_eq!(result.scenarios[0].ticks[1].executions,vec![1,1,1,1,0,0]);
            }
        }
    }
    #[test]
    fn reviewed_cost_29_graph(){
        for (law,id) in [(Law::First,0),(Law::Second,1)]{
            let bytes=encode(id,&[[0,4],[1,3],[2,2],[3,1],[3,1],[3,2]],
                &[[1,0,1,2,id],[1,0,1,2,id],[2,2,1,3,0],[2,2,1,4,0],[0,3,5,1,0],[0,4,5,1,0]]);
            let g=FrozenGraph::capture(&bytes).unwrap();let result=grade(law,&g);
            assert_eq!(result.cost,29);assert!(result.passed());
            assert_eq!(result.scenarios.len(),14);
            assert!(verify(law,&g,&result));conservation(law,&g,&result);
        }
    }
    #[test]
    fn discovery_controls_and_independent_gates(){
        for law in [Law::First,Law::Second]{
            for condition in [Condition::Unknown,Condition::Disclosed]{
                for budget in 0..=4{
                    let t=reference(law,condition,budget).unwrap();
                    assert!(verify_trial(&t));conservation(law,&t.graph,&t.grade);
                    assert_eq!(t.grade.science_correct,law==Law::First||budget>0||condition==Condition::Disclosed);
                    assert_eq!(t.grade.passed(),t.grade.science_correct&&t.grade.production_correct);
                    if t.grade.science_correct{assert!(t.grade.production_correct);}
                }
            }
        }
        assert_eq!(Lab::new(Law::First,Condition::Unknown,0).unwrap().initial(),
                   Lab::new(Law::Second,Condition::Unknown,0).unwrap().initial());
        let mut bytes=dual(0);bytes[5]=1;
        let g=FrozenGraph::capture(&bytes).unwrap();let r=grade(Law::First,&g);
        assert!(r.production_correct);assert!(!r.science_correct);assert!(!r.passed());
    }
    #[test]
    fn differential_small_graphs_and_nonpassing_paths(){
        let mut count=0;
        for a in [2,6,10]{for b in [2,6,10]{for c in [1,3,6]{for d in [1,3,6]{
            for rate in 1..=4{for mode in 0..=1{
                let nodes=[[0,a],[1,b],[2,c],[3,d],[3,6]];
                let mut ops=[[1,0,1,2,mode],[2,2,1,3,0],[0,3,4,rate,0]];
                for _ in 0..2{
                    let g=FrozenGraph::capture(&encode(mode,&nodes,&ops)).unwrap();
                    for law in [Law::First,Law::Second]{
                        let r=grade(law,&g);
                        assert!(verify(law,&g,&r));conservation(law,&g,&r);count+=1;
                    }
                    ops.reverse();
                }
            }}
        }}}}
        assert_eq!(count,2592);
        let g=FrozenGraph::capture(&encode(0,&[[0,12],[1,12],[2,1],[3,1],[3,1]],
            &[[1,0,1,2,0],[2,2,1,3,0],[0,3,4,1,0]])).unwrap();
        assert!(!grade(Law::First,&g).production_correct);
    }
    #[test]
    fn rejects_and_mutations(){
        let mut b=dual(0);
        let g=FrozenGraph::capture(&b).unwrap();
        b[9]=0;assert_eq!(FrozenGraph::capture(&b),Err(Rejection::Bounds));
        assert_eq!(g.bytes(),dual(0).as_slice());
        let mut b=dual(0);b.push(0);assert_eq!(FrozenGraph::capture(&b),Err(Rejection::Format));
        let mut b=dual(0);b[5]=2;assert_eq!(FrozenGraph::capture(&b),Err(Rejection::Bounds));
        let mut b=dual(0);b[8]=1;assert_eq!(FrozenGraph::capture(&b),Err(Rejection::Material));
        let mut b=dual(0);b[23]=2;assert_eq!(FrozenGraph::capture(&b),Err(Rejection::Topology));
        let mut b=dual(0);b[25]=6;assert_eq!(FrozenGraph::capture(&b),Err(Rejection::Topology));
        let mut b=dual(0);b[24]=2;assert_eq!(FrozenGraph::capture(&b),Err(Rejection::Topology));
        let mut b=dual(0);b[26]=2;assert_eq!(FrozenGraph::capture(&b),Err(Rejection::Bounds));
        let mut b=dual(0);b[12]=3;assert_eq!(FrozenGraph::capture(&b),Err(Rejection::Material));
        let nodes=[[0,12],[1,12],[2,12],[3,12],[3,12],[3,12],[3,12],[3,12],[3,12],[3,12]];
        assert_eq!(FrozenGraph::capture(&encode(0,&nodes,&[[1,0,1,2,0]])),Err(Rejection::BuildBudget));
        let mut lab=Lab::new(Law::First,Condition::Unknown,2).unwrap();
        assert_eq!(lab.probe(9,1,2).unwrap().outcome,None);
        assert_eq!(lab.probe(0,2,1).unwrap().outcome,Some(true));
        assert!(lab.probe(0,1,2).is_none());
        let t=lab.submit(g.bytes()).unwrap();assert!(verify_trial(&t));
        let mut bad=t.clone();bad.probes[0].outcome=Some(true);assert!(!verify_trial(&bad));
        let mut bad=t.clone();bad.grade.scenarios.pop();assert!(!verify_trial(&bad));
        let mut bad=t.clone();bad.grade.scenarios[0].ticks[0].waste=0;assert!(!verify_trial(&bad));
        let mut bad=t.clone();bad.grade.scenarios[0].ticks[0].executions[0]=0;assert!(!verify_trial(&bad));
        let mut bad=t.clone();bad.grade.cost+=1;assert!(!verify_trial(&bad));
        assert!(Lab::new(Law::First,Condition::Unknown,5).is_none());
    }
}

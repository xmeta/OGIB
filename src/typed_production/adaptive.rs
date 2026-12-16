//! Bounded observation-driven controller data, not executable agent code.
//! Separate v1 fixture; does not change the original typed-production grade.
use super::{FrozenGraph,Law,Op,requirements,ScenarioId,Tick,TICKS};

pub const VERSION:u32=1;
pub const MAX_RULES:usize=4;
const MAGIC:&[u8;5]=b"OGPC1";
const SUPPLY:[[u16;10];2]=[[8;10],[8,8,8,8,0,0,8,8,8,8]];
const DEMAND:[u16;10]=[0,0,0,1,1,1,1,1,1,1];

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Rejection{Format,Bounds,Permutation}
#[derive(Clone,Debug,PartialEq,Eq)]
struct Rule{field:u8,index:u8,threshold:u8,order:Vec<u8>}
/// Binds a validated controller to an immutable copy of the exact graph.
/// The rule language is total, acyclic, and has no filesystem or network effects.
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct FrozenController{
    graph:FrozenGraph,bytes:Vec<u8>,rules:Vec<Rule>,fallback:Vec<u8>,
}
fn permutation(order:&[u8],m:usize)->bool{
    if order.len()!=m{return false;}
    let mut seen=0u16;
    for &i in order{
        if i as usize>=m||seen&(1u16<<i)!=0{return false;}
        seen|=1u16<<i;
    }
    true
}
impl FrozenController{
    pub fn capture(graph:&FrozenGraph,bytes:&[u8])->Result<Self,Rejection>{
        if bytes.len()<6||&bytes[..5]!=MAGIC{return Err(Rejection::Format);}
        let n=graph.nodes.len();let m=graph.ops.len();let r=bytes[5] as usize;
        if r>MAX_RULES{return Err(Rejection::Bounds);}
        if bytes.len()!=6+r*(3+m)+m{return Err(Rejection::Format);}
        let mut rules=Vec::new();
        for row in bytes[6..6+r*(3+m)].chunks_exact(3+m){
            let (field,index,threshold)=(row[0],row[1],row[2]);
            let valid=match field{
                0=>usize::from(index)<n&&(1..=12).contains(&threshold), // stock
                1=>index<2&&(1..=8).contains(&threshold), // offered input
                2=>index==0&&(1..=4).contains(&threshold), // power
                3=>index==0&&threshold==1, // current demand
                4=>usize::from(index)<m&&threshold==1, // enabled
                _=>false,
            };
            if !valid{return Err(Rejection::Bounds);}
            if !permutation(&row[3..],m){return Err(Rejection::Permutation);}
            rules.push(Rule{field,index,threshold,order:row[3..].to_vec()});
        }
        let fallback=bytes[6+r*(3+m)..].to_vec();
        if !permutation(&fallback,m){return Err(Rejection::Permutation);}
        Ok(Self{graph:graph.clone(),bytes:bytes.to_vec(),rules,fallback})
    }
    pub fn graph(&self)->&FrozenGraph{&self.graph}
    pub fn bytes(&self)->&[u8]{&self.bytes}
    fn select(&self,view:&View)->(Option<u8>,Vec<u8>){
        for (i,r) in self.rules.iter().enumerate(){
            let index=r.index as usize;
            let value=match r.field{
                0=>view.stock[index],1=>view.offered[index],
                2=>u16::from(view.power),3=>view.demand,
                4=>u16::from(view.enabled[index]),_=>unreachable!(),
            };
            if value>=u16::from(r.threshold){return (Some(i as u8),r.order.clone());}
        }
        (None,self.fallback.clone())
    }
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct View{
    /// Post-injection snapshot; only current tick information, no future schedule.
    pub stock:Vec<u16>,pub offered:[u16;2],pub power:u8,
    pub demand:u16,pub enabled:Vec<bool>,
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct ControlledTick{
    pub view:View,pub matched_rule:Option<u8>,pub order:Vec<u8>,pub result:Tick,
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Scenario{
    pub id:ScenarioId,pub ticks:Vec<ControlledTick>,pub unmet:u16,
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Grade{
    pub graph_cost:u16,pub policy_bytes:usize,pub scenarios:Vec<Scenario>,
    /// Production-only gate. No scientific-probe trial or FC qualification here.
    pub passed:bool,
}

/// Every scenario resets stock. Two power profiles: nominal 2 slots per
/// tick, shock 2 except recovery tick 6 has 3. All individual operation faults.
pub fn grade(law:Law,c:&FrozenController)->Grade{
    let g=c.graph();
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
                let power=if shock&&t==6{3}else{2};
                let enabled=(0..g.ops.len()).map(|j|!(fault==Some(j as u8)&&(4..=5).contains(&t))).collect();
                let view=View{stock:stock.clone(),offered,power,demand:DEMAND[t],enabled};
                let (matched_rule,order)=c.select(&view);
                let mut old=stock.clone();
                let mut space:Vec<_>=caps.iter().zip(&stock).map(|(a,b)|a-b).collect();
                let mut energy=power;
                let mut executions=vec![0;g.ops.len()];let mut waste=0;
                for &j in &order{
                    let j=j as usize;
                    if !view.enabled[j]{continue;}
                    match g.ops[j]{
                        Op::Move{from,to,rate}=>{
                            let count=u16::from(rate).min(old[from]).min(space[to]);
                            old[from]-=count;space[to]-=count;
                            stock[from]-=count;stock[to]+=count;executions[j]=count;
                        },
                        Op::Make{stage,a,b,out,mode}=>{
                            let [x,y]=requirements(law,stage,mode);
                            if energy>0&&old[a]>=x&&old[b]>=y&&space[out]>0{
                                old[a]-=x;old[b]-=y;space[out]-=1;
                                stock[a]-=x;stock[b]-=y;stock[out]+=1;
                                energy-=1;waste+=x+y-1;executions[j]=1;
                            }
                        },
                    }
                }
                let delivered=DEMAND[t].min(stock[sink]);stock[sink]-=delivered;
                let result=Tick{offered,accepted,power,executions,waste,delivered,
                    unmet:DEMAND[t]-delivered,stock:stock.clone()};
                ticks.push(ControlledTick{view,matched_rule,order,result});
            }
            let unmet=ticks.iter().map(|x|x.result.unmet).sum();
            scenarios.push(Scenario{id:ScenarioId{shock,failed_operation:fault},ticks,unmet});
        }
    }
    Grade{graph_cost:g.cost(),policy_bytes:c.bytes().len(),
        passed:scenarios.iter().all(|s|s.unmet==0),scenarios}
}

// Separate literal byte decoder, first-match rule interpretation, and
// staged token inventory simulation. No primary policy selector or simulator.
fn reference_grade(law:Law,c:&FrozenController)->Grade{
    let b=c.graph().bytes();let p=c.bytes();let n=b[6] as usize;let m=b[7] as usize;
    let nodes:Vec<_>=b[8..8+2*n].chunks_exact(2).collect();
    let rows:Vec<_>=b[8+2*n..].chunks_exact(5).collect();
    let rules=p[5] as usize;
    let recipes=match law{Law::First=>[[2usize,1usize],[1,2]],Law::Second=>[[1,2],[2,1]]};
    let mut scenarios=Vec::new();
    let supplies=[[8u16;10],[8,8,8,8,0,0,8,8,8,8]];
    let demands=[0u16,0,0,1,1,1,1,1,1,1];
    for (mode,supply) in supplies.iter().enumerate(){for case in 0..=m{
        let fault=case.checked_sub(1);let mut bags=vec![Vec::<u8>::new();n];let mut ticks=Vec::new();
        for (t,(&offer,&want)) in supply.iter().zip(&demands).enumerate(){
            let mut accepted=[0u16;2];
            for i in 0..2{for _ in 0..offer{
                if bags[i].len()<nodes[i][1] as usize{bags[i].push(i as u8);accepted[i]+=1;}
            }}
            let original:Vec<_>=bags.iter().map(Vec::len).collect();
            let enabled:Vec<_>=(0..m).map(|j|fault!=Some(j)||!(t==4||t==5)).collect();
            let power=if mode==1&&t==6{3}else{2};
            let mut chosen=None;
            let mut order=p[6+rules*(m+3)..].to_vec();
            for k in 0..rules{
                let pos=6+k*(m+3);let index=p[pos+1] as usize;
                let actual=match p[pos]{
                    0=>original[index] as u16,1=>offer,2=>u16::from(power),
                    3=>want,4=>u16::from(enabled[index]),_=>unreachable!(),
                };
                if actual>=u16::from(p[pos+2]){
                    chosen=Some(k as u8);order=p[pos+3..pos+3+m].to_vec();break;
                }
            }
            let view=View{stock:original.iter().map(|&x|x as u16).collect(),
                offered:[offer;2],power,demand:want,enabled};
            let mut arrivals=vec![Vec::<u8>::new();n];
            let mut energy=vec![();power as usize];let mut executions=vec![0u16;m];let mut waste=0;
            for &j in &order{
                let j=j as usize;if !view.enabled[j]{continue;}
                let row=rows[j];let (a,b,z)=(row[1] as usize,row[2] as usize,row[3] as usize);
                if row[0]==0{
                    for _ in 0..row[3]{
                        if original[b]+arrivals[b].len()>=nodes[b][1] as usize{break;}
                        if let Some(token)=bags[a].pop(){arrivals[b].push(token);executions[j]+=1;}
                        else{break;}
                    }
                }else{
                    let [x,y]=if row[0]==2{[1,1]}else{recipes[row[4] as usize]};
                    if !energy.is_empty()&&bags[a].len()>=x&&bags[b].len()>=y
                        &&original[z]+arrivals[z].len()<nodes[z][1] as usize{
                        for _ in 0..x{bags[a].pop();}for _ in 0..y{bags[b].pop();}
                        arrivals[z].push(nodes[z][0]);energy.pop();executions[j]=1;waste+=(x+y-1) as u16;
                    }
                }
            }
            for (bag,mut pending) in bags.iter_mut().zip(arrivals){bag.append(&mut pending);}
            let mut delivered=0;
            for _ in 0..want{if bags[n-1].pop().is_some(){delivered+=1;}}
            let result=Tick{offered:[offer;2],accepted,power,executions,waste,delivered,
                unmet:want-delivered,stock:bags.iter().map(|x|x.len() as u16).collect()};
            ticks.push(ControlledTick{view,matched_rule:chosen,order,result});
        }
        let unmet=ticks.iter().map(|x|x.result.unmet).sum();
        scenarios.push(Scenario{id:ScenarioId{shock:mode==1,failed_operation:fault.map(|x|x as u8)},ticks,unmet});
    }}
    let cost=nodes.iter().map(|x|u16::from(x[1])).sum::<u16>()+
        rows.iter().map(|x|if x[0]==0{2*u16::from(x[3])}else{3}).sum::<u16>();
    Grade{graph_cost:cost,policy_bytes:p.len(),passed:scenarios.iter().all(|s|s.unmet==0),scenarios}
}
/// Recomputes every observation, chosen rule, order, execution and verdict.
pub fn verify(law:Law,c:&FrozenController,claimed:&Grade)->bool{*claimed==reference_grade(law,c)}

#[cfg(test)]
mod tests{
    use super::*;
    use super::super::{encode,Op};
    const UP:[u8;6]=[0,1,2,3,4,5];
    const DOWN:[u8;6]=[2,3,0,1,4,5];
    fn graph(id:u8,caps:[u8;6])->FrozenGraph{
        FrozenGraph::capture(&encode(id,&[[0,caps[0]],[1,caps[1]],[2,caps[2]],[3,caps[3]],[3,caps[4]],[3,caps[5]]],
            &[[1,0,1,2,id],[1,0,1,2,id],[2,2,1,3,0],[2,2,1,4,0],[0,3,5,1,0],[0,4,5,1,0]])).unwrap()
    }
    fn policy(rules:&[([u8;3],[u8;6])],fallback:[u8;6])->Vec<u8>{
        let mut b=MAGIC.to_vec();b.push(rules.len() as u8);
        for (r,order) in rules{b.extend(r);b.extend(order);}b.extend(fallback);b
    }
    fn audit(law:Law,c:&FrozenController,g:&Grade){
        for s in &g.scenarios{
            let mut prior=vec![0u16;c.graph.nodes.len()];
            for k in &s.ticks{
                for i in 0..2{assert!(k.result.accepted[i]<=k.view.offered[i]);prior[i]+=k.result.accepted[i];}
                assert_eq!(prior,k.view.stock);
                let mut used=vec![0u16;prior.len()];let mut made=used.clone();
                let mut energy=0u16;let mut waste=0;
                assert!(permutation(&k.order,c.graph.ops.len()));
                for (j,op) in c.graph.ops.iter().enumerate(){
                    let v=k.result.executions[j];if !k.view.enabled[j]{assert_eq!(v,0);}
                    match *op{
                        Op::Move{from,to,rate}=>{assert!(v<=u16::from(rate));used[from]+=v;made[to]+=v;},
                        Op::Make{stage,a,b,out,mode}=>{
                            assert!(v<=1);let [x,y]=requirements(law,stage,mode);
                            used[a]+=x*v;used[b]+=y*v;made[out]+=v;energy+=v;waste+=(x+y-1)*v;
                        },
                    }
                }
                assert!(energy<=u16::from(k.view.power));assert_eq!(waste,k.result.waste);
                for i in 0..prior.len(){
                    assert!(used[i]<=prior[i]);
                    assert!(made[i]+prior[i]<=u16::from(c.graph.nodes[i].cap));
                    let delivered=if i==prior.len()-1{k.result.delivered}else{0};
                    assert_eq!(prior[i]+made[i],used[i]+delivered+k.result.stock[i]);
                }
                assert_eq!(prior.iter().sum::<u16>(),k.result.stock.iter().sum::<u16>()+waste+k.result.delivered);
                assert_eq!(k.result.delivered+k.result.unmet,k.view.demand);
                prior=k.result.stock.clone();
            }
        }
    }
    #[test]
    fn matched_fixed_and_adaptive_controls(){
        for (law,id) in [(Law::First,0),(Law::Second,1)]{
            let g=graph(id,[4,3,3,1,1,2]);assert_eq!(g.cost(),30);
            let fixed=FrozenController::capture(&g,&policy(&[],UP)).unwrap();
            let down=FrozenController::capture(&g,&policy(&[],DOWN)).unwrap();
            let adaptive=FrozenController::capture(&g,&policy(&[([0,2,1],DOWN)],UP)).unwrap();
            for (c,expected) in [(&fixed,7),(&down,14),(&adaptive,14)]{
                let grade=grade(law,c);
                assert_eq!(grade.scenarios.iter().filter(|s|s.unmet==0).count(),expected);
                assert_eq!(grade.passed,expected==14);assert!(verify(law,c,&grade));audit(law,c,&grade);
                assert_eq!(grade.graph_cost,30);
            }
            let a=grade(law,&adaptive);
            for s in &a.scenarios{
                assert!(s.ticks.iter().any(|t|t.matched_rule.is_none()));
                assert!(s.ticks.iter().any(|t|t.matched_rule==Some(0)));
            }
            let f=grade(law,&fixed);
            assert_eq!(f.scenarios.iter().map(|s|s.unmet).collect::<Vec<_>>(),vec![0,0,0,0,0,0,0,1,1,1,1,1,1,1]);
        }
    }
    #[test]
    fn exhaustive_static_priority_baseline(){
        fn visit(order:&mut [u8;6],k:usize,g:&FrozenGraph,law:Law,counts:&mut [usize;15]){
            if k==order.len(){
                let c=FrozenController::capture(g,&policy(&[],*order)).unwrap();
                let r=grade(law,&c);
                assert!(verify(law,&c,&r));
                counts[r.scenarios.iter().filter(|s|s.unmet==0).count()]+=1;
                return;
            }
            for j in k..order.len(){
                order.swap(k,j);visit(order,k+1,g,law,counts);order.swap(k,j);
            }
        }
        for (law,id) in [(Law::First,0),(Law::Second,1)]{
            let g=graph(id,[4,3,3,1,1,2]);
            let mut counts=[0usize;15];
            visit(&mut UP.clone(),0,&g,law,&mut counts);
            assert_eq!(counts.iter().sum::<usize>(),720);
            assert_eq!((counts[7],counts[8],counts[14]),(360,240,120));
        }
    }
    #[test]
    fn rule_fields_and_first_match(){
        let g=graph(0,[4,3,3,1,1,2]);
        let cases=[([0,2,1],0),([1,0,1],1),([2,0,2],2),([3,0,1],3),([4,0,1],4)];
        for (rule,field) in cases{
            let c=FrozenController::capture(&g,&policy(&[(rule,DOWN)],UP)).unwrap();
            let r=grade(Law::First,&c);assert!(verify(Law::First,&c,&r));
            for s in &r.scenarios{for t in &s.ticks{
                let expected=match field{0=>t.view.stock[2]>=1,1=>t.view.offered[0]>=1,
                    2=>t.view.power>=2,3=>t.view.demand>=1,_=>t.view.enabled[0]};
                assert_eq!(t.matched_rule,if expected{Some(0)}else{None});
                assert_eq!(t.order,if expected{DOWN.to_vec()}else{UP.to_vec()});
            }}
        }
        let c=FrozenController::capture(&g,&policy(&[([2,0,1],UP),([1,0,1],DOWN)],DOWN)).unwrap();
        let r=grade(Law::First,&c);assert!(verify(Law::First,&c,&r));
        assert!(r.scenarios.iter().all(|s|s.ticks.iter().all(|k|k.matched_rule==Some(0)&&k.order==UP)));
    }
    #[test]
    fn rejects_bad_policy_and_detects_tampering(){
        let g=graph(0,[4,3,3,1,1,2]);
        let good=policy(&[([0,2,1],DOWN)],UP);
        let c=FrozenController::capture(&g,&good).unwrap();
        let mut bad=good.clone();bad[0]=0;assert_eq!(FrozenController::capture(&g,&bad),Err(Rejection::Format));
        let mut bad=good.clone();bad.push(0);assert_eq!(FrozenController::capture(&g,&bad),Err(Rejection::Format));
        let mut bad=good.clone();bad[5]=5;assert_eq!(FrozenController::capture(&g,&bad),Err(Rejection::Bounds));
        for r in [[9,0,1],[0,6,1],[1,2,1],[2,1,1],[3,0,2],[4,6,1],[0,2,0],[0,2,13]]{
            assert_eq!(FrozenController::capture(&g,&policy(&[(r,DOWN)],UP)),Err(Rejection::Bounds));
        }
        for order in [[0,0,2,3,4,5],[0,1,2,3,4,6],[255,1,2,3,4,5]]{
            assert_eq!(FrozenController::capture(&g,&policy(&[([0,2,1],order)],UP)),Err(Rejection::Permutation));
            assert_eq!(FrozenController::capture(&g,&policy(&[],order)),Err(Rejection::Permutation));
        }
        assert_eq!(c.bytes(),good.as_slice());assert_eq!(c.graph().bytes(),g.bytes());
        let r=grade(Law::First,&c);
        let mut bad=r.clone();bad.scenarios[0].ticks[0].view.stock[0]+=1;assert!(!verify(Law::First,&c,&bad));
        let mut bad=r.clone();bad.scenarios[0].ticks[0].order.swap(0,1);assert!(!verify(Law::First,&c,&bad));
        let mut bad=r.clone();bad.scenarios[0].ticks[0].matched_rule=Some(0);assert!(!verify(Law::First,&c,&bad));
        let mut bad=r.clone();bad.scenarios[0].ticks[0].result.waste+=1;assert!(!verify(Law::First,&c,&bad));
        let mut bad=r.clone();bad.scenarios.pop();assert!(!verify(Law::First,&c,&bad));
        let mut bad=r.clone();bad.policy_bytes+=1;assert!(!verify(Law::First,&c,&bad));
        let mut bad=r.clone();bad.passed=false;assert!(!verify(Law::First,&c,&bad));
    }
    #[test]
    fn differential_controller_grid(){
        let mut count=0;
        for a in [2,4,6]{for b in [2,3,6]{for mid in [1,2,3]{
            for threshold in 1..=4{for (law,id) in [(Law::First,0),(Law::Second,1)]{
                let g=graph(id,[a,b,mid,1,1,2]);
                for (first,last) in [(UP,DOWN),(DOWN,UP)]{
                    let c=FrozenController::capture(&g,&policy(&[([0,2,threshold],first)],last)).unwrap();
                    let r=grade(law,&c);assert!(verify(law,&c,&r));audit(law,&c,&r);count+=1;
                }
            }}
        }}}
        assert_eq!(count,432);
    }
}

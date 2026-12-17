//! Public resource-flow engineering pilot; no external code execution.
pub const VERSION:u32=1;
pub const MAX_NODES:usize=8;
pub const MAX_EDGES:usize=16;
pub const BUILD_BUDGET:u16=64;
pub const TICKS:usize=8;
const MAGIC:&[u8;5]=b"OGPN1";
const SUPPLY:[[u16;TICKS];2]=[[4;8],[4,4,0,0,6,6,4,4]];
const DEMAND:[u16;TICKS]=[0,0,2,3,3,3,3,3];

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Edge{pub from:u8,pub to:u8,pub rate:u8}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub enum Rejection{Format,Bounds,Topology,BuildBudget}

/// Exact immutable copy of a validated ordered DAG and its capacities.
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct FrozenNetwork(Vec<u8>);
impl FrozenNetwork{
    pub fn capture(bytes:&[u8])->Result<Self,Rejection>{
        if bytes.len()<7||&bytes[..5]!=MAGIC{return Err(Rejection::Format);}
        let (n,m)=(usize::from(bytes[5]),usize::from(bytes[6]));
        if !(3..=MAX_NODES).contains(&n)||!(1..=MAX_EDGES).contains(&m){return Err(Rejection::Bounds);}
        if bytes.len()!=7+n+3*m{return Err(Rejection::Format);}
        if bytes[7..7+n].iter().any(|&x|!(1..=12).contains(&x)){
            return Err(Rejection::Bounds);
        }
        let mut seen=[[false;MAX_NODES];MAX_NODES];
        for e in bytes[7+n..].chunks_exact(3){
            let (a,b)=(usize::from(e[0]),usize::from(e[1]));
            if !(1..=4).contains(&e[2]){return Err(Rejection::Bounds);}
            if a>=b||b>=n||(a==0&&b==n-1)||seen[a][b]{return Err(Rejection::Topology);}
            seen[a][b]=true;
        }
        let result=Self(bytes.to_vec());
        if result.cost()>BUILD_BUDGET{return Err(Rejection::BuildBudget);}
        Ok(result)
    }
    pub fn bytes(&self)->&[u8]{&self.0}
    pub fn capacities(&self)->&[u8]{&self.0[7..7+usize::from(self.0[5])]}
    pub fn edges(&self)->impl Iterator<Item=Edge>+'_ {
        self.0[7+usize::from(self.0[5])..].chunks_exact(3)
            .map(|e|Edge{from:e[0],to:e[1],rate:e[2]})
    }
    pub fn cost(&self)->u16{
        self.capacities().iter().map(|&c|u16::from(c)).sum::<u16>()
            +2*self.edges().map(|e|u16::from(e.rate)).sum::<u16>()
    }
}

#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct ScenarioId{pub supply_shock:bool,pub failed_edge:Option<u8>}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Tick{
    pub offered:u16,pub accepted:u16,pub flows:Vec<u16>,
    pub demand:u16,pub delivered:u16,pub unmet:u16,pub stock:Vec<u16>,
}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Scenario{pub id:ScenarioId,pub ticks:Vec<Tick>,pub unmet:u16}
#[derive(Clone,Debug,PartialEq,Eq)]
pub struct Grade{pub cost:u16,pub scenarios:Vec<Scenario>,pub passed:bool}

/// Fixed causal scheduler: reserve from a post-injection snapshot, in artifact
/// edge order. Incoming units cannot depart on another edge in the same tick;
/// outgoing transfers do not free destination reservation space until next tick.
pub fn grade(network:&FrozenNetwork)->Grade{
    grade_profile(network,&SUPPLY,&DEMAND)
}
pub(crate) fn grade_profile(network:&FrozenNetwork,supply:&[[u16;TICKS];2],demands:&[u16;TICKS])->Grade{
    let caps:Vec<u16>=network.capacities().iter().map(|&c|u16::from(c)).collect();
    let edges:Vec<_>=network.edges().collect();
    let sink=caps.len()-1;
    let mut scenarios=Vec::new();
    for shock in [false,true]{
        for fault in std::iter::once(None).chain((0..edges.len() as u8).map(Some)){
            let id=ScenarioId{supply_shock:shock,failed_edge:fault};
            let mut stock=vec![0u16;caps.len()];
            let mut ticks=Vec::new();
            let mut total_unmet=0;
            for t in 0..TICKS{
                let offered=supply[usize::from(shock)][t];
                let accepted=offered.min(caps[0]-stock[0]);
                stock[0]+=accepted;
                let mut available=stock.clone();
                let mut space:Vec<_>=caps.iter().zip(&stock).map(|(c,s)|c-s).collect();
                let mut flows=Vec::new();
                for (j,e) in edges.iter().enumerate(){
                    let (a,b)=(usize::from(e.from),usize::from(e.to));
                    let rate=if fault==Some(j as u8)&&(3..=4).contains(&t){0}else{u16::from(e.rate)};
                    let flow=rate.min(available[a]).min(space[b]);
                    available[a]-=flow;space[b]-=flow;
                    stock[a]-=flow;stock[b]+=flow;flows.push(flow);
                }
                let demand=demands[t];
                let delivered=demand.min(stock[sink]);
                stock[sink]-=delivered;
                let unmet=demand-delivered;
                total_unmet+=unmet;
                ticks.push(Tick{offered,accepted,flows,demand,delivered,unmet,stock:stock.clone()});
            }
            scenarios.push(Scenario{id,ticks,unmet:total_unmet});
        }
    }
    Grade{cost:network.cost(),passed:scenarios.iter().all(|s|s.unmet==0),scenarios}
}

// Separate unit-token implementation, from the declared scheduler contract.
// Old inventory tokens may move once; newly arrived tokens are staged in a
// separate vector. Receiver capacity is reserved from the original snapshot.
// Does not call grade(), or use the primary simulator's min/delta flow logic.
fn reference_grade(network:&FrozenNetwork)->Grade{
    reference_profile(network,&[[4;8],[4,4,0,0,6,6,4,4]],&[0,0,2,3,3,3,3,3])
}
pub(crate) fn reference_profile(network:&FrozenNetwork,supplies:&[[u16;TICKS];2],demands:&[u16;TICKS])->Grade{
    let bytes=network.bytes();
    let (n,m)=(bytes[5] as usize,bytes[6] as usize);
    let caps=&bytes[7..7+n];
    let rows:Vec<_>=bytes[7+n..].chunks_exact(3).collect();
    let mut scenarios=Vec::new();
    for (mode,supply) in supplies.iter().enumerate(){
        for case in 0..=m{
            let fault=case.checked_sub(1);
            let mut stored=vec![0u16;n];
            let mut ticks=Vec::new();
            for (t,(&offered,&demand)) in supply.iter().zip(demands).enumerate(){
                let mut accepted=0;
                for _ in 0..offered{
                    if stored[0]<u16::from(caps[0]){stored[0]+=1;accepted+=1;}
                }
                let original=stored.clone();
                let mut arriving=vec![0u16;n];
                let mut flows=vec![0u16;m];
                for (j,e) in rows.iter().enumerate(){
                    if fault==Some(j)&&(t==3||t==4){continue;}
                    let (a,b)=(e[0] as usize,e[1] as usize);
                    for _ in 0..e[2]{
                        if stored[a]>0&&original[b]+arriving[b]<u16::from(caps[b]){
                            stored[a]-=1;arriving[b]+=1;flows[j]+=1;
                        }
                    }
                }
                for (value,incoming) in stored.iter_mut().zip(arriving){*value+=incoming;}
                let mut delivered=0;
                for _ in 0..demand{
                    if stored[n-1]>0{stored[n-1]-=1;delivered+=1;}
                }
                ticks.push(Tick{offered,accepted,flows,demand,delivered,
                    unmet:demand-delivered,stock:stored.clone()});
            }
            let unmet=ticks.iter().map(|t|t.unmet).sum();
            scenarios.push(Scenario{id:ScenarioId{supply_shock:mode==1,failed_edge:fault.map(|j|j as u8)},ticks,unmet});
        }
    }
    let cost=caps.iter().map(|&x|u16::from(x)).sum::<u16>()
        +rows.iter().map(|e|2*u16::from(e[2])).sum::<u16>();
    Grade{cost,passed:scenarios.iter().all(|s|s.unmet==0),scenarios}
}

/// Verify complete ordered scenarios, all ticks, totals, build cost and verdict.
/// Consistency against another implementation, not provenance or attestation.
pub fn verify(network:&FrozenNetwork,claimed:&Grade)->bool{
    *claimed==reference_grade(network)
}

#[cfg(test)]
mod tests{
    use super::*;
    fn make(caps:&[u8],edges:&[[u8;3]])->Vec<u8>{
        let mut b=MAGIC.to_vec();b.extend([caps.len() as u8,edges.len() as u8]);b.extend(caps);
        for e in edges{b.extend(e);}b
    }
    fn dual()->Vec<u8>{make(&[8,4,4,8],&[[0,1,3],[0,2,3],[1,3,3],[2,3,3]])}
    fn check_conservation(network:&FrozenNetwork,g:&Grade){
        let caps=network.capacities();
        let edges:Vec<_>=network.edges().collect();
        for s in &g.scenarios{
            let mut previous=vec![0u16;caps.len()];
            for (t,k) in s.ticks.iter().enumerate(){
                let mut incoming=vec![0u16;caps.len()];
                let mut outgoing=vec![0u16;caps.len()];
                assert!(k.accepted<=k.offered);
                assert!(k.accepted+previous[0]<=u16::from(caps[0]));
                previous[0]+=k.accepted;
                for (j,(e,&flow)) in edges.iter().zip(&k.flows).enumerate(){
                    assert!(flow<=u16::from(e.rate));
                    if s.id.failed_edge==Some(j as u8)&&(3..=4).contains(&t){assert_eq!(flow,0);}
                    incoming[e.to as usize]+=flow;
                    outgoing[e.from as usize]+=flow;
                }
                for i in 0..caps.len(){
                    assert!(outgoing[i]<=previous[i]);
                    assert!(incoming[i]+previous[i]<=u16::from(caps[i]));
                    let before=previous[i]+incoming[i]-outgoing[i];
                    let consumed=if i==caps.len()-1{k.delivered}else{0};
                    assert_eq!(k.stock[i]+consumed,before);
                    assert!(k.stock[i]<=u16::from(caps[i]));
                }
                assert_eq!(k.delivered+k.unmet,k.demand);
                previous=k.stock.clone();
            }
            assert_eq!(s.unmet,s.ticks.iter().map(|t|t.unmet).sum());
        }
    }
    #[test]
    fn alternate_topologies_and_fault_recovery(){
        for (b,cost,cases) in [(dual(),48,10),
            (make(&[4,4,4,8],&[[0,1,3],[0,2,3],[1,3,3],[2,3,3]]),44,10),
            (make(&[8,4,4,4,8],&[[0,1,2],[0,2,2],[0,3,2],[1,4,2],[2,4,2],[3,4,2]]),52,14)]{
            let f=FrozenNetwork::capture(&b).unwrap();
            let g=grade(&f);
            assert!(g.passed);assert_eq!(g.cost,cost);assert_eq!(g.scenarios.len(),cases);
            assert!(verify(&f,&g));check_conservation(&f,&g);
        }
        let f=FrozenNetwork::capture(&make(&[8,6,8],&[[0,1,4],[1,2,4]])).unwrap();
        let g=grade(&f);
        assert!(!g.passed);
        assert_eq!(g.scenarios.iter().map(|s|s.unmet).collect::<Vec<_>>(),vec![0,1,2,0,3,2]);
        assert!(verify(&f,&g));check_conservation(&f,&g);
    }
    #[test]
    fn validate_freeze_and_reject_mutations(){
        let mut b=dual();let f=FrozenNetwork::capture(&b).unwrap();
        b[7]=0;assert_eq!(FrozenNetwork::capture(&b),Err(Rejection::Bounds));
        assert_eq!(f.bytes(),dual().as_slice());
        let mut b=dual();b.push(0);assert_eq!(FrozenNetwork::capture(&b),Err(Rejection::Format));
        let mut b=dual();b[0]=0;assert_eq!(FrozenNetwork::capture(&b),Err(Rejection::Format));
        let mut b=dual();b[5]=9;assert_eq!(FrozenNetwork::capture(&b),Err(Rejection::Bounds));
        let mut b=dual();b[6]=17;assert_eq!(FrozenNetwork::capture(&b),Err(Rejection::Bounds));
        let mut b=dual();b[13]=0;assert_eq!(FrozenNetwork::capture(&b),Err(Rejection::Bounds));
        for e in [[[0,3,2],[0,1,2]],[[0,1,2],[0,1,1]],[[2,1,2],[0,1,2]],
                  [[1,1,2],[0,1,2]],[[0,4,2],[0,1,2]],[[255,1,2],[0,1,2]]]{
            assert_eq!(FrozenNetwork::capture(&make(&[4;4],&e)),Err(Rejection::Topology));
        }
        assert_eq!(FrozenNetwork::capture(&make(&[12;8],&[[0,1,1]])),Err(Rejection::BuildBudget));
        let g=grade(&f);
        let mut bad=g.clone();bad.scenarios.pop();assert!(!verify(&f,&bad));
        let mut bad=g.clone();bad.scenarios.swap(0,1);assert!(!verify(&f,&bad));
        let mut bad=g.clone();bad.passed=false;assert!(!verify(&f,&bad));
        let mut bad=g.clone();bad.cost+=1;assert!(!verify(&f,&bad));
        let mut bad=g.clone();bad.scenarios[0].ticks[0].stock[0]+=1;assert!(!verify(&f,&bad));
        let mut bad=g.clone();bad.scenarios[0].ticks[0].flows[0]=0;assert!(!verify(&f,&bad));
        let mut bad=g.clone();bad.scenarios[0].ticks[0].accepted=0;assert!(!verify(&f,&bad));
    }
    #[test]
    fn exhaustive_small_chain_differential(){
        let mut count=0;
        for a in [2,4,8]{for b in [2,4,8]{for c in [2,4,8]{
            for x in 1..=4{for y in 1..=4{
                let mut e=[[0,1,x],[1,2,y]];
                for _ in 0..2{
                    let f=FrozenNetwork::capture(&make(&[a,b,c],&e)).unwrap();
                    let g=grade(&f);
                    assert!(verify(&f,&g));check_conservation(&f,&g);
                    e.reverse();count+=1;
                }
            }}
        }}}
        assert_eq!(count,864);
    }
    #[test]
    fn edge_order_is_a_real_control_and_no_same_tick_forwarding(){
        let b=make(&[4,4,4,4],&[[0,1,4],[0,2,4],[1,3,4],[2,3,4]]);
        let f=FrozenNetwork::capture(&b).unwrap();
        let g=grade(&f);
        assert_eq!(g.scenarios[0].ticks[0].flows,vec![4,0,0,0]);
        assert_eq!(g.scenarios[0].ticks[0].stock,vec![0,4,0,0]);
        let rev=FrozenNetwork::capture(&make(&[4;4],&[[0,2,4],[0,1,4],[1,3,4],[2,3,4]])).unwrap();
        let h=grade(&rev);
        assert_eq!(h.scenarios[0].ticks[0].stock,vec![0,0,4,0]);
        assert!(verify(&f,&g));assert!(verify(&rev,&h));
        check_conservation(&f,&g);check_conservation(&rev,&h);
    }
}

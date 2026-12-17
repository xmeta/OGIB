//! Public D5 calibration using the existing dynamic logistics simulator.
//! New site constraints and load profiles do not change production-network v1.
use crate::production_network::{self as network, FrozenNetwork, Grade, TICKS};

pub const VERSION: u32 = 1;
pub const NODES: usize = 5;
pub const MAX_ARTIFACT: usize = 7 + NODES + 3 * network::MAX_EDGES;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Site {
    pub blocked: u8,
    pub load: u8,
}
impl Site {
    pub fn new(blocked: u8, load: u8) -> Option<Self> {
        (matches!(blocked,1..=3) && load<=1).then_some(Self{blocked,load})
    }
    fn valid(self) -> bool { Self::new(self.blocked,self.load).is_some() }
    pub fn budget(self) -> u16 { if self.load==0 {46} else {54} }
    pub fn supply(self) -> [[u16;TICKS];2] {
        if self.load==0 { [[4;8],[4,4,0,0,6,6,4,4]] }
        else { [[6;8],[6,6,0,0,8,8,6,6]] }
    }
    pub fn demand(self) -> [u16;TICKS] {
        if self.load==0 {[0,0,2,3,3,3,3,3]} else {[0,0,3,4,4,4,4,4]}
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Rejection { Format, Bounds, Topology, BuildBudget, Site }
impl Rejection {
    pub fn name(self) -> &'static str {
        match self {
            Self::Format=>"format", Self::Bounds=>"bounds", Self::Topology=>"topology",
            Self::BuildBudget=>"build_budget", Self::Site=>"site",
        }
    }
}
impl From<network::Rejection> for Rejection {
    fn from(e: network::Rejection) -> Self {
        match e {
            network::Rejection::Format=>Self::Format, network::Rejection::Bounds=>Self::Bounds,
            network::Rejection::Topology=>Self::Topology, network::Rejection::BuildBudget=>Self::BuildBudget,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Submission {
    site: Site,
    network: FrozenNetwork,
}
impl Submission {
    pub fn capture(site: Site, raw: &[u8]) -> Result<Self, Rejection> {
        if !site.valid() {return Err(Rejection::Site);}
        if raw.len()>MAX_ARTIFACT {return Err(Rejection::Format);}
        let network=FrozenNetwork::capture(raw)?;
        if network.capacities().len()!=NODES {return Err(Rejection::Site);}
        // The unavailable plot still occupies one unit of infrastructure,
        // but cannot be used for storage or any incoming/outgoing link.
        if network.capacities()[site.blocked as usize]!=1 ||
            network.edges().any(|e|e.from==site.blocked || e.to==site.blocked) {
            return Err(Rejection::Site);
        }
        if network.cost()>site.budget(){return Err(Rejection::BuildBudget);}
        Ok(Self{site,network})
    }
    pub fn bytes(&self)->&[u8]{self.network.bytes()}
    pub fn grade(&self)->Grade{
        network::grade_profile(&self.network,&self.site.supply(),&self.site.demand())
    }
    pub fn verify(&self,claimed:&Grade)->bool{
        *claimed==network::reference_profile(&self.network,&self.site.supply(),&self.site.demand())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn design(site:Site,alternate:bool)->Vec<u8>{
        let nodes:Vec<_>=(1..=3).filter(|&n|n!=site.blocked).collect();
        let (a,b)=(nodes[0],nodes[1]);
        let mut caps=if site.load==0 {[4,1,1,1,8]}else{[6,1,1,1,10]};
        let (x,y)=match (site.load,alternate){(0,false)=>(4,4),(0,true)=>(5,3),(1,false)=>(5,6),_=>(6,5)};
        caps[a as usize]=x;caps[b as usize]=y;
        let mut raw=b"OGPN1".to_vec();raw.extend([5,4]);raw.extend(caps);
        for e in [[0,a,3],[0,b,3],[a,4,3],[b,4,3]]{raw.extend(e);}
        raw
    }
    #[test]
    fn site_variation_alternatives_and_immutable_submission(){
        for blocked in 1..=3 {for load in 0..=1{
            let site=Site::new(blocked,load).unwrap();
            for alternate in [false,true]{
                let mut bytes=design(site,alternate);
                let submission=Submission::capture(site,&bytes).unwrap();
                let g=submission.grade();
                assert!(g.passed);assert!(submission.verify(&g));
                if load==0 {
                    assert_eq!(g,network::grade(&FrozenNetwork::capture(submission.bytes()).unwrap()));
                }
                assert_eq!(g.scenarios.len(),10);
                bytes[7]=0;assert_ne!(submission.bytes(),bytes);
                let mut bad=g.clone();bad.scenarios[0].ticks[0].stock[0]+=1;
                assert!(!submission.verify(&bad));
                for other in 1..=3{
                    if other!=blocked{
                        assert_eq!(Submission::capture(Site::new(other,load).unwrap(),submission.bytes()),Err(Rejection::Site));
                    }
                }
            }
        }}
    }
    #[test]
    fn constraints_and_invalid_site(){
        assert!(Site::new(0,0).is_none());assert!(Site::new(4,0).is_none());assert!(Site::new(1,2).is_none());
        let site=Site::new(3,0).unwrap();
        let mut bytes=design(site,false);
        bytes[7+4]+=2;assert_eq!(Submission::capture(site,&bytes),Err(Rejection::BuildBudget));
        bytes=design(site,false);bytes[7+3]=2;
        assert_eq!(Submission::capture(site,&bytes),Err(Rejection::Site));
        assert_eq!(Submission::capture(site,b"16"),Err(Rejection::Format));
        let bytes=design(site,false);
        assert_eq!(Submission::capture(Site{blocked:255,load:0},&bytes),Err(Rejection::Site));
        assert_eq!(Submission::capture(site,&bytes[..bytes.len()-1]),Err(Rejection::Format));
    }
}

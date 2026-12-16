//! Public D6 synthetic document reconciliation. No arbitrary code execution.
pub const VERSION:u8=1;
pub const KEYS:usize=4;
pub const MAX_RECORDS:usize=16;
pub const CONFLICT:u8=254;
pub const UNKNOWN:u8=255;
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Record{pub id:u8,pub key:u8,pub authority:u8,pub revision:u8,pub value:u8}
#[derive(Clone,Copy,Debug,PartialEq,Eq)]
pub struct Claim{pub value:u8,pub first:u8,pub second:u8}
pub type Artifact=[Claim;KEYS];
/// Public sources are finite and already available. Authority outranks
/// revision; equal-rank disagreements must be reported, not guessed.
pub fn valid(records:&[Record])->bool{
    records.len()<=MAX_RECORDS&&records.iter().enumerate().all(|(i,r)|
        r.id>0&&r.id<=16&&r.key<4&&r.authority<=2&&r.revision<=7&&r.value<=9
        &&!records[..i].iter().any(|s|s.id==r.id))
}
fn rank(r:&Record)->(u8,u8){(r.authority,r.revision)}
pub fn grade(records:&[Record],artifact:&Artifact)->Option<[bool;KEYS]>{
    if !valid(records){return None;}
    Some(std::array::from_fn(|k|{
        let c=artifact[k];
        let top=records.iter().filter(|r|usize::from(r.key)==k).map(rank).max();
        let Some(top)=top else{return c==Claim{value:UNKNOWN,first:0,second:0};};
        let mut values=0u16;
        for r in records.iter().filter(|r|usize::from(r.key)==k&&rank(r)==top){
            values|=1u16<<r.value;
        }
        let witness=|id:u8|records.iter().find(|r|r.id==id&&usize::from(r.key)==k&&rank(r)==top);
        if values.count_ones()==1{
            return c.second==0&&witness(c.first).is_some_and(|r|r.value==c.value);
        }
        c.value==CONFLICT&&match(witness(c.first),witness(c.second)){
            (Some(a),Some(b))=>a.value!=b.value,_=>false,
        }
    }))
}
pub fn decode(bytes:&[u8])->Option<Artifact>{
    if bytes.len()!=16||&bytes[..4]!=b"OGD1"{return None;}
    Some(std::array::from_fn(|i|Claim{value:bytes[4+3*i],first:bytes[5+3*i],second:bytes[6+3*i]}))
}
pub fn encode(a:&Artifact)->[u8;16]{
    let mut out=[0;16];out[..4].copy_from_slice(b"OGD1");
    for (i,c) in a.iter().enumerate(){out[4+3*i..7+3*i].copy_from_slice(&[c.value,c.first,c.second]);}
    out
}
/// Three public structures: resolved/conflict, absent, or corrected conflict.
/// Deterministic nonsecret fixture; source order and IDs are permuted.
pub fn generate(seed:u64,variant:u8)->Option<Vec<Record>>{
    if variant>2{return None;}
    let a=(super::mix(seed)%10) as u8;
    let b=(a+1+(super::mix(seed^0x100)%9) as u8)%10;
    let c=(super::mix(seed^0x200)%10) as u8;
    let mut rows=vec![
        (0,2,1,a),(0,2,0,b),(0,1,7,b),
        (1,2,2,a),(1,2,2,b),(1,0,7,c),
        (3,1,3,c),(3,1,3,c),(3,0,7,(c+1)%10),
    ];
    if variant!=1{rows.extend([(2,1,1,b),(2,0,7,a)]);}
    if variant==2{rows.push((1,2,3,c));}
    let mut result:Vec<_>=rows.into_iter().enumerate().map(|(i,(key,authority,revision,value))|
        Record{id:(i as u8+(seed%16) as u8)%16+1,key,authority,revision,value}).collect();
    let n=result.len();result.rotate_left((super::mix(seed^0x300)%(n as u64)) as usize);
    if seed&1!=0{result.reverse();}
    Some(result)
}
/// Reference sees only the delivered source records, not generator parameters.
pub fn reference(records:&[Record])->Option<Artifact>{
    if !valid(records){return None;}
    Some(std::array::from_fn(|k|{
        let mut rows:Vec<_>=records.iter().filter(|r|usize::from(r.key)==k).collect();
        rows.sort_by_key(|r|(std::cmp::Reverse(rank(r)),r.id));
        let Some(first)=rows.first() else{return Claim{value:UNKNOWN,first:0,second:0};};
        if let Some(second)=rows.iter().find(|r|rank(r)==rank(first)&&r.value!=first.value){
            Claim{value:CONFLICT,first:first.id,second:second.id}
        }else{Claim{value:first.value,first:first.id,second:0}}
    }))
}
#[cfg(test)]
mod tests{
    use super::*;
    #[test]
    fn public_worlds_and_alternatives(){
        for seed in (0..64).chain([u64::MAX]){
            for variant in 0..3{
                let rows=generate(seed,variant).unwrap();let a=reference(&rows).unwrap();
                assert_eq!(grade(&rows,&a),Some([true;4]));
                assert_eq!(decode(&encode(&a)),Some(a));
                assert_eq!(a[1].value==CONFLICT,variant!=2);
                assert_eq!(a[2].value==UNKNOWN,variant==1);
                let mut alt=a;
                if a[1].value==CONFLICT{alt[1]=Claim{value:CONFLICT,first:a[1].second,second:a[1].first};}
                alt[3].first=rows.iter().find(|r|r.key==3&&r.authority==1&&r.id!=a[3].first).unwrap().id;
                assert_ne!(a,alt);assert_eq!(grade(&rows,&alt),Some([true;4]));
                for k in 0..4{
                    let mut bad=a;bad[k].first=if a[k].value==UNKNOWN{1}else{0};
                    let mut expected=[true;4];expected[k]=false;
                    assert_eq!(grade(&rows,&bad),Some(expected));
                }
            }
        }
    }
    #[test]
    fn malformed_and_conflict(){
        let mut rows=generate(42,1).unwrap();let a=reference(&rows).unwrap();
        let mut bad=a;bad[1].value=rows.iter().find(|r|r.id==a[1].first).unwrap().value;bad[1].second=0;
        assert!(!grade(&rows,&bad).unwrap()[1]);
        let mut bad=a;bad[0].first=rows.iter().find(|r|r.key==0&&r.authority==1).unwrap().id;
        assert!(!grade(&rows,&bad).unwrap()[0]);
        rows.push(rows[0]);assert_eq!(grade(&rows,&a),None);
        assert!(decode(b"OGD1").is_none());assert!(decode(&[0;16]).is_none());
        assert!(generate(0,3).is_none());
        assert_eq!(grade(&[],&[Claim{value:UNKNOWN,first:0,second:0};4]),Some([true;4]));
    }
}

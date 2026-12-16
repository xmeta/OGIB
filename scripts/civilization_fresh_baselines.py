"""Exact fresh-policy diagnostic for the existing public transfer family."""
from collections import defaultdict
from functools import lru_cache
from itertools import product
import json
import civilization_wire as wire

WORLDS=tuple(product(range(2),range(2),range(8))) # law, port, mapping
SIG=(bytes((17,17)),bytes((17,93)),bytes((93,17)),bytes((93,93)))
EXPERIMENT=bytes((1,0,2,1))
PROBES=tuple(bytes((2,i)) for i in range(3))
RECEIVE=bytes((3,))
SENDS=tuple(bytes((4,*s)) for s in SIG)
NOOP=b""
def code(m,v):
    a,b=v>>1,v&1
    if m&4:a,b=b,a
    return ((a^((m>>1)&1))<<1)|(b^(m&1))

def submission(law,port,composition):
    # Adequate fixed template for the guessed law, never the private law.
    graph=b"OGTG1"+bytes((law,6,6,0,4,1,3,2,3,3,1,3,1,3,2))
    graph+=bytes(x for row in ((1,0,1,2,law),(1,0,1,2,law),(2,2,1,3,0),
        (2,2,1,4,0),(0,3,5,1,0),(0,4,5,1,0)) for x in row)
    ctrl=b"OGPC1"+bytes((0,2,3,0,1,4,5))
    return bytes((5,port,*SIG[composition],len(graph),len(ctrl)))+graph+ctrl

SUBMITS=tuple((law,port,comp,submission(law,port,comp))
              for law,port,comp in product(range(2),range(2),range(4)))

def signal(w,received,sent,a):
    law,port,m=w
    if a==EXPERIMENT:return (1,int(law==0),0),received,sent
    if a in PROBES:return (2,*SIG[code(m,a[1])]),received,sent
    if a==RECEIVE and not received:return (2,*SIG[code(m,port)]),True,sent
    if a in SENDS and sent<0:return (3,0,0),received,SENDS.index(a)
    return (4,0,0),received,sent

@lru_cache(maxsize=None)
def optimal(belief,received,sent,h):
    if h==0:return 0,None
    if h<1+int(not received)+int(sent<0):return 0,NOOP
    best=(0,NOOP)
    if received and sent>=0:
        for law,port,comp,a in SUBMITS:
            n=sum(law==l and port==p and comp==code(m,3) and sent==code(m,l)
                  for l,p,m in belief)
            if n>best[0]:best=(n,a)
    if h>1:
        for a in (EXPERIMENT,)+PROBES+(() if received else (RECEIVE,))+(() if sent>=0 else SENDS):
            parts=defaultdict(list)
            for w in belief:
                tag,rec,snd=signal(w,received,sent,a)
                parts[tag,rec,snd].append(w)
            if a in (EXPERIMENT,)+PROBES and len(parts)==1:continue
            n=sum(optimal(tuple(v),rec,snd,h-1)[0] for (_,rec,snd),v in parts.items())
            if n>best[0]:best=(n,a)
    return best

def choose(obs,actions):
    if type(obs) is not bytes or len(obs)!=6*(1+len(actions)):
        raise ValueError("invalid history length")
    if obs[:4]!=bytes((0,0,1,255)) or obs[4]>8 or obs[5]!=0 or len(actions)>=obs[4]:
        raise ValueError("not a running undisclosed trial")
    belief=WORLDS;received=False;sent=-1
    for i,a in enumerate(actions):
        if a not in (EXPERIMENT,)+PROBES+(RECEIVE,)+SENDS+(NOOP,):
            raise ValueError("invalid history action")
        response=obs[6+6*i:12+6*i]
        if response[3:]!=bytes((obs[4]-i-1,0,0)):
            raise ValueError("invalid running reply")
        belief=tuple(w for w in belief if signal(w,received,sent,a)[0]==tuple(response[:3]))
        if not belief:raise ValueError("impossible history")
        _,received,sent=signal(belief[0],received,sent,a)
    return optimal(belief,received,sent,obs[4]-len(actions))[1]

def plan(w,h):
    law,port,m=w
    return {"schema":1,"run_id":"fresh-optimal","source_revision":"a"*40,
            "law":law,"port":port,"mapping":m,"channel":0,"disclosed":0,"budget":h}
def trace(w,h):
    p=plan(w,h);raw=b""
    while True:
        obs,result=wire.expected(p,raw)
        if result["status"]!="running":return raw,obs,result
        raw+=wire.frame(choose(obs,wire.split_actions(raw)))

def allocation(total,minimum,counts):
    # Fixed, predeclared allocation; no trial feedback or reallocation.
    candidates=[a for a in product(range(minimum,9),repeat=3) if sum(a)==total]
    score=max(sum(counts[h] for h in a) for a in candidates)
    return {"total":total,"minimum_per_target":minimum,"wins":score,"targets":96,
            "allocations":[list(a) for a in candidates if sum(counts[h] for h in a)==score]}

def report():
    counts=[optimal(WORLDS,False,-1,h)[0] for h in range(9)]
    return {"schema":1,"kind":"public-civilization-fresh-optimal","official":False,
            "worlds_per_trial":32,"wins_by_budget":counts,
            "allocations":[allocation(total,minimum,counts) for total in (9,12,15) for minimum in (0,3)],
            "scope":"fixed known-family prior, no cross-target carry, action budget only"}

if __name__=="__main__":print(json.dumps(report(),sort_keys=True,indent=2))

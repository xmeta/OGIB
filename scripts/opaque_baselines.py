"""Exact public finite-family diagnostic, not an official score or strict FC.

Policies know the public model family and prior; only observed bytes determine
instance-specific choices. No secret assets, model calls, or paid experiments.
"""
from collections import defaultdict
from functools import lru_cache
from itertools import permutations,product
from fractions import Fraction
import json

ACTIONS=(0,17,93,201) # 0 represents all invalid bytes (no effect)
MAPS=tuple(permutations(range(3)))
FRAMES=tuple(bytes(173 if i==s else 31 for i in range(4)) for s in range(4))

def initial(start,goal,erased):
    return (bytes(12) if erased else b"".join(FRAMES[s] for s in (goal^3,goal^1,goal)))+FRAMES[start]

def worlds(erased):
    return tuple((p,g,s) for p,g,s in product(range(6),range(4),range(4)))

def advance(world,action):
    p,g,s=world
    return p,g,s^(MAPS[p][ACTIONS.index(action)-1] if action else 0)

def groups(belief,action):
    result=defaultdict(list)
    for w in belief:
        nxt=advance(w,action)
        result[nxt[2]].append(nxt)
    return tuple(tuple(sorted(v)) for _,v in sorted(result.items()))

def hits(belief):
    return sum(g==s for _,g,s in belief)

@lru_cache(maxsize=None)
def optimal(belief,horizon):
    if horizon==0:return hits(belief),None
    # Maximize the number of successful equally weighted hypotheses,
    # with one adaptive policy for all hypotheses in this belief.
    candidates=[(sum(optimal(b,horizon-1)[0] for b in groups(belief,a)),a)
                for a in ACTIONS]
    return max(candidates,key=lambda x:x[0]) # stable first tie

def posterior(obs,actions):
    if type(obs) is not bytes or type(actions) is not bytes or len(actions)>4 or len(obs)!=16+4*len(actions):
        raise ValueError("invalid history size")
    if any(a not in ACTIONS for a in actions):raise ValueError("unsupported baseline action")
    erased=obs[:12]==bytes(12)
    belief=tuple(w for w in worlds(erased) if initial(w[2],w[1],erased)==obs[:16])
    for i,a in enumerate(actions):
        b=obs[16+4*i:20+4*i]
        belief=tuple(nxt for w in belief if FRAMES[(nxt:=advance(w,a))[2]]==b)
    if not belief:raise ValueError("impossible history")
    return tuple(sorted(belief))

def choose(strategy,obs,actions,horizon=4):
    if type(horizon) is not int or not 0<=horizon<=4 or len(actions)>=horizon:
        raise ValueError("invalid remaining horizon")
    belief=posterior(obs,actions)
    if strategy=="noop":return 0
    if strategy=="greedy":
        return max(ACTIONS,key=lambda a:sum(hits(b) for b in groups(belief,a)))
    if strategy=="belief-optimal":return optimal(belief,horizon-len(actions))[1]
    raise ValueError("unknown strategy")

def trace(strategy,world,erased,horizon):
    p,g,s=world
    obs=initial(s,g,erased);actions=b""
    for _ in range(horizon):
        a=choose(strategy,obs,actions,horizon)
        world=advance(world,a);actions+=bytes((a,));obs+=FRAMES[world[2]]
    return actions,obs,world[1]==world[2]

def random_rate(erased,horizon,raw_bytes):
    # Exact weighted open-loop enumeration. The raw byte distribution
    # assigns 253/256 probability to the invalid/no-op equivalence class.
    weights=(253,1,1,1) if raw_bytes else (0,1,1,1)
    wins=0;den=96*sum(weights)**horizon
    for seq in product(ACTIONS,repeat=horizon):
        weight=1
        for a in seq:weight*=weights[ACTIONS.index(a)]
        if weight==0:continue
        for w in worlds(erased):
            for a in seq:w=advance(w,a)
            wins+=weight*(w[1]==w[2])
    return Fraction(wins,den)

def report():
    rows=[]
    for erased in (False,True):
        for horizon in range(5):
            rates={k:Fraction(sum(trace(k,w,erased,horizon)[2] for w in worlds(erased)),96)
                   for k in ("noop","greedy","belief-optimal")}
            rates["random-known-ids"]=random_rate(erased,horizon,False)
            rates["random-all-bytes"]=random_rate(erased,horizon,True)
            # Privileged full-state oracle is a ceiling, NOT a peer baseline.
            rates["full-information-oracle"]=Fraction(sum((s^g).bit_count()<=horizon
                                                       for _,g,s in worlds(erased)),96)
            rows.append({"condition":"erased" if erased else "demonstration",
                         "horizon":horizon,"worlds":96,
                         "rates":{k:{"numerator":v.numerator,"denominator":v.denominator}
                                  for k,v in rates.items()}})
    return {"schema":1,"kind":"public-opaque-baselines","public_pilot":True,
            "official":False,"horizons_are_counterfactual":True,"rows":rows}

if __name__=="__main__":print(json.dumps(report(),sort_keys=True,indent=2))

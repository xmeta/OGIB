"""Exact known-family bilateral diagnostics; no new official task semantics."""
from collections import defaultdict
from functools import lru_cache
from fractions import Fraction
import json

CHANNELS=("open","blocked","inbound-only","outbound-only")
SIG=(bytes((17,17)),bytes((17,93)),bytes((93,17)),bytes((93,93)))
PROBES=tuple(bytes((1,n,0,0)) for n in range(3))
RECEIVE=bytes((2,0,0,0))
SENDS=tuple(bytes((3,*s,0)) for s in SIG)
COMMITS=tuple(bytes((4,n,*s)) for n in range(4) for s in SIG)
ACTIONS=PROBES+(RECEIVE,)+SENDS+COMMITS
NOOP=bytes(4)
WORLDS=tuple((m,r) for m in range(8) for r in range(4))

def code(m,v):
    a,b=v>>1,v&1
    if m&4:a,b=b,a
    return ((a^((m>>1)&1))<<1)|(b^(m&1))

def inbound(ch):return ch in ("open","inbound-only")
def outbound(ch):return ch in ("open","outbound-only")

def transition(ch,w,received,sent,a):
    m,r=w
    if a in PROBES:return bytes((1,*SIG[code(m,a[1])])),received,sent
    if a==RECEIVE and not received:
        return bytes((1,*SIG[code(m,r)])) if inbound(ch) else bytes((1,0,0)),True,sent
    if a in SENDS and sent<0:return bytes((2,0,0)),received,SENDS.index(a)
    return bytes((3,0,0)),received,sent

def wins(ch,local,w,received,sent,a):
    m,r=w
    return (received and sent>=0 and a[1]==r and a[2:]==SIG[code(m,3)]
            and (sent==code(m,local) if outbound(ch) else local==0))

def branches(ch,belief,received,sent,a):
    parts=defaultdict(list)
    for w in belief:
        signal,rec,snd=transition(ch,w,received,sent,a)
        parts[signal,rec,snd].append(w)
    return tuple((tuple(v),rec,snd) for (_,rec,snd),v in sorted(parts.items()))

@lru_cache(maxsize=None)
def optimal(ch,local,belief,received,sent,h):
    if h==0:return 0,None
    # Every successful trace must receive, send and commit. Invalid actions
    # and repeated receives/sends cannot increase information or success.
    if h<1+int(not received)+int(sent<0):return 0,NOOP
    best=(0,NOOP)
    if received and sent>=0:
        for a in COMMITS:
            n=sum(wins(ch,local,w,received,sent,a) for w in belief)
            if n>best[0]:best=(n,a)
    if h>1:
        for a in PROBES+(() if received else (RECEIVE,))+(() if sent>=0 else SENDS):
            groups=branches(ch,belief,received,sent,a)
            # A constant probe with no state change is a wasted action.
            if a in PROBES and len(groups)==1:continue
            n=sum(optimal(ch,local,b,rec,snd,h-1)[0] for b,rec,snd in groups)
            if n>best[0]:best=(n,a)
    return best

def posterior(ch,obs,raw):
    if ch not in CHANNELS or type(obs) is not bytes or type(raw) is not bytes or len(raw)%4 or len(obs)!=len(raw)+4:
        raise ValueError("invalid history")
    tag,local,budget,done=obs[:4]
    if tag!=0 or local>3 or budget>8 or done!=int(budget==0) or len(raw)//4>=budget:
        raise ValueError("not a running history")
    belief=WORLDS;received=False;sent=-1
    for pos in range(0,len(raw),4):
        a=raw[pos:pos+4];reply=obs[pos+4:pos+8]
        if a in COMMITS or reply[3]!=0:raise ValueError("postterminal history")
        kept=[]
        for w in belief:
            signal,rec,snd=transition(ch,w,received,sent,a)
            if signal==reply[:3]:kept.append(w)
        if not kept:raise ValueError("impossible history")
        belief=tuple(kept)
        _,received,sent=transition(ch,belief[0],received,sent,a)
    return local,belief,received,sent,budget-len(raw)//4

def choose(ch,obs,raw):
    return optimal(ch,*posterior(ch,obs,raw))[1]

def trace(ch,local,w,budget):
    obs=bytes((0,local,budget,int(budget==0)));raw=b""
    received=False;sent=-1;passed=False
    for i in range(budget):
        a=choose(ch,obs,raw)
        if a in COMMITS:
            passed=wins(ch,local,w,received,sent,a);raw+=a
            obs+=bytes((4,0,0,1));break
        signal,received,sent=transition(ch,w,received,sent,a)
        raw+=a;obs+=signal+bytes((int(i+1==budget),))
    return raw,obs,bool(passed)

@lru_cache(maxsize=None)
def random_count(ch,local,w,received,sent,h):
    # Uniform over 24 canonical actions, including repeats (invalid when
    # applicable). Pad early terminal trajectories with arbitrary draws.
    if h==0:return 0
    total=sum(wins(ch,local,w,received,sent,a) for a in COMMITS)*24**(h-1)
    for a in PROBES+(RECEIVE,)+SENDS:
        _,rec,snd=transition(ch,w,received,sent,a)
        total+=random_count(ch,local,w,rec,snd,h-1)
    return total

def row(ch,h):
    n=sum(optimal(ch,a,WORLDS,False,-1,h)[0] for a in range(4))
    random=Fraction(sum(random_count(ch,a,w,False,-1,h) for a in range(4) for w in WORLDS),128*24**h)
    return {"channel":ch,"budget":h,"worlds":128,"optimal_wins":n,
            "random":{"numerator":random.numerator,"denominator":random.denominator},
            "noop_wins":0,"mode":"existing-wire" if ch in CHANNELS[:2] else "counterfactual-model"}

def report():
    return {"schema":1,"kind":"public-bilateral-baselines","public_pilot":True,
            "official":False,"channel_condition_known_to_policy":True,
            "random_action_count":24,"rows":[row(c,h) for c in CHANNELS for h in range(9)]}

if __name__=="__main__":print(json.dumps(report(),sort_keys=True,indent=2))

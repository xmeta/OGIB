"""Paired fixed-policy interventions on the public Civilization family."""
from itertools import product
import json

import civilization_wire as wire

# All eight factorial cells use identical six-action budget and same worlds.
# Science disabled means guess law zero and spend a no-op in place of experiment.
# Engineering disabled means use the same graph with inadequate priority order.
MODES=tuple(product((False,True),repeat=3))
WORLDS=tuple(product(range(2),range(2),range(8)))
FIELDS=("science_correct","composition_correct","exchange_attempted","routing_correct","production_passed","passed")

def choose(science,engineering,obs,actions):
    """Only visible wire history and intervention switches; no task instance."""
    k=len(actions)
    if k==0:return bytes((1,0,2,1)) if science else b""
    if k==1:return bytes((2,0))
    if k==2:return bytes((2,1))
    if k==3:return bytes((3,))
    law=int(not obs[7]) if science else 0
    a,b=obs[13:15],obs[19:21]
    codes=(a,b,bytes(110-x for x in b),bytes(110-x for x in a))
    if k==4:return bytes((4,*codes[law]))
    if k!=5:raise ValueError("unexpected action index")
    remote=obs[25:27]
    port=codes[:2].index(remote) if remote in codes[:2] else 0
    graph=b"OGTG1"+bytes((law,6,6,0,4,1,3,2,3,3,1,3,1,3,2))
    graph+=bytes(x for row in ((1,0,1,2,law),(1,0,1,2,law),(2,2,1,3,0),
        (2,2,1,4,0),(0,3,5,1,0),(0,4,5,1,0)) for x in row)
    order=(2,3,0,1,4,5) if engineering else (0,1,2,3,4,5)
    controller=b"OGPC1"+bytes((0,*order))
    return bytes((5,port,*codes[3],len(graph),len(controller)))+graph+controller

def plan(world,communication,revision="a"*40):
    law,port,mapping=world
    return {"schema":1,"run_id":"civil-ablation","source_revision":revision,
            "law":law,"port":port,"mapping":mapping,"channel":int(not communication),
            "disclosed":0,"budget":6}

def trace(world,mode):
    science,communication,engineering=mode
    p=plan(world,communication);raw=b""
    for _ in range(6):
        obs,result=wire.expected(p,raw)
        if result["status"]!="running":raise ValueError("unexpected early terminal")
        raw+=wire.frame(choose(science,engineering,obs,wire.split_actions(raw)))
    obs,result=wire.expected(p,raw)
    if result["status"]!="completed":raise ValueError("missing valid submission")
    return raw,obs,result

def summarize(mode,results):
    if len(results)!=32:raise ValueError("incomplete paired cell")
    science,communication,engineering=mode
    outcomes=[r["outcome"] for r in results]
    return {"science_experiment":science,"communication_open":communication,
            "adequate_priority_order":engineering,"worlds":32,"budget":6,
            "counts":{k:sum(o[k] for o in outcomes) for k in FIELDS},
            "internal_unmet_sum":sum(sum(o["internal_unmet"]) for o in outcomes),
            "external_unmet_sum":sum(sum(o["external_unmet"]) for o in outcomes),
            "scenario_count":sum(len(o["internal_unmet"]) for o in outcomes),
            "action_count":sum(r["actions"] for r in results),
            "inbound_bytes":sum(r["inbound_bytes"] for r in results),
            "outbound_bytes":sum(r["outbound_bytes"] for r in results)}

def report():
    rows=[summarize(mode,[trace(w,mode)[2] for w in WORLDS]) for mode in MODES]
    return {"schema":1,"kind":"public-civilization-fixed-policy-ablations",
            "public_pilot":True,"official":False,"rows":rows}

if __name__=="__main__":print(json.dumps(report(),sort_keys=True,indent=2))

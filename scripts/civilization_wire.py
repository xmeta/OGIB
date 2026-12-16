"""Public assisted Civilization: distinct artifact decoder, scoring and wire checks."""
import json
import os
import pathlib
import re
import subprocess
import time
import fc_opaque_wire as transport
import pilot_session_contract as strict
from fc_opaque_wire import Wire,sha,limited

MAX_PAYLOAD=186
MAX_ACTIONS=8*(MAX_PAYLOAD+2)
MAX_OBSERVATIONS=54
TABLE=((0,1,2,3),(1,0,3,2),(2,3,0,1),(3,2,1,0),
       (0,2,1,3),(1,3,0,2),(2,0,3,1),(3,1,2,0))
SIGNALS=(bytes((17,17)),bytes((17,93)),bytes((93,17)),bytes((93,93)))
def load_plan(raw):
    if len(raw)>4096:raise ValueError("oversized plan")
    p=strict.strict_json(raw)
    if type(p) is not dict or p.keys()!={"schema","run_id","law","port","mapping","channel","disclosed","budget","source_revision"}:
        raise ValueError("invalid plan")
    for k,hi in (("schema",1),("law",1),("port",1),("mapping",7),("channel",1),("disclosed",1),("budget",8)):
        if type(p[k]) is not int or not 0<=p[k]<=hi:raise ValueError("invalid "+k)
    if p["schema"]!=1:raise ValueError("schema")
    if type(p["run_id"]) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",p["run_id"]):raise ValueError("run identity")
    if type(p["source_revision"]) is not str or not re.fullmatch(r"[0-9a-f]{40}",p["source_revision"]):raise ValueError("revision")
    return p

def artifact(g,c):
    # Separate exact byte parser; returns None for any malformed artifact.
    if len(g)<8 or g[:5]!=b"OGTG1":return None
    law,n,m=g[5:8]
    if law>1 or not 4<=n<=10 or not 1<=m<=12 or len(g)!=8+2*n+5*m:return None
    nodes=[tuple(g[i:i+2]) for i in range(8,8+2*n,2)]
    if any(k>3 or not 1<=cap<=12 for k,cap in nodes):return None
    if (nodes[0][0],nodes[1][0],nodes[-1][0])!=(0,1,3):return None
    rows=[tuple(g[i:i+5]) for i in range(8+2*n,len(g),5)]
    cost=sum(cap for _,cap in nodes)
    for op,a,b,z,mode in rows:
        if op==0:
            if not (a<b<n and b>=2 and 1<=z<=4 and mode==0):return None
            if nodes[a][0]!=nodes[b][0]:return None
            cost+=2*z
        elif op in (1,2):
            if not (a<z<n-1 and b<z and z>=2 and a!=b):return None
            if mode>(1 if op==1 else 0):return None
            if (nodes[a][0],nodes[b][0],nodes[z][0])!=((0,1,2) if op==1 else (2,1,3)):return None
            cost+=3
        else:return None
    if cost>100 or len(c)<6 or c[:5]!=b"OGPC1":return None
    r=c[5]
    if r>4 or len(c)!=6+r*(3+m)+m:return None
    rules=[]
    for k in range(r):
        pos=6+k*(3+m);field,index,threshold=c[pos:pos+3];order=tuple(c[pos+3:pos+3+m])
        valid=((field==0 and index<n and 1<=threshold<=12) or
               (field==1 and index<2 and 1<=threshold<=8) or
               (field==2 and index==0 and 1<=threshold<=4) or
               (field==3 and index==0 and threshold==1) or
               (field==4 and index<m and threshold==1))
        if not valid or sorted(order)!=list(range(m)):return None
        rules.append((field,index,threshold,order))
    fallback=tuple(c[6+r*(3+m):])
    if sorted(fallback)!=list(range(m)):return None
    return law,nodes,rows,rules,fallback,cost,len(c)

def production(law,design):
    # Independent integer inventory model. Simultaneous arrivals and capacity
    # reservations are separate from consumed stock; no same-tick reuse.
    _,nodes,rows,rules,fallback,cost,policy_bytes=design
    caps=[cap for _,cap in nodes];n=len(nodes);m=len(rows)
    results=[]
    recipes=(((2,1),(1,2)),((1,2),(2,1)))[law]
    for shock in (False,True):
        for fault in range(-1,m):
            stock=[0]*n;unmet=0
            for t in range(10):
                offer=0 if shock and t in (4,5) else 8
                for i in (0,1):stock[i]=min(caps[i],stock[i]+offer)
                enabled=[j!=fault or t not in (4,5) for j in range(m)]
                energy=3 if shock and t==6 else 2
                demand=int(t>=3)
                fields=(stock,(offer,offer),(energy,),(demand,),enabled)
                order=next((order for field,index,threshold,order in rules
                            if fields[field][index]>=threshold),fallback)
                arrivals=[0]*n;free=[cap-x for cap,x in zip(caps,stock)]
                for j in order:
                    if not enabled[j]:continue
                    op,a,b,z,mode=rows[j]
                    if op==0:
                        count=min(z,stock[a],free[b])
                        stock[a]-=count;free[b]-=count;arrivals[b]+=count
                    else:
                        x,y=(1,1) if op==2 else recipes[mode]
                        if energy and stock[a]>=x and stock[b]>=y and free[z]:
                            stock[a]-=x;stock[b]-=y;free[z]-=1;arrivals[z]+=1;energy-=1
                stock=[x+y for x,y in zip(stock,arrivals)]
                delivered=min(demand,stock[-1]);stock[-1]-=delivered;unmet+=demand-delivered
            results.append(unmet)
    return {"graph_cost":cost,"policy_bytes":policy_bytes,"internal_unmet":results,
            "production_passed":all(x==0 for x in results)}

def frame(payload):
    if type(payload) is not bytes or len(payload)>MAX_PAYLOAD:raise ValueError("invalid payload")
    return len(payload).to_bytes(2,"big")+payload
def split_actions(raw):
    if type(raw) is not bytes or len(raw)>MAX_ACTIONS:raise ValueError("invalid actions")
    frames=[];i=0
    while i<len(raw):
        if i+2>len(raw):raise ValueError("truncated length")
        n=int.from_bytes(raw[i:i+2],"big");i+=2
        if n>MAX_PAYLOAD or i+n>len(raw):raise ValueError("invalid length")
        frames.append(raw[i:i+n]);i+=n
    return frames
def expected(p,actions):
    frames=split_actions(actions)
    if len(frames)>p["budget"]:raise ValueError("budget exceeded")
    codes=tuple(SIGNALS[x] for x in TABLE[p["mapping"]])
    remaining=p["budget"];status="running" if remaining else "exhausted"
    obs=bytearray((0,0,1,p["law"] if p["disclosed"] else 255,remaining,int(not remaining)))
    received=False;sent=None;inbound=outbound=0;outcome=None
    for a in frames:
        if status!="running":raise ValueError("postterminal actions")
        tag=4;payload=bytes(2)
        if len(a)==4 and a[0]==1 and a[1]<2 and a[2]<=2 and a[3]<=2:
            x,y=(2,1) if a[1]==p["law"] else (1,2)
            tag=1;payload=bytes((int(a[2]>=x and a[3]>=y),0))
        elif len(a)==2 and a[0]==2 and a[1]<3:tag=2;payload=codes[a[1]]
        elif a==b"\x03" and not received:
            received=True;tag=2
            if p["channel"]==0:payload=codes[p["port"]];inbound=2
        elif len(a)==3 and a[0]==4 and a[1:] in codes and sent is None:
            sent=a[1:];tag=3
            if p["channel"]==0:outbound=2
        elif len(a)>=6 and a[0]==5 and a[1]<2 and a[2:4] in codes and len(a)==6+a[4]+a[5]:
            g=a[6:6+a[4]];c=a[6+a[4]:]
            d=artifact(g,c)
            if d is not None:
                key=codes.index(sent) if p["channel"]==0 and sent is not None else 0
                routed=key==p["law"] and a[1]==p["port"]
                plant=production(p["law"],d)
                outcome={"science_correct":d[0]==p["law"],"composition_correct":a[2:4]==codes[3],
                         "exchange_attempted":received and sent is not None,"partner_key":key,
                         "selected_port":a[1],"routing_correct":routed,**plant,
                         "external_unmet":plant["internal_unmet"] if routed else [7]*len(plant["internal_unmet"]),
                         "graph_sha256":sha(g),"policy_sha256":sha(c)}
                outcome["passed"]=all(outcome[k] for k in ("science_correct","composition_correct",
                    "exchange_attempted","routing_correct","production_passed"))
                tag=5;status="completed"
        remaining-=1
        if not remaining and status=="running":status="exhausted"
        obs.extend(bytes((tag,*payload,remaining,int(status!="running"),0)))
    return bytes(obs),{"status":status,"outcome":outcome,"actions":len(frames),
                       "inbound_bytes":inbound,"outbound_bytes":outbound}

def components(exe):
    return {"executable":sha(pathlib.Path(exe).read_bytes()),
            "verifier":sha(pathlib.Path(__file__).read_bytes()),
            "transport":sha(pathlib.Path(transport.__file__).read_bytes()),
            "parser":sha(pathlib.Path(strict.__file__).read_bytes())}
def receipt(raw,hashes,actions,observations):
    p=load_plan(raw);want,grade=expected(p,actions)
    if want!=observations or grade["status"]=="running":raise ValueError("invalid terminal trace")
    return {"schema":1,"kind":"public-assisted-civilization-wire","public_pilot":True,
            "run_id":p["run_id"],"declared_source_revision":p["source_revision"],
            "plan_sha256":sha(raw),"component_sha256":hashes,"actions_sha256":sha(actions),
            "observations_sha256":sha(observations),"action_bytes":len(actions),
            "observation_bytes":len(observations),"result":grade}
def run(executable,plan_path,output,choose):
    raw=limited(plan_path,4096);p=load_plan(raw)
    exe=pathlib.Path(executable).resolve(strict=True);hashes=components(exe)
    out=pathlib.Path(output);out.mkdir(mode=0o700,exist_ok=False);(out/"plan.json").write_bytes(raw)
    deadline=time.monotonic()+5
    child=subprocess.Popen([str(exe),"1",*(str(p[k]) for k in ("law","port","mapping","channel","disclosed","budget"))],
                           stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
    try:
        wire=Wire(child.stdout.fileno(),child.stdin.fileno(),deadline)
        actions=b"";obs=wire.receive(6)
        while True:
            want,grade=expected(p,actions)
            if want!=obs:raise ValueError("evaluator mismatch")
            if grade["status"]!="running":break
            a=frame(choose(obs,tuple(split_actions(actions))))
            wire.send(a);actions+=a;obs+=wire.receive(6)
        child.stdin.close();wire.eof()
        if child.wait(timeout=max(.001,deadline-time.monotonic()))!=0:raise ValueError("incomplete evaluator")
        if time.monotonic()>deadline:raise TimeoutError("wire deadline")
    finally:
        if child.poll() is None:child.kill()
        child.wait(timeout=2);child.stdin.close();child.stdout.close()
    if components(exe)!=hashes or limited(plan_path,4096)!=raw:raise ValueError("trusted inputs changed")
    result=receipt(raw,hashes,actions,obs)
    (out/"actions.bin").write_bytes(actions);(out/"observations.bin").write_bytes(obs)
    tmp=out/"receipt.tmp"
    try:
        with tmp.open("x",encoding="utf-8") as stream:
            json.dump(result,stream,sort_keys=True,allow_nan=False);stream.write("\n");stream.flush();os.fsync(stream.fileno())
        os.replace(tmp,out/"receipt.json")
    finally:tmp.unlink(missing_ok=True)
    return result
def verify(output,plan_path,executable):
    out=pathlib.Path(output);raw=limited(plan_path,4096)
    if limited(out/"plan.json",4096)!=raw:raise ValueError("plan mismatch")
    want=receipt(raw,components(executable),limited(out/"actions.bin",MAX_ACTIONS),limited(out/"observations.bin",MAX_OBSERVATIONS))
    actual=strict.strict_json(limited(out/"receipt.json",8192))
    if not strict.exact(actual,want):raise ValueError("receipt mismatch")
    return actual

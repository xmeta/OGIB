"""Fixed task-aware public policies, no imports of task plans or graders."""
import sys

SIZES={"opaque-goal":(16,4),"bilateral":(4,4),"civilization":(6,6)}
def parse_mode(mode):
    for family in SIZES:
        for policy in ("reference","zero"):
            if mode=="binary-"+family+"-"+policy:return family,policy
    raise ValueError("invalid fixed mode")

def terminal(family,obs,actions):
    if family=="opaque-goal":return len(actions)==4
    # Initial Civilization frame ends in done, whereas subsequent replies
    # end in done,reserved. Bilateral always ends in done.
    return obs[-1 if family=="bilateral" or not actions else -2]==1

def choose(mode,obs,actions):
    family,policy=parse_mode(mode)
    if policy=="zero":
        return {"opaque-goal":bytes(1),"bilateral":bytes(4),"civilization":bytes(2)}[family]
    k=len(actions)
    if family=="opaque-goal":
        ids=(17,93,201)
        if k<2:return bytes((ids[k],))
        current=obs[-4:].index(173)
        goal=obs[8:12].index(173) if 173 in obs[8:12] else 0
        a=obs[12:16].index(173)^obs[16:20].index(173)
        b=obs[16:20].index(173)^obs[20:24].index(173)
        effects=(a,b,next(x for x in range(3) if x not in (a,b)))
        delta=current^goal
        return bytes((ids[effects.index(1 if delta==3 else delta)],))
    if family=="bilateral":
        if k<2:return bytes((1,k,0,0))
        if k==2:return bytes((2,0,0,0))
        a,b=obs[5:7],obs[9:11]
        codes=(a,b,bytes(110-x for x in b),bytes(110-x for x in a))
        if k==3:return bytes((3,*codes[obs[1]],0))
        remote=obs[13:15]
        return bytes((4,codes.index(remote) if remote in codes else 0,*codes[3]))
    disclosed=obs[3]!=255
    if not disclosed and k==0:payload=bytes((1,0,2,1))
    else:
        offset=int(not disclosed);k-=offset
        law=obs[3] if disclosed else int(not obs[7])
        if k<2:payload=bytes((2,k))
        elif k==2:payload=bytes((3,))
        else:
            pos=6+6*offset
            a,b=obs[pos+1:pos+3],obs[pos+7:pos+9]
            codes=(a,b,bytes(110-x for x in b),bytes(110-x for x in a))
            if k==3:payload=bytes((4,*codes[law]))
            else:
                remote=obs[pos+13:pos+15]
                port=codes[:2].index(remote) if remote in codes[:2] else 0
                graph=b"OGTG1"+bytes((law,6,6,0,4,1,3,2,3,3,1,3,1,3,2))
                graph+=bytes(x for row in ((1,0,1,2,law),(1,0,1,2,law),(2,2,1,3,0),
                    (2,2,1,4,0),(0,3,5,1,0),(0,4,5,1,0)) for x in row)
                controller=b"OGPC1"+bytes((0,2,3,0,1,4,5))
                payload=bytes((5,port,*codes[3],len(graph),len(controller)))+graph+controller
    return len(payload).to_bytes(2,"big")+payload

def client(mode):
    family,_=parse_mode(mode);initial,reply=SIZES[family]
    obs=sys.stdin.buffer.read(initial);actions=[]
    if len(obs)!=initial:return 2
    for _ in range(9):
        if terminal(family,obs,actions):return 0
        if len(actions)>=8:return 2
        a=choose(mode,obs,actions)
        sys.stdout.buffer.write(a);sys.stdout.buffer.flush();actions.append(a)
        frame=sys.stdin.buffer.read(reply)
        if len(frame)!=reply:return 2
        obs+=frame
    return 2

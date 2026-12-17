"""Exact public-family belief optimizer. No private instance inputs to policy."""
from collections import defaultdict
from functools import lru_cache
from itertools import permutations, product

CODES=(23,107,211)
PERM=tuple(permutations(range(3)))
FRAMES=tuple(bytes(173 if i==j else 31 for i in range(3)) for j in range(3))
NOOP=(0,0)
RECEIVE=(37,0)
PROBES=tuple((11,x) for x in range(3))
FINISH=tuple(product(CODES,range(3)))

def target(f,g,x,y):
    return (PERM[g][x]+f*y)%3

class World:
    def __init__(self,raw,weight):
        self.raw=raw;self.weight=weight
        f,g,m,l,r,c,di,do=raw
        self.code=tuple(CODES[k] for k in PERM[m])
        self.initial=(bytes(27) if c==3 else b"".join(
            FRAMES[x]+FRAMES[y]+FRAMES[target(f,g,x,y)] for x,y in ((0,0),(1,0),(0,1))))+FRAMES[l]
        self.incoming=0 if c in (1,4) else self.code[di if c==2 else r]
        self.correct=target(f,g,r,l)
        self.good_sends=tuple(s for s in CODES if (
            0 if c in (1,5) else do if c==2 else self.code.index(s))==l)
    def reply(self,a):
        if a==RECEIVE:return bytes(3)+bytes([self.incoming])
        return FRAMES[a[1]]+bytes([self.code[a[1]]])

class Optimizer:
    """Uniform base worlds per condition; mixture weights equalize conditions.
    Input is a declared prior, initial projection and observed replies only.
    """
    def __init__(self,conditions):
        self.worlds=[]
        for c in conditions:
            for f,g,m,l,r in product(range(2),range(6),range(6),range(3),range(3)):
                for di,do in (product(range(3),repeat=2) if c==2 else [(0,0)]):
                    self.worlds.append(World((f,g,m,l,r,c,di,do),1 if c==2 else 9))
        by_initial=defaultdict(list)
        for i,w in enumerate(self.worlds):by_initial[w.initial].append(i)
        self.initials={k:tuple(v) for k,v in by_initial.items()}
        # per-instance caches, no global cross-prior state
        self.partition=lru_cache(None)(self._partition)
        self.finish=lru_cache(None)(self._finish)
        self.solve=lru_cache(None)(self._solve)

    def _partition(self,belief,a):
        groups=defaultdict(list)
        for i in belief:groups[self.worlds[i].reply(a)].append(i)
        return {k:tuple(v) for k,v in groups.items()}

    def _finish(self,belief):
        scores={pair:0 for pair in FINISH}
        for i in belief:
            w=self.worlds[i]
            for s in w.good_sends:scores[s,w.correct]+=w.weight
        return max((n,pair) for pair,n in scores.items())

    def _solve(self,belief,probed,received,left):
        if left<2 or (left==2 and not received):return 0,("stop",)
        # send and choice have no visible effect, so defer both to end.
        # A repeated probe or receive adds no information; padding is free
        # only in the sense that every actual slot is still charged.
        best=(0,("stop",))
        if received:
            value,pair=self.finish(belief);best=(value,("finish",*pair))
        if left>2:
            candidates=[a for i,a in enumerate(PROBES) if not probed&(1<<i)]
            if not received:candidates.append(RECEIVE)
            for a in candidates:
                groups=self.partition(belief,a)
                mask=probed if a==RECEIVE else probed|(1<<a[1])
                score=sum(self.solve(group,mask,received or a==RECEIVE,left-1)[0]
                          for group in groups.values())
                if score>best[0]:best=(score,("query",*a))
        return best

    def curve(self):
        return [sum(self.solve(b,0,False,h)[0] for b in self.initials.values()) for h in range(7)]

    def policy(self,h):
        """One fresh closure per trial, with no access to selected world."""
        belief=None;mask=0;received=False;pending=[];last=None
        def choose(obs,actions):
            nonlocal belief,mask,received,last
            if len(actions)==0:belief=self.initials[obs]
            elif last is not None:
                belief=self.partition(belief,last)[obs[-4:]]
                if last==RECEIVE:received=True
                else:mask|=1<<last[1]
                last=None
            if pending:return pending.pop(0)
            _,decision=self.solve(belief,mask,received,h-len(actions))
            if decision[0]=="query":
                last=tuple(decision[1:]);return last
            if decision[0]=="finish":
                pending.extend(((83,decision[1]),(149,decision[2])))
            pending.extend([NOOP]*(h-len(actions)-len(pending)))
            return pending.pop(0)
        return choose

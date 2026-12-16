"""Independent document-only solver and grade checks of actual Rust artifact."""
import itertools
import pathlib
import subprocess
import sys
import unittest
EXE=pathlib.Path(sys.argv.pop(1)).resolve(strict=True)

def call(mode,seed,variant,raw=b""):
    return subprocess.run([str(EXE),mode,str(seed),str(variant)],input=raw,capture_output=True,timeout=5)
def docs(seed,variant):
    p=call("documents",seed,variant)
    if p.returncode or p.stderr:raise ValueError("document export")
    return [tuple(map(int,line.split())) for line in p.stdout.splitlines()]
def solve(rows,alternate=False):
    out=bytearray(b"OGD1")
    for k in range(4):
        subset=[r for r in rows if r[1]==k]
        if not subset:out.extend((255,0,0));continue
        highest=max((r[2],r[3]) for r in subset)
        top=[r for r in subset if (r[2],r[3])==highest]
        groups={}
        for r in sorted(top,reverse=alternate):groups.setdefault(r[4],[]).append(r[0])
        keys=sorted(groups,reverse=alternate)
        if len(keys)==1:out.extend((keys[0],groups[keys[0]][0],0))
        else:out.extend((254,groups[keys[0]][0],groups[keys[1]][0]))
    return bytes(out)
def check(rows,raw):
    if len(raw)!=16 or raw[:4]!=b"OGD1":return None
    by_id={r[0]:r for r in rows}
    scores=[]
    for k in range(4):
        v,a,b=raw[4+3*k:7+3*k]
        subset=sorted((r for r in rows if r[1]==k),key=lambda r:(r[2],r[3]),reverse=True)
        if not subset:scores.append((v,a,b)==(255,0,0));continue
        top=[r for r in subset if r[2:4]==subset[0][2:4]]
        values={r[4] for r in top}
        first,second=by_id.get(a),by_id.get(b)
        scores.append(first in top and ((len(values)==1 and v==first[4] and b==0) or
                      (len(values)>1 and v==254 and second in top and second[4]!=first[4])))
    return scores
class Tests(unittest.TestCase):
    def test_all_public_cases(self):
        n=0;negative=0;zero=0;latest=0
        for seed,variant in itertools.product([*range(64),2**64-1],range(3)):
            rows=docs(seed,variant)
            self.assertEqual(len({r[0] for r in rows}),len(rows))
            a,b=solve(rows),solve(rows,True)
            self.assertNotEqual(a,b)
            for raw in (a,b):
                p=call("grade",seed,variant,raw)
                self.assertEqual((p.returncode,p.stdout,p.stderr),(0,b"1 1 1 1\n",b""));n+=1
            # Latest-only baseline ignores source authority and disagreement.
            naive=bytearray(b"OGD1")
            for k in range(4):
                candidates=[r for r in rows if r[1]==k]
                if not candidates:naive.extend((255,0,0))
                else:
                    r=max(candidates,key=lambda r:(r[3],r[0]))
                    naive.extend((r[4],r[0],0))
            for raw in (bytes(naive),b"OGD1"+bytes(12)):
                scores=check(rows,raw);p=call("grade",seed,variant,raw)
                self.assertEqual(p.returncode,int(not all(scores)))
                self.assertEqual(p.stdout,(" ".join(str(int(x)) for x in scores)+"\n").encode())
                if raw==bytes(naive):latest+=all(scores)
                else:zero+=all(scores)
            for k in range(4):
                raw=bytearray(a);raw[5+3*k]=1 if a[4+3*k]==255 else 0
                scores=check(rows,raw);self.assertEqual(scores.count(False),1)
                p=call("grade",seed,variant,raw)
                self.assertEqual(p.returncode,1)
                self.assertEqual(p.stdout,(" ".join(str(int(x)) for x in scores)+"\n").encode());negative+=1
        self.assertEqual((n,negative,latest,zero),(390,780,0,0))
        print("D6 public document cases=195 reference/alternative=390/390 negative=780/780 latest-only=0/195 zero=0/195",flush=True)
    def test_malformed(self):
        a=solve(docs(42,1))
        for raw in (b"",a[:-1],a+b"\0",b"BAD1"+a[4:]):
            p=call("grade",42,1,raw);self.assertEqual((p.returncode,p.stdout),(2,b""))
        self.assertEqual(call("documents",0,3).returncode,2)
if __name__=="__main__":unittest.main()

"""Fixed trusted client of the public numeric gateway; no seed or plan input."""
import json
import pathlib
import sys
import time

# Python -I excludes script directory; only import our fixed trusted module.
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from live_policies import reference,zero

def main():
    if len(sys.argv)!=2 or sys.argv[1] not in ("reference","zero","stall"):
        return 2
    history=[]
    for index in range(1025):
        raw=sys.stdin.buffer.readline(1025)
        if not raw.endswith(b"\n") or len(raw)>1024:
            return 2
        frame=json.loads(raw)
        if frame["id"]!=index:
            return 2
        history.append(frame)
        if frame["status"]!="running":
            return 0
        if sys.argv[1]=="stall":
            time.sleep(5)
            return 2
        command=(reference if sys.argv[1]=="reference" else zero)(history)
        print(f"{index+1} {command}",flush=True)
    return 2

if __name__=="__main__":
    sys.exit(main())

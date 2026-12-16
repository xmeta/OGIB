"""Separate public reference for the version-1 session wire contract."""
import json
import re

DOMAINS = ("abstract", "causal", "memory", "engineering")
MASK = (1 << 64) - 1

def mix(x):
    x = (x + 0x9e3779b97f4a7c15) & MASK
    x = ((x ^ (x >> 30)) * 0xbf58476d1ce4e5b9) & MASK
    x = ((x ^ (x >> 27)) * 0x94d049bb133111eb) & MASK
    return x ^ (x >> 31)

def exact(actual, expected):
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(exact(actual[k], v) for k,v in expected.items())
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(exact(a,b) for a,b in zip(actual,expected))
    return actual == expected

def strict_json(raw):
    """Parse wire/plan bytes as strict UTF-8 JSON without a BOM."""
    # json.loads(bytes) auto-detects UTF-16/32 and strips UTF-8 BOMs.
    # Decode first so these encodings cannot satisfy the wire contract.
    decoded = raw.decode("utf-8", errors="strict")
    if decoded.startswith("\ufeff"):
        raise ValueError("JSON BOM is not permitted")
    def pairs(items):
        result = {}
        for k,v in items:
            if k in result:
                raise ValueError("duplicate key")
            result[k] = v
        return result
    def constant(_):
        raise ValueError("nonfinite number")
    return json.loads(decoded, object_pairs_hook=pairs, parse_constant=constant)

def uint(s, maximum):
    if not isinstance(s,str) or not re.fullmatch(r"0|[1-9][0-9]{0,19}",s):
        raise ValueError("noncanonical unsigned integer")
    n = int(s)
    if n > maximum:
        raise ValueError("integer out of range")
    return n

def expected_transcript(domain, seed, budget, requests, *, require_terminal=True):
    if domain not in DOMAINS or type(budget) is not int or not 0 <= budget <= 256:
        raise ValueError("invalid domain or budget")
    seed = uint(seed,MASK)
    if type(requests) is not list or len(requests) > 1024:
        raise ValueError("invalid requests")
    a,b,target = 1+mix(seed)%8, mix(seed^1)%20, 3+mix(seed^2)%8
    used,index = 0,0
    state = "running" if budget else "exhausted"
    def observation():
        if state != "running":
            return {"kind":"terminal"}
        if domain == "abstract":
            return {"kind":"abstract","examples":[[0,b],[1,a+b]],"target":target}
        if domain == "causal":
            return {"kind":"causal","target":target}
        if domain == "memory":
            return {"kind":"memory","event":[[7,a],[9,target],[7,b],[5,a+b],None][index],
                    "index":index,"target_key":7}
        return {"kind":"engineering","demand":target,"max_capacity":16}
    def envelope(id,o,err=None):
        return {"protocol":1,"id":id,"status":state,"used":used,"observation":o,"error":err}
    result = [envelope(0,observation())]
    for id,request in enumerate(requests,1):
        if state != "running" or type(request) is not str:
            raise ValueError("request after terminal or invalid request")
        if not re.fullmatch(r"(observe|advance|(?:probe|submit) (?:0|[1-9][0-9]{0,9}))",request):
            raise ValueError("invalid command")
        fields = request.split(" ")
        cmd = fields[0]
        n = uint(fields[1], (1<<32)-1) if len(fields)==2 else None
        if cmd == "observe":
            result.append(envelope(id,observation()))
            continue
        used += 1
        err = None
        o = None
        if cmd == "probe" and n <= 16 and domain in ("causal","engineering"):
            o = {"kind":"value","value":a*n+b if domain=="causal" else max(0,n-1)}
        elif cmd == "advance" and domain=="memory" and index<4:
            index += 1
            o = observation()
        elif cmd == "submit":
            if domain in ("abstract","causal"):
                passed = n == a*target+b
            elif domain=="memory":
                passed = index==4 and n==b
            else:
                passed = target+1 <= n <= 16
            state = "passed" if passed else "failed"
            o = {"kind":"terminal"}
        else:
            err = "invalid_action"
        if used == budget and state == "running":
            state = "exhausted"
        result.append(envelope(id,o,err))
    if require_terminal and state == "running":
        raise ValueError("incomplete planned session")
    return result

#!/usr/bin/env python3
"""Linux/POSIX trusted live policy harness; never execute untrusted agents."""
import copy
import hashlib
import json
import os
import pathlib
import re
import selectors
import subprocess
import sys
import time

import live_policies
import pilot_session_contract as contract

MAX_PLAN = 65536
MAX_FRAME = 1024
MAX_RESPONSES = 524288
MAX_REQUESTS = 1024
DEFAULT_TIMEOUT = 15

def digest(data):
    return hashlib.sha256(data).hexdigest()

def load_plan(raw):
    plan = contract.strict_json(raw)
    keys = {"schema","run_id","repeat","domain","seed","budget","source_revision","policy"}
    if type(plan) is not dict or plan.keys() != keys or type(plan["schema"]) is not int or plan["schema"] != 1:
        raise ValueError("invalid live plan")
    if type(plan["run_id"]) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", plan["run_id"]):
        raise ValueError("invalid run_id")
    if type(plan["repeat"]) is not int or not 0 <= plan["repeat"] <= 65535:
        raise ValueError("invalid repeat")
    if type(plan["source_revision"]) is not str or not re.fullmatch(r"[0-9a-f]{40}", plan["source_revision"]):
        raise ValueError("invalid declared revision")
    if type(plan["policy"]) is not str or plan["policy"] not in live_policies.POLICIES:
        raise ValueError("unknown policy")
    # Validate domain, seed and budget before creating a process.
    contract.expected_transcript(plan["domain"],plan["seed"],plan["budget"],[],require_terminal=False)
    return plan

class Transport:
    def __init__(self, child, deadline):
        self.child = child
        self.deadline = deadline
        self.pending = bytearray()
        self.raw = bytearray()
        self.eof = False
        self.selector = selectors.DefaultSelector()
        self.reader = child.stdout.fileno()
        self.writer = child.stdin.fileno()
        os.set_blocking(self.reader,False)
        os.set_blocking(self.writer,False)

    def close(self):
        self.selector.close()

    def remaining(self):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("session deadline exceeded")
        return left

    def ready(self, fd, mode):
        self.selector.register(fd,mode)
        try:
            if not self.selector.select(self.remaining()):
                raise TimeoutError("session deadline exceeded")
        finally:
            self.selector.unregister(fd)

    def read_chunk(self):
        if self.eof:
            return
        self.ready(self.reader,selectors.EVENT_READ)
        try:
            chunk = os.read(self.reader,4096)
        except BlockingIOError:
            return
        if not chunk:
            self.eof = True
            return
        if len(self.raw)+len(chunk)>MAX_RESPONSES:
            raise RuntimeError("response byte limit exceeded")
        self.raw.extend(chunk)
        self.pending.extend(chunk)

    def frame(self):
        while True:
            self.remaining()
            newline = self.pending.find(b"\n")
            if newline >= 0:
                if newline+1 > MAX_FRAME:
                    raise RuntimeError("response frame too large")
                raw = bytes(self.pending[:newline])
                del self.pending[:newline+1]
                if self.pending:
                    # Requests are strictly alternating, never pipelined.
                    raise RuntimeError("unsolicited response bytes")
                return contract.strict_json(raw)
            if len(self.pending)>=MAX_FRAME or self.eof:
                raise RuntimeError("oversized or incomplete response frame")
            self.read_chunk()

    def reject_waiting_output(self):
        # Reader is nonblocking. Detect already-queued bytes or EOF even
        # when the preceding frame was read in a separate chunk.
        if self.pending or self.eof:
            raise RuntimeError("unsolicited response bytes or EOF before request")
        self.remaining()
        try:
            chunk = os.read(self.reader,1)
        except BlockingIOError:
            return
        if not chunk:
            self.eof = True
        raise RuntimeError("unsolicited response bytes or EOF before request")

    def send(self, wire):
        offset=0
        while offset<len(wire):
            self.reject_waiting_output()
            # Watch both ends while waiting; stdout readiness is invalid
            # until the complete request has been written.
            self.selector.register(self.reader,selectors.EVENT_READ)
            try:
                self.selector.register(self.writer,selectors.EVENT_WRITE)
                try:
                    events=self.selector.select(self.remaining())
                    if not events:
                        raise TimeoutError("session deadline exceeded")
                    if any(key.fd==self.reader for key,mask in events):
                        raise RuntimeError("unsolicited response bytes or EOF before request")
                finally:
                    self.selector.unregister(self.writer)
            finally:
                self.selector.unregister(self.reader)
            self.reject_waiting_output()
            # Best-effort regression detection, not an atomic causal check.
            try:
                written=os.write(self.writer,wire[offset:])
            except BlockingIOError:
                continue
            if written<=0:
                raise RuntimeError("short request write")
            offset+=written

    def finish(self):
        self.child.stdin.close()
        while not self.eof:
            self.read_chunk()
            if self.pending:
                raise RuntimeError("unexpected bytes after terminal")
        if self.pending or self.child.wait(timeout=self.remaining()) != 0:
            raise RuntimeError("invalid session exit")

def exchange(exe, plan, timeout=DEFAULT_TIMEOUT):
    deadline=time.monotonic()+timeout
    child=subprocess.Popen([str(exe),"1",plan["domain"],plan["seed"],str(plan["budget"])],
                           stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                           bufsize=0)
    transport=None
    commands=[]
    request_bytes=bytearray()
    history=[]
    try:
        transport=Transport(child,deadline)
        for i in range(MAX_REQUESTS+1):
            actual=transport.frame()
            expected=contract.expected_transcript(plan["domain"],plan["seed"],plan["budget"],
                                                   commands,require_terminal=False)[-1]
            if not contract.exact(actual,expected):
                raise RuntimeError("live response contract mismatch")
            history.append(actual)
            if actual["status"]!="running":
                transport.finish()
                return bytes(request_bytes),bytes(transport.raw),actual
            if i==MAX_REQUESTS:
                raise RuntimeError("request quota exhausted")
            # Only the validated public response history is supplied to policy.
            command=live_policies.POLICIES[plan["policy"]](copy.deepcopy(history))
            commands.append(command)
            contract.expected_transcript(plan["domain"],plan["seed"],plan["budget"],
                                         commands,require_terminal=False)
            wire=f"{i+1} {command}\n".encode("ascii")
            if len(wire)>128:
                raise RuntimeError("request frame too large")
            transport.send(wire)
            request_bytes.extend(wire)
        raise RuntimeError("incomplete session")
    finally:
        # Direct child only; this is not a process-tree sandbox.
        try:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=2)
        finally:
            if transport is not None:
                transport.close()
            child.stdin.close()
            child.stdout.close()

def run(executable, plan_path, output, *, timeout=DEFAULT_TIMEOUT):
    with open(plan_path,"rb") as f:
        raw=f.read(MAX_PLAN+1)
    if len(raw)>MAX_PLAN:
        raise ValueError("plan exceeds limit")
    plan=load_plan(raw)
    exe=pathlib.Path(executable).resolve(strict=True)
    exe_hash=digest(exe.read_bytes())
    components={name:digest(pathlib.Path(path).read_bytes()) for name,path in (
        ("harness",__file__),("policies",live_policies.__file__),("reference",contract.__file__))}
    out=pathlib.Path(output)
    out.mkdir(mode=0o700,exist_ok=False)
    (out/"plan.json").write_bytes(raw)
    requests,responses,final=exchange(exe,plan,timeout)
    if digest(exe.read_bytes())!=exe_hash:
        raise RuntimeError("evaluator executable changed")
    for name,path in (("harness",__file__),("policies",live_policies.__file__),("reference",contract.__file__)):
        if digest(pathlib.Path(path).read_bytes())!=components[name]:
            raise RuntimeError("harness component changed")
    (out/"requests.txt").write_bytes(requests)
    (out/"responses.jsonl").write_bytes(responses)
    receipt={"schema":1,"kind":"live-public-pilot","public_pilot":True,"protocol":1,
             "run_id":plan["run_id"],"repeat":plan["repeat"],"policy":plan["policy"],
             "domain":plan["domain"],"seed":plan["seed"],"budget":plan["budget"],
             "declared_source_revision":plan["source_revision"],
             "executable_sha256":exe_hash,"component_sha256":components,
             "plan_sha256":digest(raw),"requests_sha256":digest(requests),
             "responses_sha256":digest(responses),"status":final["status"],"used":final["used"]}
    tmp=out/"receipt.json.tmp"
    try:
        with tmp.open("x",encoding="utf-8") as f:
            json.dump(receipt,f,sort_keys=True,indent=2,allow_nan=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,out/"receipt.json")
    finally:
        tmp.unlink(missing_ok=True)
    return receipt

def main():
    if len(sys.argv)!=4:
        print("usage: live_pilot.py TRUSTED_SESSION PLAN_JSON NEW_OUTPUT_DIR",file=sys.stderr)
        return 2
    try:
        print(json.dumps(run(*sys.argv[1:]),sort_keys=True))
        return 0
    except (OSError,ValueError,RuntimeError,RecursionError,subprocess.SubprocessError) as exc:
        print(f"invalid or incomplete live session: {exc}",file=sys.stderr)
        return 2

if __name__=="__main__":
    sys.exit(main())

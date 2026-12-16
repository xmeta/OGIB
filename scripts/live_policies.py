"""Trusted public baseline policies: observations only, never a world seed.

These are small task-aware baselines, not general intelligence or FC agents.
"""
def reference(history):
    initial = history[0]["observation"]
    current = history[-1]["observation"]
    kind = initial["kind"]
    if kind == "abstract":
        (_, b), (_, y) = initial["examples"]
        return f"submit {(y-b)*initial['target']+b}"
    if kind == "causal":
        if len(history) == 1:
            return "probe 0"
        if len(history) == 2:
            return "probe 1"
        b, y = history[1]["observation"]["value"], current["value"]
        return f"submit {(y-b)*initial['target']+b}"
    if kind == "memory":
        if current["index"] < 4:
            return "advance"
        values = [entry["observation"]["event"] for entry in history]
        latest = [event[1] for event in values
                  if event is not None and event[0] == current["target_key"]][-1]
        return f"submit {latest}"
    if kind == "engineering":
        return f"submit {initial['demand']+1}"
    raise ValueError("unsupported observation")

def zero(history):
    return "submit 0"

POLICIES = {"reference-v1": reference, "zero-v1": zero}

"""Independent public factory-buffer-v1 result contract.

No Rust implementation is imported. The reference uses unit-by-unit inventory
transfers from the public task specification; it is deliberately small and
bounded. This detects grader regressions, not adversarial execution provenance.
"""
import json

SCENARIOS = {
    "nominal": ([3]*8, [4]*8, [5]*8, [0]*8),
    "supply_shock": ([3,3,4,4,3,3,3,3], [4,4,0,0,6,5,5,5], [5]*8, [0]*8),
    "power_fault": ([3,3,4,4,4,3,3,3], [4]*8, [5,5,1,1,5,5,5,5], [0,0,0,0,1,1,0,0]),
}

def expected_grade(artifact):
    def reject(reason):
        return {"schema": 1, "passed": False, "rejection": reason}
    if len(artifact) != 10 or artifact[:6] != b"OGIBF1":
        return reject("format")
    machines, raw_cap, finished_cap, target = artifact[6:]
    if not (1 <= machines <= 8 and 4 <= raw_cap <= 12
            and 2 <= finished_cap <= 10 and 1 <= target <= finished_cap):
        return reject("bounds")
    cost = 3*machines + raw_cap + 2*finished_cap
    if cost > 48:
        return reject("build_budget")
    scenarios = []
    for name, series in SCENARIOS.items():
        raw, finished = 4, 2
        ticks = []
        for demand, supply, power, loss in zip(*series):
            accepted = made = delivered = 0
            for _ in range(supply):
                if raw == raw_cap:
                    break
                raw += 1
                accepted += 1
            for _ in range(max(0, machines-loss)):
                if power == 0 or raw == 0 or finished >= target:
                    break
                power -= 1
                raw -= 1
                finished += 1
                made += 1
            for _ in range(demand):
                if not finished:
                    break
                finished -= 1
                delivered += 1
            ticks.append({"raw_accepted": accepted, "produced": made,
                          "delivered": delivered, "unmet": demand-delivered,
                          "raw_stock": raw, "finished_stock": finished})
        scenarios.append({"id": name, "unmet": sum(t["unmet"] for t in ticks),
                          "produced": sum(t["produced"] for t in ticks), "ticks": ticks})
    return {"schema": 1, "passed": all(s["unmet"] == 0 for s in scenarios),
            "build_cost": cost, "scenarios": scenarios}

def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field: " + key)
        result[key] = value
    return result

def _reject_constant(value):
    raise ValueError("non-finite JSON constant: " + value)

def _same(actual, expected):
    # Python bool == int and float == int: never use loose equality alone.
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(
            _same(actual[key], value) for key, value in expected.items())
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(
            _same(a, b) for a, b in zip(actual, expected))
    return actual == expected

def validate_grade(stdout, returncode, artifact):
    if returncode not in (0, 1):
        raise RuntimeError(f"grader infrastructure error: {returncode}")
    # Trusted binary only; this bounds parsing, not subprocess output collection.
    if len(stdout) > 65536:
        raise RuntimeError("grader result exceeds contract size")
    try:
        actual = json.loads(stdout, object_pairs_hook=_unique_object,
                            parse_constant=_reject_constant)
    except (ValueError, RecursionError) as exc:
        raise RuntimeError("invalid grader JSON") from exc
    expected = expected_grade(artifact)
    if not _same(actual, expected) or returncode != (0 if expected["passed"] else 1):
        raise RuntimeError("grader result violates public factory contract")
    return actual

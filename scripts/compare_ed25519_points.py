"""Optional local differential test; requires trusted libsodium >= 1.0.21.

Not a runtime or CI dependency, no secret keys or network access.
Uses public deterministic scalar fixtures and arbitrary encodings.
"""
import collections
import ctypes
import ctypes.util
import random

import calibration_checkpoint as checkpoint

def main():
    name=ctypes.util.find_library("sodium")
    if not name:raise RuntimeError("trusted libsodium unavailable")
    lib=ctypes.CDLL(name)
    lib.sodium_version_string.restype=ctypes.c_char_p
    version=lib.sodium_version_string().decode("ascii")
    if tuple(map(int,version.split(".")))<(1,0,21):
        raise RuntimeError("libsodium >= 1.0.21 required for subgroup comparison")
    lib.crypto_core_ed25519_is_valid_point.argtypes=[ctypes.c_void_p]
    lib.crypto_core_ed25519_is_valid_point.restype=ctypes.c_int
    lib.crypto_scalarmult_ed25519_base_noclamp.argtypes=[ctypes.c_void_p,ctypes.c_void_p]
    lib.crypto_scalarmult_ed25519_base_noclamp.restype=ctypes.c_int
    if lib.sodium_init()<0:raise RuntimeError("libsodium initialization failed")
    rng=random.Random(7402026)
    counts=collections.Counter()
    def compare(raw,category):
        want=bool(lib.crypto_core_ed25519_is_valid_point(raw))
        try:checkpoint.validate_public_point(raw);got=True
        except ValueError:got=False
        if got!=want:raise AssertionError((category,raw.hex(),got,want))
        counts[(category,got)]+=1
    for _ in range(512):
        scalar=rng.randrange(1,checkpoint.L).to_bytes(32,"little")
        out=ctypes.create_string_buffer(32)
        if lib.crypto_scalarmult_ed25519_base_noclamp(out,scalar)!=0:
            raise RuntimeError("fixture generation failed")
        raw=out.raw;compare(raw,"prime")
        value=int.from_bytes(raw,"little");y=value&((1<<255)-1)
        mixed=((-y)%checkpoint.P|((1-(value>>255))<<255)).to_bytes(32,"little")
        compare(mixed,"mixed-2L")
    for _ in range(2048):compare(rng.randbytes(32),"arbitrary")
    for y in (0,1,checkpoint.P-1,checkpoint.P,checkpoint.P+1,2**255-1):
        for sign in (0,1):compare((y|(sign<<255)).to_bytes(32,"little"),"boundary")
    print("libsodium",version,"seed",7402026,"counts",dict(counts),"total",sum(counts.values()))

if __name__=="__main__":main()

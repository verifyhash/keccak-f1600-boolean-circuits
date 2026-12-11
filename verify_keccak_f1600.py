#!/usr/bin/env python3
"""
Standalone, zero-dependency verifier for the Keccak-f[1600] Boolean circuits.

Checks performed for every circuit in circuits/index.json:
  1. Strict SLP parse: basis strictly subset of {AND, XOR, XNOR} (0 NOT gates),
     single assignment per wire, topological order, 1600 inputs x0..x1599,
     1600 outputs y0..y1599.
  2. Exact metric recomputation (total_gates, AND, XOR, XNOR, NOT, gate_depth,
     and_depth, dead_gates) matching circuits/index.json and the filename.
  3. Reference FIPS 202 Keccak-f[1600] (LFSR-derived round constants) cross-checked
     against Python hashlib SHA3-256, SHA3-512, SHAKE128, and SHAKE256.
  4. Bitsliced evaluation on 260 vectors: all-zeros, SHA3-256(""), SHA3-256("abc"),
     SHA3-512("abc"), plus 256 deterministic pseudo-random 1600-bit states.
  5. Negative mutation control: flipping the last gate must fail verification.
"""
import hashlib
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

ROTS = [
    [0, 36, 3, 41, 18],
    [1, 44, 10, 45, 2],
    [62, 6, 43, 15, 61],
    [28, 55, 25, 21, 56],
    [27, 20, 39, 8, 14],
]


def fips202_round_constants():
    """Derive all 24 Keccak-f[1600] iota round constants from the FIPS 202 LFSR."""
    rcs = []
    r = 1
    for _ in range(24):
        c = 0
        for j in range(7):
            bit = r & 1
            r = (r << 1) ^ (0x71 if (r & 0x80) else 0)
            r &= 0xFF
            if bit:
                c |= 1 << ((1 << j) - 1)
        rcs.append(c)
    return rcs


RC = fips202_round_constants()


def rotl64(v, r):
    return ((v << r) | (v >> (64 - r))) & 0xFFFFFFFFFFFFFFFF


def keccak_f1600_ref(state_bytes):
    """Canonical FIPS 202 Keccak-f[1600] over a 200-byte state (little-endian lanes)."""
    lanes = [
        [int.from_bytes(state_bytes[8 * (x + 5 * y) : 8 * (x + 5 * y) + 8], "little") for y in range(5)]
        for x in range(5)
    ]
    for rc in RC:
        C = [lanes[x][0] ^ lanes[x][1] ^ lanes[x][2] ^ lanes[x][3] ^ lanes[x][4] for x in range(5)]
        D = [C[(x - 1) % 5] ^ rotl64(C[(x + 1) % 5], 1) for x in range(5)]
        lanes = [[lanes[x][y] ^ D[x] for y in range(5)] for x in range(5)]
        B = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                B[y][(2 * x + 3 * y) % 5] = rotl64(lanes[x][y], ROTS[x][y])
        lanes = [
            [B[x][y] ^ ((~B[(x + 1) % 5][y] & 0xFFFFFFFFFFFFFFFF) & B[(x + 2) % 5][y]) for y in range(5)]
            for x in range(5)
        ]
        lanes[0][0] ^= rc
    out = bytearray(200)
    for y in range(5):
        for x in range(5):
            out[8 * (x + 5 * y) : 8 * (x + 5 * y) + 8] = lanes[x][y].to_bytes(8, "little")
    return bytes(out)


def sha3_single_block_state(msg, rate_bytes, domain_byte=0x06):
    assert len(msg) < rate_bytes
    buf = bytearray(200)
    buf[: len(msg)] = msg
    buf[len(msg)] ^= domain_byte
    buf[rate_bytes - 1] ^= 0x80
    return bytes(buf)


def self_check_reference():
    s0 = sha3_single_block_state(b"", 136, 0x06)
    assert keccak_f1600_ref(s0)[:32] == hashlib.sha3_256(b"").digest()
    s1 = sha3_single_block_state(b"abc", 136, 0x06)
    assert keccak_f1600_ref(s1)[:32] == hashlib.sha3_256(b"abc").digest()
    s2 = sha3_single_block_state(b"abc", 72, 0x06)
    assert keccak_f1600_ref(s2)[:64] == hashlib.sha3_512(b"abc").digest()
    s3 = sha3_single_block_state(b"abc", 168, 0x1F)
    assert keccak_f1600_ref(s3)[:32] == hashlib.shake_128(b"abc").digest(32)
    s4 = sha3_single_block_state(b"abc", 136, 0x1F)
    assert keccak_f1600_ref(s4)[:64] == hashlib.shake_256(b"abc").digest(64)


def parse_slp(path):
    inputs = None
    outputs = None
    gates = []
    defined = set()
    with open(path, "r", encoding="utf-8") as f:
        for lineno, raw in enumerate(f, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("Inputs:"):
                assert inputs is None, f"{path}:{lineno}: duplicate Inputs"
                inputs = line.split()[1:]
                defined.update(inputs)
                continue
            if line.startswith("Outputs:"):
                assert outputs is None, f"{path}:{lineno}: duplicate Outputs"
                outputs = line.split()[1:]
                continue
            parts = line.split()
            assert len(parts) == 4, f"{path}:{lineno}: bad gate line: {line}"
            op, out, a, b = parts
            assert op in ("AND", "XOR", "XNOR"), f"{path}:{lineno}: forbidden op {op}"
            assert a in defined and b in defined, f"{path}:{lineno}: undefined operand ({a}, {b})"
            assert out not in defined, f"{path}:{lineno}: duplicate assignment to {out}"
            defined.add(out)
            gates.append((op, out, a, b))
    assert inputs == [f"x{i}" for i in range(1600)], f"{path}: unexpected Inputs header"
    assert outputs == [f"y{i}" for i in range(1600)], f"{path}: unexpected Outputs header"
    for y in outputs:
        assert y in defined, f"{path}: output {y} never assigned"
    return inputs, outputs, gates


def compute_stats(inputs, outputs, gates):
    depth = {w: 0 for w in inputs}
    adepth = {w: 0 for w in inputs}
    counts = {"AND": 0, "XOR": 0, "XNOR": 0}
    for op, out, a, b in gates:
        counts[op] += 1
        depth[out] = max(depth[a], depth[b]) + 1
        adepth[out] = max(adepth[a], adepth[b]) + (1 if op == "AND" else 0)
    live = set(outputs)
    for _, out, a, b in reversed(gates):
        if out in live:
            live.add(a)
            live.add(b)
    dead = sum(1 for _, out, _, _ in gates if out not in live)
    return {
        "total_gates": len(gates),
        "and": counts["AND"],
        "xor": counts["XOR"],
        "xnor": counts["XNOR"],
        "not": 0,
        "gate_depth": max(depth[y] for y in outputs),
        "and_depth": max(adepth[y] for y in outputs),
        "dead_gates": dead,
    }


def eval_bitsliced(inputs, outputs, gates, vecs):
    n = len(vecs)
    mask = (1 << n) - 1
    vals = {}
    for i, w in enumerate(inputs):
        bidx, bit = i // 8, i % 8
        v = 0
        for k, vec in enumerate(vecs):
            if (vec[bidx] >> bit) & 1:
                v |= 1 << k
        vals[w] = v
    for op, out, a, b in gates:
        va, vb = vals[a], vals[b]
        if op == "AND":
            vals[out] = va & vb
        elif op == "XOR":
            vals[out] = va ^ vb
        elif op == "XNOR":
            vals[out] = (va ^ vb) ^ mask
        else:
            raise ValueError(op)
    return [vals[y] for y in outputs]


def pack_refs(refs):
    packed = []
    for i in range(1600):
        bidx, bit = i // 8, i % 8
        v = 0
        for k, ref in enumerate(refs):
            if (ref[bidx] >> bit) & 1:
                v |= 1 << k
        packed.append(v)
    return packed


def main():
    self_check_reference()
    print("[PASS] Reference FIPS 202 Keccak-f[1600] cross-checked against hashlib SHA3-256/512 and SHAKE128/256.")

    rng = random.Random(20261212)
    vecs = [
        bytes(200),
        sha3_single_block_state(b"", 136, 0x06),
        sha3_single_block_state(b"abc", 136, 0x06),
        sha3_single_block_state(b"abc", 72, 0x06),
    ] + [rng.randbytes(200) for _ in range(256)]
    refs = [keccak_f1600_ref(v) for v in vecs]
    expected = pack_refs(refs)

    idx_path = os.path.join(HERE, "circuits", "index.json")
    with open(idx_path, "r", encoding="utf-8") as f:
        entries = json.load(f)

    fn_re = re.compile(r"_a(\d+)_ad(\d+)_g(\d+)_gd(\d+)\.slp$")
    for rec in entries:
        rel = rec["file"]
        path = os.path.join(HERE, rel)
        inputs, outputs, gates = parse_slp(path)
        st = compute_stats(inputs, outputs, gates)
        for key in ("total_gates", "and", "xor", "xnor", "not", "gate_depth", "and_depth", "dead_gates"):
            assert st[key] == rec[key], f"{rel}: {key} mismatch ({st[key]} vs index {rec[key]})"
        assert st["not"] == 0 and st["dead_gates"] == 0, f"{rel}: nonzero NOT or dead gates"

        m = fn_re.search(rel)
        assert m, f"{rel}: filename does not encode stats"
        fa, fad, fg, fgd = map(int, m.groups())
        assert (fa, fad, fg, fgd) == (st["and"], st["and_depth"], st["total_gates"], st["gate_depth"]), (
            f"{rel}: filename stats mismatch"
        )

        got = eval_bitsliced(inputs, outputs, gates, vecs)
        assert got == expected, f"{rel}: bitsliced evaluation mismatch on {len(vecs)} vectors"

        # Negative mutation control: flip last gate XOR<->XNOR (or AND->XOR) and confirm mismatch
        op, out, a, b = gates[-1]
        mut_op = "XNOR" if op == "XOR" else ("XOR" if op == "XNOR" else "XOR")
        mut_gates = gates[:-1] + [(mut_op, out, a, b)]
        mut_got = eval_bitsliced(inputs, outputs, mut_gates, vecs[:4])
        assert mut_got != pack_refs(refs[:4]), f"{rel}: negative mutation test failed to detect corrupted gate"

        print(
            f"[PASS] {rec['name']:28s} | A={st['and']} AD={st['and_depth']} "
            f"G={st['total_gates']} (XOR={st['xor']} XNOR={st['xnor']}) GD={st['gate_depth']} "
            f"dead=0 | {len(vecs)} vecs + mutation control"
        )

    print(f"\nALL {len(entries)} KECCAK-f[1600] CIRCUITS VERIFIED 100%.")


if __name__ == "__main__":
    main()

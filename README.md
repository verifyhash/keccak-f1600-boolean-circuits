# Keccak-f[1600] Zero-NOT Boolean Circuits (5-Point Pareto Frontier)

Five verified, zero-NOT, zero-dead-gate straight-line Boolean circuits over `{AND, XOR, XNOR}` implementing the full 24-round FIPS 202 **Keccak-f[1600]** permutation (the core primitive of SHA-3 and SHAKE).

## Headline Results

Compared against the widely used public **Bristol Fashion** `Keccak_f.txt` circuit (`38,400` AND, `AD = 24`, `115,200` XOR, `38,486` INV, `192,086` total gates, total gate depth `GD = 193`; source: [nigelsmart.github.io/MPC-Circuits](https://nigelsmart.github.io/MPC-Circuits/Keccak_f.txt)), all five circuits retain the `38,400`-AND / `AD = 24` multiplicative footprint while eliminating all `38,486` inverter gates (`0 NOT`):

- **Lowest total gates in this release (`keccak_f1600_min_gate`):** **`176,640` total gates** (`-15,446` gates / `-8.04%`), **`GD = 169`** (`-24` levels / `-12.44%`), `0 NOT`. Strictly dominates Bristol Fashion `Keccak_f.txt` on total gates, total depth, and inverter count at identical `#AND` and `AD`.
- **Compact uniform-exit (`keccak_f1600_compact_d168`):** **`177,280` total gates** (`-14,806` gates), **`GD = 168`** (`-25` levels), `0 NOT`. Also strictly dominates Bristol Fashion `Keccak_f.txt`.
- **Balanced (`keccak_f1600_balanced_d161`):** **`190,720` total gates** (`-1,366` gates), **`GD = 161`** (`-32` levels), `0 NOT`. Still strictly smaller and shallower than Bristol Fashion `Keccak_f.txt` simultaneously.
- **Lowest total depth in this release (`keccak_f1600_min_depth`):** **`GD = 144`** (`-49` levels / `-25.39%`, exactly `6` gate levels per round across 24 rounds) at `223,040` total gates and `0 NOT`.

## Comparison Table

All metrics below are computed directly from the circuit files (Bristol Fashion `Keccak_f.txt` measured directly from the upstream file; all five VerifyHash `.slp` files verified against `circuits/index.json`).

| Circuit | `#AND` | `AD` | Total Gates | `#XOR` | `#XNOR` | `#NOT/INV` | `GD` | Delta vs Bristol Fashion |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Bristol Fashion `Keccak_f.txt` (Smart et al.) | `38,400` | `24` | `192,086` | `115,200` | `0` | `38,486` | `193` | Reference baseline (`{AND, XOR, INV}`) |
| `keccak_f1600_min_gate` | `38,400` | `24` | **`176,640`** | `84,566` | `53,674` | `0` | **`169`** | `-15,446g` (-8.04%), `-24 GD` (-12.44%), `0 NOT` |
| `keccak_f1600_compact_d168` | `38,400` | `24` | **`177,280`** | `87,438` | `51,442` | `0` | **`168`** | `-14,806g` (-7.71%), `-25 GD` (-12.95%), `0 NOT` |
| `keccak_f1600_balanced_d161` | `38,400` | `24` | **`190,720`** | `105,358` | `46,962` | `0` | **`161`** | `-1,366g` (-0.71%), `-32 GD` (-16.58%), `0 NOT` |
| `keccak_f1600_mid_d156` | `38,400` | `24` | **`200,320`** | `118,158` | `43,762` | `0` | **`156`** | `+8,234g` (+4.29%), `-37 GD` (-19.17%), `0 NOT` |
| `keccak_f1600_min_depth` | `38,400` | `24` | **`223,040`** | `147,918` | `36,722` | `0` | **`144`** | `+30,954g` (+16.11%), `-49 GD` (-25.39%), `0 NOT` |

> **Note on gate basis and bit ordering:** Bristol Fashion `Keccak_f.txt` uses the `{AND, XOR, INV}` basis and byte-reversed state wire ordering (verified to match FIPS 202 `SHA3-256("")` under byte reversal). The circuits in this release use the standard MPC/FHE `{AND, XOR, XNOR}` basis (`0 NOT`, where both `XOR` and `XNOR` are free linear gates in free-XOR garbled circuits and secret-sharing MPC) and canonical FIPS 202 little-endian lane bit ordering: input wire `x_(64*(x + 5*y) + z)` is bit `z` of lane `(x, y)` (equivalently bit `i % 8` of state byte `i // 8` for `i = 0..1599`). Reordering input/output wires is a zero-gate renaming and does not change any gate count or depth metric.

## Algebraic Construction

Each circuit composes exact algebraic transformations across all 24 rounds of `Keccak-f[1600]` (`θ`, `ρ`, `π`, `χ`, `ι`):

1. **Zero-gate `ρ`, `π`, and `ι`:** Bit rotations (`ρ`) and lane permutations (`π`) are wire renamings (`0` gates). All 24 `ι` round constants on lane `(0, 0)` are folded directly into the final `XOR`/`XNOR` gate polarity of `χ` (`0` extra gates, `0` extra depth).
2. **13-gate polarity-shifted `χ₅` (`5 AND + 8 XOR/XNOR`, `0 NOT`):** By absorbing the row input polarity mask `p = (1, 1, 1, 0, 1)` into the dedicated final `XOR -> XNOR` gate of the preceding `θ` layer (zero gate/depth overhead on all 24 rounds, including round 0), the 5-bit nonlinear row map `y_i = a_i ^ (~a_(i+1) & a_(i+2))` factors with one shared pre-XOR `t01 = w0 ^ w1` (reused in both `m4 = w0 & t01` and `y0 = XNOR(t01, m0)`) and one shared post-XOR `t34 = w3 ^ w4` (reused in both `y3 = XOR(t34, m3)` and `t234 = t34 ^ w2`, `y2 = XOR(t234, m2)`). This reduces `χ₅` from `15` gates (`5 AND + 5 XOR + 5 INV`) to `13` gates (`5 AND + 8 XOR/XNOR`, saving `640` gates per round and `15,360` gates over 24 rounds relative to a 15-gate `χ₅`), with output depth profile `[2, 2, 3, 2, 3]`.
3. **14-gate single-late-bit `χ₅` (`5 AND + 9 XOR/XNOR`, `0 NOT`):** Using polarity mask `p = (1, 1, 0, 0, 0)` absorbed into `θ` and sharing `t = w4 ^ w0` between `y4 = XOR(t, m4)` and `y3 = XNOR(t ^ w3, m3)` yields output depth profile `[2, 2, 2, 3, 2]` (only one depth-3 output per 5-bit row).
4. **15-gate uniform depth-2 `χ₅` (`5 AND + 10 XOR/XNOR`, `0 NOT`):** Rewriting `a_i ^ (~a_(i+1) & a_(i+2)) = (a_i ^ a_(i+2)) ^ (a_(i+1) & a_(i+2))` computes `s_i = a_i ^ a_(i+2)` in parallel with `m_i = a_(i+1) & a_(i+2)`, achieving uniform depth `2` (`[2, 2, 2, 2, 2]`). Used on round 23 whenever `GD <= 168` to remove the final-round late bit for `+640` (vs `chi13`) or `+320` (vs `chi14`) gates.
5. **Cyclic row shift and depth-4 `θ` scheduling:** Shifting the `χ₅` polarity pattern cyclically by row index `y` distributes late bits evenly across all 5 columns entering the next round's `θ`:
   - In standard depth-5 `θ` (`3,200` XOR/XNOR per round), each column has `3` early bits (`d+2`) and `2` late bits (`d+3`) after `chi13`; pairing the two late bits as `((e0 ^ e1) ^ e2) ^ (l0 ^ l1)` produces `C[x, z]` at depth `d+5`, `D[x, z]` at `d+6`, and `A'[x, y, z]` at `d+7` (`7` gate levels per round, zero depth penalty from the two late bits).
   - In depth-4 `θ` (`4,800` XOR/XNOR per round), each column has `4` early bits (`d+2`) and `1` late bit (`d+3`) after `chi14`; splitting `D[x, z]` into `Q[x, z] = late[x-1, z] ^ late[x+1, z-1]` (depth `d+4`) and `P[x, z] = u2[x-1, z] ^ u2[x+1, z-1]` (depth `d+5`, where `u2` is the balanced 4-way XOR of the early bits) yields `R = state ^ Q` at `d+5` and `A' = R ^ P` at `d+6` (`6` gate levels per round, reaching `GD = 144` across all 24 rounds).

## Verification

Run the standalone, zero-dependency verifier:

```bash
python3 verify_keccak_f1600.py
sha256sum -c SHA256SUMS
```

`verify_keccak_f1600.py` derives the 24 FIPS 202 round constants from the LFSR, cross-checks the reference `Keccak-f[1600]` implementation against Python's `hashlib` (`SHA3-256`, `SHA3-512`, `SHAKE128`, `SHAKE256`), strictly parses every `.slp` circuit, recomputes all gate and depth metrics against `circuits/index.json` and the filenames, evaluates all 5 circuits bitsliced on 260 test vectors (all-zeros, `SHA3-256("")`, `SHA3-256("abc")`, `SHA3-512("abc")`, and 256 deterministic random 1600-bit states), and runs a negative last-gate mutation control on each circuit.

## References

- NIST, *SHA-3 Standard: Permutation-Based Hash and Extendable-Output Functions*, FIPS PUB 202 (August 2015).
- N. P. Smart et al., *Bristol Fashion MPC Circuits* (`Keccak_f.txt`), [https://nigelsmart.github.io/MPC-Circuits/](https://nigelsmart.github.io/MPC-Circuits/).
- G. Bertoni, J. Daemen, M. Peeters, G. Van Assche, *Keccak Implementation Overview*, version 3.2 (2012).
- K. Stoffelen, *Optimizing S-box Implementations for Several Criteria using SAT Solvers*, FSE 2016 / IACR ePrint 2016/198.
- F. Zhang, Z. Huang, *Optimizing S-box Implementations Using SAT Solvers: Revisited*, IACR ePrint 2023/1721.

## License

MIT License — see [LICENSE](LICENSE).

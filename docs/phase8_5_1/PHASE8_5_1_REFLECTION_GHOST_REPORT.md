# PHASE 8.5.1 — REFLECTION & GHOST EVIDENCE REPORT

## 1. First-Order Image-Source Reflection Kernel
Implemented in [`network_intelligence/phase8_5/geometry/reflection_kernel.py`](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase8_5/geometry/reflection_kernel.py):
- Selects front-facing building facades within `max_facade_range_m` (`150.0 m`) of the midpoint/endpoints using `MunichFacadeModel` outward unit normals.
- Reflects the TX position across the infinite facade plane (`image_source`) while testing 2D segment intersection onto the finite facade edge (`u in [0, 1]`) and checking 3D reflection point elevation inside `[min_z, max_z]`.
- Verifies secondary occlusion on both reflection legs (`tx -> reflection_point` and `reflection_point -> rx`) while ignoring self-intersection with the reflecting building ID (`ignore_building_id=facade.building_id`).
- Computes geometry-only quantities (`ReflectionCandidate`: stable `candidate_id`, `facade_id`, `building_id`, `reflection_point_m`, `path_length_m`, `direct_length_m`, `excess_path_length_m`, `propagation_delay_ns`, visibility flags, grazing angle). No uncalibrated material permittivities, reflection losses, or fake SNR gains are invented.

## 2. Reflection/Ghost Evidence Discrimination Interface
`ReflectionKernel.assess_track_reflection_evidence(...)` evaluates a track against active reference physical entities and observing gNBs without blindly deleting tracks near buildings:
- `GEOMETRICALLY_PLAUSIBLE_TARGET`: No matching 1st-order mirror locus and direct LoS or multi-sensor observation is present.
- `REFLECTION_CONSISTENT_GHOST`: Track aligns in AoA (`<= 12 deg`) and monostatic mirror image / bistatic ellipsoid path length (`<= 10 m`) with a valid finite-facade reflection from an active target, AND lacks dual-sensor high-confidence direct-LoS corroboration.
- `AMBIGUOUS_CANDIDATE`: Matches a geometric reflection locus yet retains dual-sensor direct-LoS high-confidence support (`track_confidence >= 0.78`), OR is a single-sensor NLoS track without a 1st-order mirror match (e.g., genuine diffracted NLoS UAV) — flagged rather than deleted.
- `INSUFFICIENT_GEOMETRY`: Missing valid 3D position or receiver geometry.

## 3. Controlled Fixture Evaluation Metrics
Tested on 7 controlled plaza/edge fixtures (`G1`–`G3` mirror ghosts including monostatic mirror behind wall + exact bistatic-ellipsoid locus off `gNB_backup`, plus `R1`–`R4` edge LoS, genuine NLoS behind `corner_block`, crossing target, and open LoS target) in [`tests/phase8_5_1/test_ghost_discrimination.py`](file:///c:/Mugi/Projects/Athersense/tests/phase8_5_1/test_ghost_discrimination.py):

| Metric | Measured Result (Controlled 7-Target Plaza Fixture) |
|---|---|
| True Positives (Ghosts Flagged) | 3 / 3 |
| False Positives (Real Targets Rejected) | 0 / 4 |
| Precision | 1.00 |
| Recall | 1.00 |
| False Rejection Rate (FPR) | 0.00 |
| False Acceptance Rate (FNR) | 0.00 |

**Honest Limitation:** These controlled fixture results demonstrate exact physical consistency for single-bounce specular reflections across vertical planar facades; they do **not** claim full resolution of open-plaza double-bounce multipath (`HFUS_007` multi-bounce/clutter ghosts in `phase8_4_7`) on live Sionna radar cubes, which remains a multi-bounce / micro-Doppler problem outside Stage 8.5.1.

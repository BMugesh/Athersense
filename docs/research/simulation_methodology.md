# Simulation Methodology

Urban propagation is simulated using `sionna.rt.load_scene(rt.scene.munich)` at $f_c = 28\text{ GHz}$ with `max_depth = 2`, `samples_per_src = 10000`, `los = True`, `specular_reflection = True`, and `diffraction = True`.

- **Two-Pass Solving:** Pass 1 (`max_depth = 0`, `diffraction = False`) establishes ground-truth direct LoS availability (`los_available`) per gNB. Pass 2 (`max_depth = 2`, `diffraction = True`) computes full multipath CIR/CFR.
- **Link Budget Abstraction:**
  $$N_0 = -174 + 10\log_{10}(B) + \text{NF} = -87\text{ dBm}, \quad \text{SNR} = P_{\text{tx}} + 10\log_{10}(\bar{G}_{\text{CFR}}) - L_{\text{impl}} - N_0$$
  where $P_{\text{tx}} = 30\text{ dBm}$ (`gNB_primary`) or $28\text{ dBm}$ (`gNB_backup`), $B = 100\text{ MHz}$, $\text{NF} = 7\text{ dB}$, and $L_{\text{impl}} = 3\text{ dB}$.
- **Geometry Validation:** Every trajectory point is checked for `clearance_m = 1.0 m` against all Munich building meshes via vectorized 6-direction Mitsuba ray intersection.

![Urban Simulation Scenario](figures/02_urban_simulation_scenario.png)

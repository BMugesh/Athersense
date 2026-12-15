# Channel Characterization

Across the Munich 28 GHz trajectories, propagation exhibits three distinct regimes:
1. **LoS Multipath:** High SNR (`> 10 dB`), low RMS delay spread, and strong direct path dominance.
2. **Shadow-Boundary Diffraction:** Grazing diffraction around Neues Rathaus corners (`excess_first_arrival_ns < 1.0 ns`) where SNR drops rapidly as the drone enters shadow.
3. **Deep NLoS / Urban Canyon:** Direct LoS blocked; propagation relies on specular wall reflections and diffraction with elevated RMS delay spread and frequent outage (`SNR < 0 dB`).

![LoS/NLoS Transitions](figures/04_los_nlos_transitions.png)
![Doppler Characteristics](figures/06_doppler_characteristics.png)
![Delay Spread Characteristics](figures/07_delay_spread_characteristics.png)

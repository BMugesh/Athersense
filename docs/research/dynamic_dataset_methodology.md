# Dynamic Dataset Methodology

- **Phase 3 Baseline Dataset:** 8 trajectories, 424 samples (`5` train / `1` val / `2` test) at `dt = 0.25 s`.
- **Phase 7 Expanded Dataset (`datasets/phase7/expanded_dynamic_dataset.csv`):** 16 new trajectories, 616 samples (`8` train / `2` val / `6` test) across **8 scenario categories**: `OPEN_LOS`, `URBAN_LOS`, `URBAN_NLOS`, `BUILDING_EDGE_DIFFRACTION`, `REFLECTION_DOMINATED`, `LOS_NLOS_TRANSITION`, `BACKUP_LINK_RECOVERY`, and `HIGH_MOBILITY`.
- **Validation:** 0 duplicate timestamps, 0 ordering errors, 0 invalid coordinates, 0 infinite values, 0 label inconsistencies, `los_fraction = 0.659`, `degradation_fraction = 0.338`, `outage_fraction = 0.136`.

![Drone Trajectories](figures/03_drone_trajectories.png)
![Dataset Distribution](figures/08_dataset_distribution.png)

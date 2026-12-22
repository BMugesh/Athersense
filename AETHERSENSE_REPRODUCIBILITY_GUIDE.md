# AetherSense Research Edition — Reproducibility Guide

## Requirements
- OS: Windows 10/11 (PowerShell 5.1+) — Python 3.11+ & Node.js 20+
- Python Environment: `C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe` (`Python 3.11.18`)
- Node.js / npm: `v24.12.0` / `11.6.2`
- Physical RF hardware: **None required**

## Step-by-Step Verification & Reproduction
```powershell
$PY = "C:\Users\Mugi\anaconda3\envs\aethersense-rt\python.exe"

# 1. Verify frozen Phase 10.1 SHA-256 hashes & dataset/isolation invariants
& $PY -m pytest -q tests/test_phase21_reproducibility_and_isolation.py

# 2. Regenerate Phase 13 centralized scenario catalogue (~15 s)
& $PY simulation\scenario_catalogue.py

# 3. Reproduce Phase 14 generalization, conformal & robustness evaluation (~40 s)
& $PY simulation\phase14_generalization_eval.py

# 4. Reproduce Phase 15 adverse-regime Indoor benchmark + Holm-Bonferroni stats (~100 s)
& $PY simulation\phase15_benchmark.py

# 5. Reproduce Phase 20 Delta-SNR, causal ACI & Pareto frontier experiments (~90 s)
& $PY simulation\phase20_scientific_strengthening.py

# 6. Regenerate Phase 21 dataset manifest, registry schema & CSV/JSON bundles (~5 s)
& $PY simulation\phase21_reproducibility.py

# 7. Run Phase 18 API/WS/RSS profiler (~25 s)
& $PY simulation\phase18_profile.py

# 8. Build frontend & launch platform on http://127.0.0.1:8000
Push-Location dashboard; npm run build; Pop-Location
& $PY run_aethersense.py serve --host 127.0.0.1 --port 8000
```

## Troubleshooting
- Always use the `aethersense-rt` Conda Python (not system Python 3.13) for PyTorch/Sionna tests.
- `jitc_llvm_init(): LLVM API initialization failed ..` on CPU-only/no-LLVM hosts is benign and does not affect tests or Indoor/geometric runs.
- `DeprecationWarning` on legacy Phase 4 `los_to_nlos` is expected when historical replay models load.

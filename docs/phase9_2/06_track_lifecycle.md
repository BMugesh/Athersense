# Phase 9.2 — Track Lifecycle & Transition Policy

Implemented in [cooperative_fusion.py](file:///c:/Mugi/Projects/Athersense/network_intelligence/phase9_2/cooperative_fusion.py).

## 1. Explicit Lifecycle States (`TrackLifecycleState`)

| State | Operational Trust | Transition / Entry Rule |
|---|---|---|
| `TENTATIVE` | Low (`conf <= 0.58`), `valid=True` | Newly initialized cluster; single detections ALWAYS start `TENTATIVE` (`confirm_m >= 2` enforced). |
| `CONFIRMED` | Full (`valid=True`) | Requires `sum(recent_hits[-confirm_n:]) >= confirm_m` (`2`-of-`3` default) across `hits >= confirm_m`. |
| `COASTING` | Degraded (`valid=True`, decayed conf) | `CONFIRMED` track with `1 <= missed_streak <= max_coast_frames` (`3` default). EKF predicts state and grows `P`. |
| `STALE` | **Untrusted** (`valid=False`, `conf <= 0.30`) | `missed_streak` in `(max_coast_frames, max_stale_frames]` (`4..6` default). Excluded from operational allocation. |
| `EXPIRED` | Purged (`valid=False`, `conf=0.0`) | `TENTATIVE` missed `>= max_missed_tentative` (`2`), or confirmed/stale missed `> max_stale_frames` (`6`). |

## 2. Reacquisition & Continuity

- If a temporarily missed object reappears within `1.35 * association_gate_m` while `COASTING` or `STALE`, it re-associates to the existing `_InternalTrack`, preserves its `track_id` (`FTRK_XXXX`), resets `missed_streak = 0`, and transitions back to `CONFIRMED` (`test_11_track_identity_switch_and_reappearance_handling`).
- Verified in `test_05_track_lifecycle_five_states` across all 5 state transitions with zero oracle assistance.

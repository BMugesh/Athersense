"""6-state Constant-Velocity EKF (and 9-state CA-EKF comparison) for 3D monostatic radar tracking."""

from __future__ import annotations

from typing import Sequence, Tuple

import numpy as np

from sensing.detection.detection_models import DetectionRecord


def wrap_angle_rad(angle_rad: float) -> float:
    return float(np.arctan2(np.sin(angle_rad), np.cos(angle_rad)))


class RadarEkf6State:
    """6-state Constant-Velocity Extended Kalman Filter: x = [x, y, z, vx, vy, vz]^T.

    Measurement vector: z = [range_m, zenith_theta_rad, azimuth_phi_rad, radial_velocity_mps]^T.
    """

    def __init__(
        self,
        sensor_pos: Sequence[float],
        process_accel_std: float = 2.5,
        meas_std_range_m: float = 1.0,
        meas_std_angle_deg: float = 6.0,
        meas_std_vr_mps: float = 0.6,
    ) -> None:
        self.sensor_pos = np.asarray(sensor_pos, dtype=np.float64)
        self.sigma_a = float(process_accel_std)
        self.R_cov = np.diag(
            [
                meas_std_range_m ** 2,
                np.deg2rad(meas_std_angle_deg) ** 2,
                np.deg2rad(meas_std_angle_deg) ** 2,
                meas_std_vr_mps ** 2,
            ]
        )

    def init_from_detection(self, det: DetectionRecord) -> Tuple[np.ndarray, np.ndarray]:
        """Initialize [x, y, z, vx, vy, vz] from a single radar detection (no GT access)."""
        pos = np.array([det.est_x_m, det.est_y_m, det.est_z_m], dtype=np.float64)
        rel = pos - self.sensor_pos
        rng = max(float(np.linalg.norm(rel)), 1e-6)
        u_hat = rel / rng
        v_init = float(det.est_radial_velocity_mps) * u_hat

        x0 = np.concatenate([pos, v_init])
        p0 = np.diag([4.0, 4.0, 6.0, 12.0 ** 2, 12.0 ** 2, 6.0 ** 2])
        return x0, p0

    def predict(self, x: np.ndarray, P: np.ndarray, dt_s: float) -> Tuple[np.ndarray, np.ndarray]:
        """Constant-velocity state and covariance prediction over `dt_s`."""
        dt = float(dt_s)
        F = np.eye(6, dtype=np.float64)
        F[0, 3] = dt
        F[1, 4] = dt
        F[2, 5] = dt

        q_var = self.sigma_a ** 2
        g_pos = 0.25 * (dt ** 4) * q_var
        g_cross = 0.5 * (dt ** 3) * q_var
        g_vel = (dt ** 2) * q_var
        Q = np.zeros((6, 6), dtype=np.float64)
        for i in range(3):
            Q[i, i] = g_pos
            Q[i, i + 3] = g_cross
            Q[i + 3, i] = g_cross
            Q[i + 3, i + 3] = g_vel

        x_pred = F @ x
        P_pred = F @ P @ F.T + Q
        return x_pred, P_pred

    def h_and_jacobian(self, x: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Compute predicted radar measurement [R, theta, phi, v_r] and 4x6 Jacobian H."""
        r_vec = x[:3] - self.sensor_pos
        v_vec = x[3:]
        dx, dy, dz = r_vec
        rho2 = max(dx * dx + dy * dy, 1e-8)
        rho = np.sqrt(rho2)
        R = max(float(np.linalg.norm(r_vec)), 1e-6)
        R2 = R * R
        R3 = R2 * R

        theta = float(np.arccos(np.clip(dz / R, -1.0, 1.0)))
        phi = float(np.arctan2(dy, dx))
        rdot = float(np.dot(r_vec, v_vec))
        vr = rdot / R
        z_pred = np.array([R, theta, phi, vr], dtype=np.float64)

        H = np.zeros((4, 6), dtype=np.float64)
        # dR/dp
        H[0, 0] = dx / R
        H[0, 1] = dy / R
        H[0, 2] = dz / R

        # d(theta)/dp where theta = arccos(dz / R)
        # d/dx(arccos(dz/R)) = dx*dz / (R^2 * rho)
        H[1, 0] = (dx * dz) / (R2 * rho)
        H[1, 1] = (dy * dz) / (R2 * rho)
        H[1, 2] = -rho / R2

        # d(phi)/dp where phi = atan2(dy, dx)
        H[2, 0] = -dy / rho2
        H[2, 1] = dx / rho2

        # d(v_r)/dp = (v * R^2 - r * (r.v)) / R^3
        H[3, 0] = (v_vec[0] * R2 - dx * rdot) / R3
        H[3, 1] = (v_vec[1] * R2 - dy * rdot) / R3
        H[3, 2] = (v_vec[2] * R2 - dz * rdot) / R3
        # d(v_r)/dv = r / R
        H[3, 3] = dx / R
        H[3, 4] = dy / R
        H[3, 5] = dz / R
        return z_pred, H

    @staticmethod
    def detection_to_meas(det: DetectionRecord) -> np.ndarray:
        return np.array(
            [
                det.est_range_m,
                np.deg2rad(det.est_zenith_theta_deg),
                np.deg2rad(det.est_azimuth_phi_deg),
                det.est_radial_velocity_mps,
            ],
            dtype=np.float64,
        )

    def innovation(self, x_pred: np.ndarray, P_pred: np.ndarray, det: DetectionRecord) -> Tuple[np.ndarray, np.ndarray, float]:
        """Compute wrapped innovation vector y, innovation covariance S, and Mahalanobis distance^2."""
        z = self.detection_to_meas(det)
        z_pred, H = self.h_and_jacobian(x_pred)
        y = z - z_pred
        y[1] = wrap_angle_rad(y[1])
        y[2] = wrap_angle_rad(y[2])
        S = H @ P_pred @ H.T + self.R_cov
        try:
            d2 = float(y.T @ np.linalg.solve(S, y))
        except np.linalg.LinAlgError:
            d2 = 1e9
        return y, S, d2

    def update(self, x_pred: np.ndarray, P_pred: np.ndarray, det: DetectionRecord) -> Tuple[np.ndarray, np.ndarray]:
        """Joseph-form EKF measurement update for numerical PSD stability."""
        z = self.detection_to_meas(det)
        z_pred, H = self.h_and_jacobian(x_pred)
        y = z - z_pred
        y[1] = wrap_angle_rad(y[1])
        y[2] = wrap_angle_rad(y[2])
        S = H @ P_pred @ H.T + self.R_cov
        K = np.linalg.solve(S.T, (P_pred @ H.T).T).T  # P H^T S^{-1}
        x_upd = x_pred + K @ y
        I_KH = np.eye(len(x_pred)) - K @ H
        P_upd = I_KH @ P_pred @ I_KH.T + K @ self.R_cov @ K.T
        return x_upd, P_upd


class RadarEkf9StateCA(RadarEkf6State):
    """Optional 9-state Constant-Acceleration EKF baseline: [x,y,z,vx,vy,vz,ax,ay,az]^T."""

    def __init__(self, sensor_pos: Sequence[float], process_jerk_std: float = 1.5, **kwargs) -> None:
        super().__init__(sensor_pos=sensor_pos, **kwargs)
        self.sigma_j = float(process_jerk_std)

    def init_from_detection(self, det: DetectionRecord) -> Tuple[np.ndarray, np.ndarray]:
        x6, p6 = super().init_from_detection(det)
        x9 = np.concatenate([x6, np.zeros(3)])
        p9 = np.eye(9, dtype=np.float64)
        p9[:6, :6] = p6
        p9[6:, 6:] = np.diag([4.0, 4.0, 2.0])
        return x9, p9

    def predict(self, x: np.ndarray, P: np.ndarray, dt_s: float) -> Tuple[np.ndarray, np.ndarray]:
        dt = float(dt_s)
        F = np.eye(9, dtype=np.float64)
        for i in range(3):
            F[i, i + 3] = dt
            F[i, i + 6] = 0.5 * dt * dt
            F[i + 3, i + 6] = dt
        Q = np.eye(9, dtype=np.float64) * ((self.sigma_j * dt) ** 2)
        Q[:3, :3] *= 0.25 * dt * dt
        return F @ x, F @ P @ F.T + Q

    def h_and_jacobian(self, x: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        z_pred, H6 = super().h_and_jacobian(x[:6])
        H9 = np.zeros((4, 9), dtype=np.float64)
        H9[:, :6] = H6
        return z_pred, H9

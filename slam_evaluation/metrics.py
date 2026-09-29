"""Pose errors and interval motion errors in explicitly selected frames."""
import numpy as np
import pandas as pd
from scipy.spatial.transform import Slerp


def in_frame(vector, gt_rotation, estimate_rotation, frame):
    if frame == 'world':
        return vector
    if frame == 'gt_body':
        return gt_rotation.inv().apply(vector)
    if frame == 'odom_body':
        return estimate_rotation.inv().apply(vector)
    raise ValueError('Error frame must be world, gt_body or odom_body')


def compute_pose_errors(estimate, gt, config):
    time = estimate.time
    pose = pd.DataFrame({'timestamp': time})
    position_error = in_frame(estimate.position - gt.position, gt.rotation, estimate.rotation,
                              config['position_error_frame'])
    for i, axis in enumerate('xyz'):
        pose[f'position_{axis}_error'] = position_error[:, i]
    pose['position_error_norm'] = np.linalg.norm(position_error, axis=1)
    pose['attitude_angle_error'] = np.degrees((gt.rotation.inv() * estimate.rotation).magnitude())
    for label, trajectory in [('est', estimate), ('gt', gt)]:
        for i, axis in enumerate('xyz'):
            pose[f'position_{axis}_{label}'] = trajectory.position[:, i]
        # Euler angles are only used for visualization.
        angles = np.degrees(np.unwrap(trajectory.rotation.as_euler('xyz'), axis=0))
        for i, axis in enumerate(('roll', 'pitch', 'yaw')):
            pose[f'{axis}_{label}'] = angles[:, i]
    return pose


def compute_motion_errors(estimate, gt, config):
    time = estimate.time
    motion = pd.DataFrame({'timestamp': time[:-1] + np.diff(time) / 2})
    dt = np.diff(time)[:, None]
    velocity_est = np.diff(estimate.position, axis=0) / dt
    velocity_gt = np.diff(gt.position, axis=0) / dt
    midpoint = (time[:-1] - time[0]) + np.diff(time) / 2
    gt_mid = Slerp(time - time[0], gt.rotation)(midpoint)
    est_mid = Slerp(time - time[0], estimate.rotation)(midpoint)
    velocity_error = in_frame(velocity_est - velocity_gt, gt_mid, est_mid, config['linear_velocity_error_frame'])
    # Rotation-vector increments give interval angular velocities. Compare in world first.
    def omega(trajectory):
        body = (trajectory.rotation[:-1].inv() * trajectory.rotation[1:]).as_rotvec() / dt
        return np.degrees(trajectory.rotation[:-1].apply(body))
    omega_est, omega_gt = omega(estimate), omega(gt)
    omega_error = in_frame(omega_est - omega_gt, gt.rotation[:-1], estimate.rotation[:-1],
                           config['angular_velocity_error_frame'])
    for name, est, truth, error in [('velocity', velocity_est, velocity_gt, velocity_error),
                                     ('angular_velocity', omega_est, omega_gt, omega_error)]:
        for i, axis in enumerate('xyz'):
            motion[f'{name}_{axis}_est_world'] = est[:, i]
            motion[f'{name}_{axis}_gt_world'] = truth[:, i]
            motion[f'{name}_{axis}_error'] = error[:, i]
        motion[f'{name}_error_norm'] = np.linalg.norm(error, axis=1)
    return motion


def compute_errors(estimate, gt, config):
    return compute_pose_errors(estimate, gt, config), compute_motion_errors(estimate, gt, config)

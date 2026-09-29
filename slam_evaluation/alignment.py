"""One constant rigid transform; never estimate scale."""
import numpy as np
from scipy.spatial.transform import Rotation

from .io import Trajectory


def apply_transform(trajectory, transform):
    rotation = Rotation.from_quat(transform['quaternion_xyzw'])
    return Trajectory(trajectory.time,
                      rotation.apply(trajectory.position) + transform['translation_m'],
                      rotation * trajectory.rotation, trajectory.time_unit)


def align(estimate, gt, method='none'):
    rotation = Rotation.identity()
    translation = np.zeros(3)
    if method == 'initial':
        rotation = gt.rotation[0] * estimate.rotation[0].inv()
        translation = gt.position[0] - rotation.apply(estimate.position[0])
    elif method == 'se3':
        source = estimate.position - estimate.position.mean(axis=0)
        target = gt.position - gt.position.mean(axis=0)
        if np.linalg.matrix_rank(source) < 2 or np.linalg.matrix_rank(target) < 2:
            raise ValueError('se3 alignment needs non-collinear positions; use initial or none')
        u, _, vt = np.linalg.svd(source.T @ target)
        correction = np.diag([1., 1., np.linalg.det(vt.T @ u.T)])
        rotation = Rotation.from_matrix(vt.T @ correction @ u.T)
        translation = gt.position.mean(axis=0) - rotation.apply(estimate.position.mean(axis=0))
    elif method != 'none':
        raise ValueError('Alignment must be none, initial or se3')
    result = Trajectory(estimate.time, rotation.apply(estimate.position) + translation,
                        rotation * estimate.rotation, estimate.time_unit)
    return result, {'method': method, 'quaternion_xyzw': rotation.as_quat().tolist(),
                    'translation_m': translation.tolist()}

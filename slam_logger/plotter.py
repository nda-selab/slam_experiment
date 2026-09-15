import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def save_plot(odom, rates, angles, gt_pose, path):
    """Save the previous 9 x 2 position, Euler angle, rate and error layout."""
    t = rates['t_rel_s'].to_numpy()
    fig, axs = plt.subplots(9, 2, figsize=(18, 30), sharex='col')
    positions = ('x', 'y', 'z')
    rotations = ('roll', 'pitch', 'yaw')
    for index in range(3):
        axis = axs[index, 0]
        key = positions[index]
        axis.plot(t, odom['p_w_b_' + key], label='Estimated')
        if gt_pose is not None:
            axis.plot(t, gt_pose[key], color='black', label='Ground Truth')
        axis.set_title(key.upper() + ' Position [m]')
        axis.legend()

        axis = axs[index, 1]
        key = rotations[index]
        axis.plot(t, angles[:, index], label='Estimated')
        if gt_pose is not None:
            axis.plot(t, gt_pose[key], color='black', label='Ground Truth')
        axis.set_title(key.title() + ' [deg]')
        axis.legend()

        for column, name, title in ((0, 'v' + positions[index], 'Velocity [m/s]'),
                                    (1, rotations[index] + '_rate', 'Euler angle rate [deg/s]')):
            suffix = '' if column == 0 else '_deg_s'
            axis = axs[3 + index, column]
            axis.plot(t, rates[name + '_est' + suffix], label='Estimated')
            if gt_pose is not None:
                axis.plot(t, rates[name + '_gt' + suffix], color='black', label='Ground Truth')
            axis.set_title(name + ' ' + title)
            axis.legend()
            axis = axs[6 + index, column]
            axis.plot(t, rates[name + '_err' + suffix], color='orange')
            axis.set_title(name + ' Error (EST - GT)')
    for axis in axs.flat:
        axis.grid(True)
    axs[-1, 0].set_xlabel('Time [s]')
    axs[-1, 1].set_xlabel('Time [s]')
    fig.tight_layout(pad=3.0)
    fig.savefig(path, dpi=150)
    plt.close(fig)

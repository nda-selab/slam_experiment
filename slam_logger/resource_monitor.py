import csv
import threading
import time
import xmlrpc.client

import psutil
import rosgraph
import rospy


RESOURCE_COLUMNS = ('t_wall_rel_s', 't_ros_s', 'cpu_percent', 'cpu_user_s',
                    'cpu_system_s', 'rss_mb', 'vms_mb', 'num_threads')


class ResourceMonitor:
    def __init__(self, node_name, sampling_hz, output_path, wall_start):
        self.node_name = node_name
        self.wall_start = wall_start
        self.process = None
        self._warned = False
        self._lock = threading.Lock()
        self._stream = output_path.open('x', newline='', encoding='utf-8')
        self._writer = csv.DictWriter(self._stream, fieldnames=RESOURCE_COLUMNS)
        self._writer.writeheader()
        self.samples = 0
        self.rss_peak = 0.0
        self.cpu_total = 0.0
        self.timer = rospy.Timer(rospy.Duration(1.0 / sampling_hz), self.sample)
        rospy.on_shutdown(self.close)

    def _find_process(self):
        master = rosgraph.Master('/slam_resource_monitor')
        uri = master.lookupNode(self.node_name)
        code, message, pid = xmlrpc.client.ServerProxy(uri).getPid('/slam_resource_monitor')
        if code != 1:
            raise RuntimeError('getPid: {}'.format(message))
        self.process = psutil.Process(int(pid))
        self.process.cpu_percent(interval=None)
        self._warned = False
        rospy.loginfo('Monitoring %s (pid %d)', self.node_name, pid)

    def sample(self, _event):
        with self._lock:
            self._sample_locked()

    def _sample_locked(self):
        if self._stream.closed:
            return
        try:
            if self.process is None:
                self._find_process()
            cpu_time = self.process.cpu_times()
            memory = self.process.memory_info()
            row = dict(t_wall_rel_s=time.time() - self.wall_start, t_ros_s=rospy.get_time(),
                       cpu_percent=self.process.cpu_percent(interval=None),
                       cpu_user_s=cpu_time.user, cpu_system_s=cpu_time.system,
                       rss_mb=memory.rss / 1024 ** 2, vms_mb=memory.vms / 1024 ** 2,
                       num_threads=self.process.num_threads())
            self._writer.writerow(row)
            self._stream.flush()
            self.samples += 1
            self.rss_peak = max(self.rss_peak, row['rss_mb'])
            self.cpu_total = float(cpu_time.user + cpu_time.system)
        except Exception as exc:
            self.process = None
            if not self._warned:
                rospy.logwarn('Resource monitor waiting for %s: %s', self.node_name, exc)
                self._warned = True

    def close(self):
        self.timer.shutdown()
        with self._lock:
            if not self._stream.closed:
                self._stream.close()

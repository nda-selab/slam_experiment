import csv
import os
import shlex
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

import yaml

from .settings import expand_arg, expand_command
from .process_manager import ManagedProcess


class ExperimentRunner:
    def __init__(self, config, repeat_override=None, dry_run=False):
        self.config = config
        self.dry_run = dry_run

        exp = config["experiment"]
        self.required_successes = int(
            repeat_override if repeat_override is not None else exp.get("required_successes", 1)
        )
        self.max_failures = int(exp.get("max_failures", 0))
        self.poll_interval = float(exp.get("poll_interval_s", 0.5))

        startup = config.get("startup", {})
        self.sensor_delay = float(startup.get("sensor_delay_s", 1.0))
        self.preprocess_delay = float(startup.get("preprocess_delay_s", 1.0))
        self.slam_delay = float(startup.get("slam_delay_s", 5.0))
        self.logger_delay = float(startup.get("logger_delay_s", 1.0))

        shutdown = config.get("shutdown", {})
        self.post_bag_delay = float(shutdown.get("post_bag_delay_s", 0.0))
        self.logger_shutdown_delay = float(shutdown.get("logger_shutdown_delay_s", 0.0))

        max_bag_duration = exp.get("max_bag_duration_s")
        self.max_bag_duration = None if max_bag_duration is None else float(max_bag_duration)

        ros_cfg = config.get("ros", {})
        self.use_sim_time = bool(ros_cfg.get("use_sim_time", False))
        self.setup_scripts = [expand_arg(path) for path in ros_cfg.get("setup_scripts", [])]

        name = exp.get("name", "experiment")
        result_root = Path(expand_arg(exp.get("result_root", "./results"))).resolve()
        session_name = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.session_dir = result_root / name / session_name
        self.session_dir.mkdir(parents=True, exist_ok=True)
        self.summary_path = self.session_dir / "summary.csv"

        self.ros_env = self._build_ros_env()

    def run(self):
        success_count = 0
        failure_count = 0
        attempt = 0

        while success_count < self.required_successes and failure_count <= self.max_failures:
            attempt += 1
            result = self._run_attempt(attempt, success_count + 1)

            if result["status"] == "success":
                success_count += 1
            else:
                failure_count += 1

            self._append_summary(result)

        completed = success_count == self.required_successes
        print(
            f"completed={completed}, successes={success_count}/{self.required_successes}, "
            f"failures={failure_count}, session={self.session_dir}"
        )
        return 0 if completed else 1

    def _run_attempt(self, attempt, target_success_index):
        trial_dir = self.session_dir / f"attempt_{attempt:03d}"
        trial_dir.mkdir(parents=True, exist_ok=True)

        variables = {
            "repo_root": str(Path(__file__).resolve().parents[1]),
            "trial_dir": str(trial_dir),
            "attempt": attempt,
            "target_success_index": target_success_index,
        }

        sensor_cmd = self._get_optional_command("sensor", variables)
        preprocess_cmd = self._get_optional_command("preprocess", variables)
        preprocess_params = self._preprocess_parameter_commands()
        slam_cmd = expand_command(self.config["slam"]["command"], variables)
        logger_cmd = expand_command(self.config["logger"]["command"], variables)
        bag_cmd = expand_command(self.config["bag"]["command"], variables)

        metadata = {
            "attempt": attempt,
            "target_success_index": target_success_index,
            "started_at": datetime.now().isoformat(timespec="seconds"),
            "ros": {
                "use_sim_time": self.use_sim_time,
                "setup_scripts": self.setup_scripts,
            },
            "timing": {
                "poll_interval_s": self.poll_interval,
                "sensor_delay_s": self.sensor_delay,
                "preprocess_delay_s": self.preprocess_delay,
                "slam_delay_s": self.slam_delay,
                "logger_delay_s": self.logger_delay,
                "post_bag_delay_s": self.post_bag_delay,
                "logger_shutdown_delay_s": self.logger_shutdown_delay,
            },
            "commands": {
                "sensor": sensor_cmd,
                "preprocess": preprocess_cmd,
                "preprocess_params": preprocess_params,
                "slam": slam_cmd,
                "logger": logger_cmd,
                "bag": bag_cmd,
            },
            "config_file": self.config["_config_path"],
            "common_config_file": self.config.get("_common_config_path"),
            "included_config_files": self.config.get("_included_config_paths", []),
            "selection": self.config.get("_selection"),
        }
        preprocess_params_config = self.config.get("preprocess", {}).get("params", {})
        for parameter in ("num_aug_points", "dir_sigma_rel"):
            if parameter in preprocess_params_config:
                metadata[parameter] = preprocess_params_config[parameter]
        self._write_yaml(trial_dir / "metadata.yaml", metadata)

        if self.dry_run:
            print(f"[DRY RUN] attempt={attempt}")
            for i, setup_script in enumerate(self.setup_scripts):
                suffix = "" if i == 0 else " --extend"
                print(f"  SOURCE: {setup_script}{suffix}")

            print("  ROS   :", f"/use_sim_time={str(self.use_sim_time).lower()}")
            if sensor_cmd:
                print("  SENSOR:", " ".join(sensor_cmd))
            if preprocess_cmd:
                for command in preprocess_params:
                    print("  PREPROCESS PARAM:", " ".join(command))
                print("  PREPROCESS:", " ".join(preprocess_cmd))
            print("  SLAM  :", " ".join(slam_cmd))
            print("  LOGGER:", " ".join(logger_cmd))
            print("  BAG   :", " ".join(bag_cmd))

            metadata.update(
                status="success",
                reason="dry_run",
                ended_at=datetime.now().isoformat(timespec="seconds"),
                duration_s=0.0,
                trial_dir=str(trial_dir),
            )
            self._write_yaml(trial_dir / "metadata.yaml", metadata)
            return metadata

        env = self.ros_env.copy()
        env["SLAM_EXPERIMENT_TRIAL_DIR"] = str(trial_dir)
        env["SLAM_EXPERIMENT_ATTEMPT"] = str(attempt)

        roscore = None
        sensor = (
            ManagedProcess("sensor", sensor_cmd, trial_dir / "sensor.log", env=env)
            if sensor_cmd
            else None
        )
        preprocess = (
            ManagedProcess("preprocess", preprocess_cmd, trial_dir / "preprocess.log", env=env)
            if preprocess_cmd
            else None
        )
        slam = ManagedProcess("slam", slam_cmd, trial_dir / "slam.log", env=env)
        logger = ManagedProcess("logger", logger_cmd, trial_dir / "logger.log", env=env)
        bag = ManagedProcess("bag", bag_cmd, trial_dir / "rosbag.log", env=env)

        status = "failed"
        reason = "unknown"
        start_monotonic = time.monotonic()
        start_epoch = time.time()

        try:
            roscore = self._ensure_ros_master(env, trial_dir)
            self._set_use_sim_time(env)

            if sensor is not None:
                sensor.start()
                if not self._wait_startup(sensor, self.sensor_delay):
                    reason = "sensor_exited_during_startup"
                    raise RuntimeError(reason)

            if preprocess is not None:
                self._run_parameter_commands(preprocess_params, env)
                preprocess.start()
                if not self._wait_startup(preprocess, self.preprocess_delay):
                    reason = "preprocess_exited_during_startup"
                    raise RuntimeError(reason)

            slam.start()
            if not self._wait_startup(slam, self.slam_delay):
                reason = "slam_exited_during_startup"
                raise RuntimeError(reason)

            logger.start()
            if not self._wait_startup(logger, self.logger_delay):
                reason = "logger_exited_during_startup"
                raise RuntimeError(reason)

            bag.start()
            bag_started = time.monotonic()

            while True:
                if (trial_dir / 'odometry_failure.yaml').is_file():
                    reason = 'odometry_failure'
                    break
                if sensor is not None and not sensor.is_running():
                    reason = "sensor_exited"
                    break

                if preprocess is not None and not preprocess.is_running():
                    reason = "preprocess_exited"
                    break

                if not slam.is_running():
                    reason = "slam_exited"
                    break

                if not logger.is_running():
                    reason = "logger_exited"
                    break

                if not bag.is_running():
                    if bag.returncode == 0:
                        status = "success"
                        reason = "rosbag_finished"
                    else:
                        reason = f"rosbag_exit_code_{bag.returncode}"
                    break

                if self.max_bag_duration is not None:
                    if time.monotonic() - bag_started > self.max_bag_duration:
                        reason = "rosbag_timeout"
                        break

                time.sleep(self.poll_interval)

        except RuntimeError as exc:
            if reason == "unknown":
                reason = f"exception:{type(exc).__name__}:{exc}"
        except Exception as exc:
            reason = f"exception:{type(exc).__name__}:{exc}"

        finally:
            bag.stop()

            if status == "success" and reason == "rosbag_finished":
                drain_reason = self._wait_post_bag_processing(sensor, preprocess, slam, logger, trial_dir)
                if drain_reason is not None:
                    status = "failed"
                    reason = drain_reason

            slam.stop()

            if preprocess is not None:
                preprocess.stop()

            if sensor is not None:
                sensor.stop()

            if self.logger_shutdown_delay > 0.0 and logger.is_running():
                time.sleep(self.logger_shutdown_delay)

            logger.stop()

            if roscore is not None:
                roscore.stop()

            self._collect_logger_outputs(trial_dir, start_epoch)

        # Check again after logger shutdown: the last callback may have reported
        # a failure after rosbag exited or during the shutdown grace period.
        failure_path = trial_dir / 'odometry_failure.yaml'
        if failure_path.is_file():
            status = 'failed'
            reason = 'odometry_failure'
            with failure_path.open(encoding='utf-8') as stream:
                failure = yaml.safe_load(stream)
            metadata['odometry_failure'] = failure
            reason = failure['reason']

        metadata.update(
            status=status,
            reason=reason,
            ended_at=datetime.now().isoformat(timespec="seconds"),
            duration_s=round(time.monotonic() - start_monotonic, 3),
            return_codes={
                "sensor": None if sensor is None else sensor.returncode,
                "preprocess": None if preprocess is None else preprocess.returncode,
                "slam": slam.returncode,
                "logger": logger.returncode,
                "bag": bag.returncode,
                "roscore": None if roscore is None else roscore.returncode,
            },
            trial_dir=str(trial_dir),
        )
        self._write_yaml(trial_dir / "metadata.yaml", metadata)
        print(f"[attempt {attempt:03d}] {status}: {reason}")
        return metadata

    def _get_optional_command(self, section, variables):
        section_cfg = self.config.get(section)
        if not section_cfg or not section_cfg.get("command"):
            return None
        return expand_command(section_cfg["command"], variables)

    def _preprocess_parameter_commands(self):
        config = self.config.get("preprocess", {})
        files = config.get("param_files", [])
        params = config.get("params", {})
        if not files and not params:
            return []

        node_name = config.get("node_name")
        if not node_name or not isinstance(files, list) or not isinstance(params, dict):
            raise ValueError("preprocess parameters require node_name, param_files list, and params mapping")

        namespace = "/" + str(node_name).strip("/")
        commands = [["rosparam", "load", expand_arg(path), namespace] for path in files]
        for key, value in params.items():
            if not isinstance(value, (str, int, float, bool)):
                raise ValueError(f"preprocess.params.{key} must be a scalar")
            value_text = str(value).lower() if isinstance(value, bool) else str(value)
            commands.append(["rosparam", "set", f"{namespace}/{key}", value_text])
        return commands

    @staticmethod
    def _run_parameter_commands(commands, env):
        for command in commands:
            result = subprocess.run(
                command, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, timeout=10.0, check=False,
            )
            if result.returncode != 0:
                message = result.stderr.strip() or result.stdout.strip()
                raise RuntimeError(f"Failed to set preprocess parameters: {message}")

    def _build_ros_env(self):
        env = os.environ.copy()
        if not self.setup_scripts:
            return env

        missing = [path for path in self.setup_scripts if not Path(path).is_file()]
        if missing:
            raise FileNotFoundError(f"ROS setup script not found: {', '.join(missing)}")

        source_commands = []
        for i, setup_script in enumerate(self.setup_scripts):
            command = f"source {shlex.quote(setup_script)}"
            if i > 0:
                command += " --extend"
            source_commands.append(command)

        shell_command = f"set -e && {' && '.join(source_commands)} && env -0"

        result = subprocess.run(
            ["bash", "-c", shell_command],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
        )

        if result.returncode != 0:
            stderr = result.stderr.decode(errors="replace").strip()
            raise RuntimeError(f"Failed to source ROS setup scripts: {stderr}")

        sourced_env = {}
        for item in result.stdout.split(b"\0"):
            if not item or b"=" not in item:
                continue

            key, value = item.split(b"=", 1)
            sourced_env[key.decode()] = value.decode(errors="surrogateescape")

        return sourced_env

    def _ensure_ros_master(self, env, trial_dir):
        if self._ros_master_available(env):
            return None

        roscore = ManagedProcess(
            "roscore",
            ["roscore"],
            trial_dir / "roscore.log",
            env=env,
        )
        roscore.start()

        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            if not roscore.is_running():
                raise RuntimeError("roscore exited during startup")

            if self._ros_master_available(env):
                return roscore

            time.sleep(0.2)

        roscore.stop()
        raise RuntimeError("ROS master did not become available within 10 seconds")

    @staticmethod
    def _ros_master_available(env):
        try:
            result = subprocess.run(
                ["rosparam", "list"],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=2.0,
                check=False,
            )
            return result.returncode == 0
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return False

    def _set_use_sim_time(self, env):
        value = "true" if self.use_sim_time else "false"

        result = subprocess.run(
            ["rosparam", "set", "/use_sim_time", value],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=5.0,
            check=False,
        )

        if result.returncode != 0:
            message = result.stderr.strip() or result.stdout.strip()
            raise RuntimeError(f"Failed to set /use_sim_time: {message}")

    def _wait_startup(self, process, delay):
        deadline = time.monotonic() + delay

        while time.monotonic() < deadline:
            if not process.is_running():
                return False
            time.sleep(min(0.2, max(0.0, deadline - time.monotonic())))

        return process.is_running()

    def _wait_post_bag_processing(self, sensor, preprocess, slam, logger, trial_dir=None):
        if self.post_bag_delay <= 0.0:
            return None

        deadline = time.monotonic() + self.post_bag_delay

        while time.monotonic() < deadline:
            if trial_dir is not None and (trial_dir / 'odometry_failure.yaml').is_file():
                return 'odometry_failure'
            if sensor is not None and not sensor.is_running():
                return "sensor_exited_after_rosbag"

            if preprocess is not None and not preprocess.is_running():
                return "preprocess_exited_after_rosbag"

            if not slam.is_running():
                return "slam_exited_after_rosbag"

            if not logger.is_running():
                return "logger_exited_after_rosbag"

            remaining = deadline - time.monotonic()
            time.sleep(min(0.1, max(0.0, remaining)))

        return None

    def _collect_logger_outputs(self, trial_dir, since_epoch):
        logger_cfg = self.config["logger"]
        source = logger_cfg.get("collect_from")
        if not source:
            return

        source_dir = Path(expand_arg(source))
        if not source_dir.exists():
            return

        patterns = logger_cfg.get("collect_patterns", ["*.csv", "*.yaml", "*.log", "*.png"])
        destination = trial_dir / "data"

        for pattern in patterns:
            for src in source_dir.rglob(pattern):
                if not src.is_file() or src.stat().st_mtime + 1.0 < since_epoch:
                    continue

                dst = destination / src.relative_to(source_dir)
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)

    def _append_summary(self, result):
        columns = [
            "attempt",
            "target_success_index",
            "status",
            "reason",
            "started_at",
            "ended_at",
            "duration_s",
            "trial_dir",
        ]
        for parameter in ("num_aug_points", "dir_sigma_rel"):
            if parameter in result:
                columns.append(parameter)
        write_header = not self.summary_path.exists()

        with self.summary_path.open("a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=columns)

            if write_header:
                writer.writeheader()

            writer.writerow({key: result.get(key) for key in columns})

    @staticmethod
    def _write_yaml(path, data):
        with Path(path).open("w", encoding="utf-8") as f:
            yaml.safe_dump(data, f, allow_unicode=True, sort_keys=False)

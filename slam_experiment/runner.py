import csv
import os
import shutil
import time
from datetime import datetime
from pathlib import Path

import yaml

from .config import expand_arg, expand_command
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
        self.startup_delay = float(exp.get("slam_startup_delay_s", 5.0))
        self.logger_delay = float(exp.get("logger_startup_delay_s", 1.0))

        max_bag_duration = exp.get("max_bag_duration_s")
        self.max_bag_duration = None if max_bag_duration is None else float(max_bag_duration)

        name = exp.get("name", "experiment")
        result_root = Path(expand_arg(exp.get("result_root", "./results"))).resolve()
        session_name = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.session_dir = result_root / name / session_name
        self.session_dir.mkdir(parents=True, exist_ok=True)
        self.summary_path = self.session_dir / "summary.csv"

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
            "trial_dir": str(trial_dir),
            "attempt": attempt,
            "target_success_index": target_success_index,
        }

        slam_cmd = expand_command(self.config["slam"]["command"], variables)
        logger_cmd = expand_command(self.config["logger"]["command"], variables)
        bag_cmd = expand_command(self.config["bag"]["command"], variables)

        metadata = {
            "attempt": attempt,
            "target_success_index": target_success_index,
            "started_at": datetime.now().isoformat(timespec="seconds"),
            "commands": {"slam": slam_cmd, "logger": logger_cmd, "bag": bag_cmd},
            "config_file": self.config["_config_path"],
        }
        self._write_yaml(trial_dir / "metadata.yaml", metadata)

        if self.dry_run:
            print(f"[DRY RUN] attempt={attempt}")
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

        env = os.environ.copy()
        env["SLAM_EXPERIMENT_TRIAL_DIR"] = str(trial_dir)
        env["SLAM_EXPERIMENT_ATTEMPT"] = str(attempt)

        slam = ManagedProcess("slam", slam_cmd, trial_dir / "slam.log", env=env)
        logger = ManagedProcess("logger", logger_cmd, trial_dir / "logger.log", env=env)
        bag = ManagedProcess("bag", bag_cmd, trial_dir / "rosbag.log", env=env)

        status = "failed"
        reason = "unknown"
        start_monotonic = time.monotonic()
        start_epoch = time.time()

        try:
            slam.start()
            if not self._wait_startup(slam, self.startup_delay):
                reason = "slam_exited_during_startup"
            else:
                logger.start()
                if not self._wait_startup(logger, self.logger_delay):
                    reason = "logger_exited_during_startup"
                else:
                    bag.start()
                    bag_started = time.monotonic()

                    while True:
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

        except Exception as exc:
            reason = f"exception:{type(exc).__name__}:{exc}"

        finally:
            bag.stop()
            logger.stop()
            slam.stop()
            self._collect_logger_outputs(trial_dir, start_epoch)

        metadata.update(
            status=status,
            reason=reason,
            ended_at=datetime.now().isoformat(timespec="seconds"),
            duration_s=round(time.monotonic() - start_monotonic, 3),
            return_codes={
                "slam": slam.returncode,
                "logger": logger.returncode,
                "bag": bag.returncode,
            },
            trial_dir=str(trial_dir),
        )
        self._write_yaml(trial_dir / "metadata.yaml", metadata)
        print(f"[attempt {attempt:03d}] {status}: {reason}")
        return metadata

    def _wait_startup(self, process, delay):
        deadline = time.monotonic() + delay
        while time.monotonic() < deadline:
            if not process.is_running():
                return False
            time.sleep(min(0.2, max(0.0, deadline - time.monotonic())))
        return process.is_running()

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

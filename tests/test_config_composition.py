import contextlib
import csv
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from slam_experiment.settings import compose_config, load_config
from slam_experiment.runner import ExperimentRunner
from slam_experiment.cli import main
import yaml


CONFIG_DIR = Path(__file__).resolve().parents[1] / "slam_experiment/config"


class ConfigCompositionTests(unittest.TestCase):
    def test_cli_selections_compose_supported_conditions(self):
        slam_launches = {
            "fastlio2": ("fast_lio", "mapping_velodyne"),
            "nvliom": ("nv_liom", "run"),
            "voxelmap": ("voxel_map", "mapping_velodyne"),
        }
        for bag, slams in (("longcorridor", ("fastlio2", "nvliom")),
                           ("multifloor", ("fastlio2", "nvliom", "voxelmap"))):
            for slam in slams:
                package, launch_prefix = slam_launches[slam]
                for augmentation in ("none", "spot", "geometry", "hybrid"):
                    with self.subTest(bag=bag, slam=slam, augmentation=augmentation):
                        config = compose_config("velodyne", slam, bag, augmentation)
                        self.assertEqual(config["ros"]["setup_scripts"][0],
                                         "/opt/ros/noetic/setup.bash")
                        self.assertEqual(config["experiment"]["name"],
                                         f"{bag}_{slam}" + ("" if augmentation == "none" else
                                                           f"_augslam_{augmentation}"))
                        self.assertEqual(config["experiment"]["required_successes"], 5)
                        self.assertEqual(config["_selection"]["augmentation"], augmentation)
                        self.assertEqual("preprocess" in config, augmentation != "none")
                        launch_suffix = "" if augmentation == "none" else "_aug"
                        self.assertEqual(
                            config["slam"]["command"],
                            ["roslaunch", package, f"{launch_prefix}_{bag}{launch_suffix}.launch"],
                        )
                        if augmentation != "none":
                            self.assertNotIn("mark_intensity", config["preprocess"].get("params", {}))
                            self.assertEqual(config["preprocess"]["command"][:2], ["rosrun", "augslam"])

        with self.assertRaisesRegex(ValueError, "Unsupported experiment selection"):
            compose_config("velodyne", "voxelmap", "longcorridor")

    def test_include_cycle_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cycle.yaml"
            path.write_text("includes:\n  - cycle.yaml\n")
            with self.assertRaisesRegex(ValueError, "Cyclic config include"):
                load_config(path)

    def test_augslam_dry_run_records_composed_commands(self):
        config = compose_config("velodyne", "nvliom", "multifloor", "geometry")
        with tempfile.TemporaryDirectory() as directory:
            config["ros"]["setup_scripts"] = []
            config["experiment"]["result_root"] = directory
            runner = ExperimentRunner(config, repeat_override=1, dry_run=True)
            self.assertEqual(runner.run(), 0)
            metadata = yaml.safe_load((runner.session_dir / "attempt_001/metadata.yaml").read_text())
            self.assertEqual(metadata["commands"]["preprocess"],
                             ["rosrun", "augslam", "cloud_augmenter_geometry"])
            self.assertFalse(any(c[:2] == ["rosparam", "set"]
                                 for c in metadata["commands"]["preprocess_params"]))
            self.assertEqual(len([c for c in metadata["commands"]["preprocess_params"]
                                  if c[:2] == ["rosparam", "load"]]), 2)
            self.assertEqual(metadata["commands"]["slam"],
                             ["roslaunch", "nv_liom", "run_multifloor_aug.launch"])
            self.assertIn(str(CONFIG_DIR / "preprocess/augslam_geometry.yaml"),
                          metadata["included_config_files"])

    def test_cli_selects_components_and_rejects_missing_combination(self):
        with patch("slam_experiment.cli.ExperimentRunner") as runner_type:
            runner_type.return_value.run.return_value = 0
            self.assertEqual(main(["--sensor", "velodyne", "--slam", "nvliom",
                                   "--bag", "multifloor", "--augmentation", "spot",
                                   "--repeat", "2", "--dry-run"]), 0)
            config = runner_type.call_args.args[0]
            self.assertEqual(config["experiment"]["name"],
                             "multifloor_nvliom_augslam_spot")
            self.assertEqual(runner_type.call_args.kwargs["repeat_override"], 2)

        with self.assertRaises(SystemExit) as error:
            main(["--slam", "voxelmap", "--bag", "longcorridor"])
        self.assertEqual(error.exception.code, 2)

    def test_point_count_sweep_records_each_condition_and_repeat(self):
        for augmentation in ("spot", "geometry", "hybrid"):
            with self.subTest(augmentation=augmentation), tempfile.TemporaryDirectory() as directory:
                config = compose_config("velodyne", "fastlio2", "longcorridor", augmentation)
                config["ros"]["setup_scripts"] = []
                config["experiment"]["result_root"] = directory
                config["preprocess"]["params"] = {"num_aug_points": 9, "rng_seed": 12345}
                with patch("slam_experiment.cli.compose_config", return_value=config), \
                        contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(main([
                        "--slam", "fastlio2", "--bag", "longcorridor",
                        "--augmentation", augmentation,
                        "--num-aug-points", "1", "2", "3", "4", "5",
                        "--repeat", "2", "--dry-run",
                    ]), 0)
                self.assertEqual(config["preprocess"]["params"]["num_aug_points"], 9)
                self.assertEqual(len(list(Path(directory).iterdir())), 5)
                for value in range(1, 6):
                    condition_dir = Path(directory) / (
                        f"longcorridor_fastlio2_augslam_{augmentation}_num_aug_points_{value}"
                    )
                    sessions = list(condition_dir.iterdir())
                    self.assertEqual(len(sessions), 1)
                    session = sessions[0]
                    self.assertEqual(len(list(session.glob("attempt_*"))), 2)
                    with (session / "summary.csv").open() as stream:
                        rows = list(csv.DictReader(stream))
                    self.assertEqual([row["num_aug_points"] for row in rows], [str(value)] * 2)
                    for attempt in (1, 2):
                        trial = session / f"attempt_{attempt:03d}"
                        metadata = yaml.safe_load((trial / "metadata.yaml").read_text())
                        self.assertEqual(metadata["num_aug_points"], value)
                        self.assertEqual(metadata["target_success_index"], attempt)
                        commands = metadata["commands"]["preprocess_params"]
                        self.assertEqual([command[:2] for command in commands],
                                         [["rosparam", "load"]] * 2 + [["rosparam", "set"]] * 2)
                        self.assertIn(["rosparam", "set",
                                       f"/cloud_augmenter_{augmentation}/num_aug_points", str(value)],
                                      commands)
                        self.assertIn(str(trial / "data"), metadata["commands"]["logger"])

    def test_point_count_sweep_stops_when_a_condition_exceeds_failure_limit(self):
        config = compose_config("velodyne", "nvliom", "multifloor", "spot")
        config["ros"]["setup_scripts"] = []
        config["experiment"].update(required_successes=2, max_failures=1)
        attempts = []
        statuses = iter(["success", "success", "failed", "success", "failed"])

        def run_attempt(runner, attempt, target_success_index):
            value = runner.config["preprocess"]["params"]["num_aug_points"]
            attempts.append((value, attempt, target_success_index))
            return {"status": next(statuses), "num_aug_points": value}

        with tempfile.TemporaryDirectory() as directory:
            config["experiment"]["result_root"] = directory
            with patch("slam_experiment.cli.load_config", return_value=config), \
                    patch.object(ExperimentRunner, "_run_attempt", run_attempt), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--config", "custom.yaml",
                                       "--num-aug-points", "1", "2", "3"]), 1)
            self.assertEqual(attempts, [(1, 1, 1), (1, 2, 2),
                                        (2, 1, 1), (2, 2, 1), (2, 3, 2)])
            self.assertEqual(len(list(Path(directory).iterdir())), 2)

    def test_point_count_sweep_rejects_invalid_arguments_before_starting(self):
        base = ["--slam", "fastlio2", "--bag", "longcorridor"]
        invalid = [
            ["--augmentation", "spot", "--num-aug-points"],
            ["--augmentation", "spot", "--num-aug-points", "0"],
            ["--augmentation", "spot", "--num-aug-points", "-1"],
            ["--augmentation", "spot", "--num-aug-points", "1", "1"],
            ["--augmentation", "spot", "--num-aug-points", "1.5"],
            ["--num-aug-points", "1"],
        ]
        for arguments in invalid:
            with self.subTest(arguments=arguments), \
                    patch("slam_experiment.cli.ExperimentRunner") as runner_type, \
                    contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    main(base + arguments)
                self.assertEqual(error.exception.code, 2)
                runner_type.assert_not_called()


if __name__ == "__main__":
    unittest.main()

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
                for augmentation in ("none", "spot", "geometry", "hybrid", "nn"):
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
                            self.assertEqual(config["preprocess"]["command"],
                                             ["rosrun", "augslam", f"cloud_augmenter_{augmentation}"])
                            self.assertEqual(config["preprocess"]["node_name"], f"cloud_augmenter_{augmentation}")
                            self.assertEqual([Path(path).name for path in config["preprocess"]["param_files"]],
                                             ["common.yaml", f"{augmentation}.yaml"])

        with self.assertRaisesRegex(ValueError, "Unsupported experiment selection"):
            compose_config("velodyne", "voxelmap", "longcorridor", "geometry")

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

        with patch("slam_experiment.cli.ExperimentRunner") as runner_type, \
                self.assertRaises(SystemExit) as error:
            main(["--slam", "voxelmap", "--bag", "longcorridor",
                  "--augmentation", "geometry"])
        self.assertEqual(error.exception.code, 2)
        runner_type.assert_not_called()

    def test_nn_cli_dry_run_loads_parameters_without_point_count(self):
        config = compose_config("velodyne", "nvliom", "multifloor", "nn")
        with tempfile.TemporaryDirectory() as directory:
            config["ros"]["setup_scripts"] = []
            config["experiment"]["result_root"] = directory
            with patch("slam_experiment.cli.compose_config", return_value=config), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--slam", "nvliom", "--bag", "multifloor",
                                       "--augmentation", "nn", "--repeat", "1", "--dry-run"]), 0)
            paths = list(Path(directory).glob("multifloor_nvliom_augslam_nn/*/attempt_001/metadata.yaml"))
            self.assertEqual(len(paths), 1)
            metadata = yaml.safe_load(paths[0].read_text())
            self.assertEqual(metadata["commands"]["preprocess"], ["rosrun", "augslam", "cloud_augmenter_nn"])
            self.assertEqual(metadata["commands"]["preprocess_params"], [
                ["rosparam", "load", str(Path(path).expanduser()), "/cloud_augmenter_nn"]
                for path in config["preprocess"]["param_files"]
            ])
            self.assertIn(str(CONFIG_DIR / "preprocess/augslam_nn.yaml"), metadata["included_config_files"])

    def test_nn_rejects_point_counts_from_selection_or_config_before_starting(self):
        with tempfile.TemporaryDirectory() as directory:
            config = compose_config("velodyne", "nvliom", "multifloor", "nn")
            # Identify the executable even if its ROS node name is remapped.
            config["preprocess"]["node_name"] = "custom_nn"
            config["preprocess"]["command"].append("__name:=custom_nn")
            path = Path(directory) / "nn.yaml"
            path.write_text(yaml.safe_dump(config))
            selections = [["--slam", "nvliom", "--bag", "multifloor", "--augmentation", "nn"],
                          ["--config", str(path)]]
            for selection in selections:
                for values in (["1"], ["1", "5"]):
                    for dry_run in ([], ["--dry-run"]):
                        with self.subTest(selection=selection, values=values, dry_run=dry_run), \
                                patch("slam_experiment.cli.ExperimentRunner") as runner_type, \
                                contextlib.redirect_stderr(io.StringIO()) as stderr:
                            with self.assertRaises(SystemExit) as error:
                                main(selection + ["--num-aug-points", *values, *dry_run])
                            self.assertEqual(error.exception.code, 2)
                            self.assertIn("--num-aug-points is not supported for nn", stderr.getvalue())
                            runner_type.assert_not_called()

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

    def test_geometry_scale_sweep_records_conditions_and_repeats(self):
        values = [0.00025, 0.0005, 0.001, 0.002, 0.004]
        with tempfile.TemporaryDirectory() as directory:
            config = compose_config("velodyne", "fastlio2", "longcorridor", "geometry")
            config["ros"]["setup_scripts"] = []
            config["experiment"]["result_root"] = directory
            config["preprocess"]["params"] = {
                "num_aug_points": 9, "dir_sigma_rel": 0.01, "rng_seed": 12345,
            }
            with patch("slam_experiment.cli.compose_config", return_value=config), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main([
                    "--slam", "fastlio2", "--bag", "longcorridor",
                    "--augmentation", "geometry", "--num-aug-points", "1",
                    "--dir-sigma-rel", *map(str, values), "--repeat", "2", "--dry-run",
                ]), 0)
            self.assertEqual(config["preprocess"]["params"], {
                "num_aug_points": 9, "dir_sigma_rel": 0.01, "rng_seed": 12345,
            })
            self.assertEqual(len(list(Path(directory).iterdir())), len(values))
            for value in values:
                condition_dir = Path(directory) / (
                    f"longcorridor_fastlio2_augslam_geometry_num_aug_points_1_dir_sigma_rel_{value}"
                )
                sessions = list(condition_dir.iterdir())
                self.assertEqual(len(sessions), 1)
                session = sessions[0]
                with (session / "summary.csv").open() as stream:
                    rows = list(csv.DictReader(stream))
                self.assertEqual([float(row["dir_sigma_rel"]) for row in rows], [value] * 2)
                self.assertEqual([row["num_aug_points"] for row in rows], ["1"] * 2)
                for attempt in (1, 2):
                    metadata = yaml.safe_load(
                        (session / f"attempt_{attempt:03d}/metadata.yaml").read_text())
                    self.assertEqual(metadata["dir_sigma_rel"], value)
                    self.assertEqual(metadata["num_aug_points"], 1)
                    self.assertEqual(metadata["target_success_index"], attempt)
                    commands = metadata["commands"]["preprocess_params"]
                    self.assertEqual([command[:2] for command in commands],
                                     [["rosparam", "load"]] * 2 + [["rosparam", "set"]] * 3)
                    for parameter, expected in (("num_aug_points", "1"),
                                                ("dir_sigma_rel", str(value)),
                                                ("rng_seed", "12345")):
                        self.assertIn(["rosparam", "set",
                                       f"/cloud_augmenter_geometry/{parameter}", expected], commands)

    def test_geometry_scale_sweep_with_config_preserves_fixed_parameters_and_order(self):
        for params in ({}, {"num_aug_points": 3, "rng_seed": 17}):
            with self.subTest(params=params), tempfile.TemporaryDirectory() as directory:
                config = compose_config("velodyne", "nvliom", "multifloor", "geometry")
                config.pop("_selection")
                config["preprocess"]["params"] = params
                path = Path(directory) / "experiment.yaml"
                path.write_text(yaml.safe_dump(config))
                with patch("slam_experiment.cli.ExperimentRunner") as runner_type, \
                        contextlib.redirect_stdout(io.StringIO()):
                    runner_type.return_value.run.return_value = 0
                    self.assertEqual(main(["--config", str(path), "--dir-sigma-rel",
                                           "0.004", "0.00025", "--repeat", "3"]), 0)
                self.assertEqual(runner_type.call_count, 2)
                for call, value in zip(runner_type.call_args_list, (0.004, 0.00025)):
                    condition = call.args[0]
                    self.assertEqual(condition["preprocess"]["params"],
                                     dict(params, dir_sigma_rel=value))
                    self.assertEqual(condition["experiment"]["name"],
                                     f"multifloor_nvliom_augslam_geometry_dir_sigma_rel_{value}")
                    self.assertEqual(call.kwargs["repeat_override"], 3)

    def test_geometry_scale_sweep_stops_at_failure_limit(self):
        config = compose_config("velodyne", "nvliom", "multifloor", "geometry")
        config["ros"]["setup_scripts"] = []
        config["experiment"].update(required_successes=2, max_failures=1)
        attempts = []
        statuses = iter(["success", "success", "failed", "success", "failed"])

        def run_attempt(runner, attempt, target_success_index):
            value = runner.config["preprocess"]["params"]["dir_sigma_rel"]
            attempts.append((value, attempt, target_success_index))
            return {"status": next(statuses), "dir_sigma_rel": value}

        with tempfile.TemporaryDirectory() as directory:
            config["experiment"]["result_root"] = directory
            with patch("slam_experiment.cli.load_config", return_value=config), \
                    patch.object(ExperimentRunner, "_run_attempt", run_attempt), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["--config", "custom.yaml", "--dir-sigma-rel",
                                       "0.004", "0.002", "0.001"]), 1)
            self.assertEqual(attempts, [(0.004, 1, 1), (0.004, 2, 2),
                                       (0.002, 1, 1), (0.002, 2, 1), (0.002, 3, 2)])
            self.assertEqual(len(list(Path(directory).iterdir())), 2)

    def test_geometry_scale_sweep_rejects_invalid_arguments_before_starting(self):
        base = ["--slam", "fastlio2", "--bag", "longcorridor"]
        invalid = [
            ["--augmentation", "geometry", "--dir-sigma-rel", *values]
            for values in ([], ["0"], ["-0.1"], ["nan"], ["inf"], ["-inf"],
                           ["1e309"], ["abc"], ["0.001", "1e-3"])
        ]
        invalid.extend([
            ["--augmentation", mode, "--dir-sigma-rel", "0.001"]
            for mode in ("none", "spot", "hybrid", "nn")
        ])
        invalid.append(["--augmentation", "geometry", "--dir-sigma-rel", "0.001",
                        "--num-aug-points", "1", "2"])
        for arguments in invalid:
            with self.subTest(arguments=arguments), \
                    patch("slam_experiment.cli.ExperimentRunner") as runner_type, \
                    contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    main(base + arguments)
                self.assertEqual(error.exception.code, 2)
                runner_type.assert_not_called()

    def test_geometry_scale_sweep_rejects_invalid_config_before_starting(self):
        for override in ({"params": None}, {"command": []}, {"node_name": ""},
                         {"command": ["rosrun", "augslam", "cloud_augmenter_hybrid"]}):
            config = compose_config("velodyne", "fastlio2", "longcorridor", "geometry")
            config["preprocess"].update(override)
            with self.subTest(override=override), \
                    patch("slam_experiment.cli.load_config", return_value=config), \
                    patch("slam_experiment.cli.ExperimentRunner") as runner_type, \
                    contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    main(["--config", "custom.yaml", "--dir-sigma-rel", "0.001"])
                self.assertEqual(error.exception.code, 2)
                runner_type.assert_not_called()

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

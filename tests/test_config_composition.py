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


if __name__ == "__main__":
    unittest.main()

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
    def test_legacy_experiments_resolve_all_components(self):
        paths = sorted((CONFIG_DIR / "experiment").glob("*.yaml"))
        self.assertEqual(len(paths), 5)

        for path in paths:
            with self.subTest(condition=path.name):
                config = load_config(path)
                self.assertEqual(config["experiment"]["name"], path.stem)
                self.assertEqual(config["ros"]["setup_scripts"][0], "/opt/ros/noetic/setup.bash")
                self.assertEqual(len(config["ros"]["setup_scripts"]),
                                 len(set(config["ros"]["setup_scripts"])))
                for section in ("sensor", "slam", "logger", "bag"):
                    self.assertTrue(config[section]["command"])

                self.assertNotIn("preprocess", config)

    def test_cli_selections_compose_supported_conditions(self):
        for bag, slams in (("longcorridor", ("fastlio2", "nvliom")),
                           ("multifloor", ("fastlio2", "nvliom", "voxelmap"))):
            for slam in slams:
                for augmentation in ("none", "spot", "geometry", "hybrid"):
                    with self.subTest(bag=bag, slam=slam, augmentation=augmentation):
                        config = compose_config("velodyne", slam, bag, augmentation)
                        self.assertEqual(config["ros"]["setup_scripts"][0],
                                         "/opt/ros/noetic/setup.bash")
                        self.assertEqual(config["experiment"]["name"],
                                         f"{bag}_{slam}" + ("" if augmentation == "none" else
                                                           f"_augslam_{augmentation}"))
                        self.assertEqual(config["experiment"]["required_successes"],
                                         5 if slam == "voxelmap" else 10)
                        self.assertEqual(config["_selection"]["augmentation"], augmentation)
                        self.assertEqual("preprocess" in config, augmentation != "none")
                        if augmentation != "none":
                            self.assertTrue(config["slam"]["command"][1].endswith("_augslam.launch"))
                            self.assertEqual("mark_intensity:=false" in config["preprocess"]["command"],
                                             slam == "nvliom")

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
            self.assertIn("method:=geometry", metadata["commands"]["preprocess"])
            self.assertIn("mark_intensity:=false", metadata["commands"]["preprocess"])
            self.assertTrue(metadata["commands"]["slam"][1].endswith("nvliom_multifloor_augslam.launch"))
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

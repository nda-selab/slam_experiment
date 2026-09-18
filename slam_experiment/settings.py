from copy import deepcopy
from pathlib import Path
import os

import yaml


def _load_yaml(path):
    with Path(path).open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    if not isinstance(data, dict):
        raise ValueError(f"Config root must be a YAML mapping: {path}")

    return data


def _deep_merge(base, override):
    result = deepcopy(base)

    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = deepcopy(value)

    return result


def _resolve_config_path(value, base_dir):
    expanded = os.path.expandvars(os.path.expanduser(str(value)))
    path = Path(expanded)

    if not path.is_absolute():
        path = base_dir / path

    return path.resolve()


def _load_with_includes(path, ancestors=()):
    path = Path(path).resolve()
    if path in ancestors:
        chain = " -> ".join(str(item) for item in (*ancestors, path))
        raise ValueError(f"Cyclic config include: {chain}")

    data = _load_yaml(path)
    references = data.pop("includes", [])
    common = data.pop("common", None)
    if common:
        references = [common, *references]
    if not isinstance(references, list):
        raise ValueError(f"includes must be a YAML list: {path}")

    result = {}
    sources = []
    for reference in references:
        child_path = _resolve_config_path(reference, path.parent)
        if not child_path.is_file():
            raise FileNotFoundError(f"Included config not found: {child_path}")
        child, child_sources = _load_with_includes(child_path, (*ancestors, path))
        result = _merge_config(result, child)
        sources.extend(child_sources)

    return _merge_config(result, data), [*sources, str(path)]


def _merge_config(base, override):
    merged = _deep_merge(base, override)
    base_scripts = base.get("ros", {}).get("setup_scripts", [])
    override_scripts = override.get("ros", {}).get("setup_scripts", [])
    if base_scripts and override_scripts:
        merged["ros"]["setup_scripts"] = list(dict.fromkeys([*base_scripts, *override_scripts]))
    return merged


def load_config(path):
    path = Path(path).expanduser().resolve()
    config, sources = _load_with_includes(path)

    required = ("experiment", "slam", "logger", "bag")
    missing = [key for key in required if key not in config]
    if missing:
        raise ValueError(f"Missing config sections: {', '.join(missing)}")

    config["_config_path"] = str(path)
    if len(sources) > 1:
        config["_common_config_path"] = sources[0]
    config["_included_config_paths"] = sources[:-1]

    return config


def compose_config(sensor, slam, bag, augmentation="none"):
    root = Path(__file__).resolve().parent / "config"
    selected = {
        "sensor": sensor,
        "slam": slam,
        "bag": bag,
        "augmentation": augmentation,
    }
    components = [
        root / "common.yaml",
        root / "sensor" / f"{sensor}.yaml",
        root / "slam" / f"{slam}_{bag}.yaml",
        root / "bag" / f"{bag}.yaml",
    ]
    if augmentation != "none":
        components.extend([
            root / "preprocess" / f"augslam_{augmentation}.yaml",
            root / "slam" / f"{slam}_{bag}_augslam.yaml",
        ])

    missing = [path for path in components if not path.is_file()]
    if missing:
        raise ValueError(
            "Unsupported experiment selection; missing component(s): "
            + ", ".join(str(path.relative_to(root)) for path in missing)
        )

    config = {}
    sources = []
    for path in components:
        part, part_sources = _load_with_includes(path)
        config = _merge_config(config, part)
        sources.extend(part_sources)

    name = f"{bag}_{slam}"
    if augmentation != "none":
        name += f"_augslam_{augmentation}"
        if slam == "nvliom":
            config["preprocess"]["command"].append("mark_intensity:=false")
    config["experiment"]["name"] = name
    config["_config_path"] = None
    config["_common_config_path"] = str(components[0])
    config["_included_config_paths"] = sources
    config["_selection"] = selected
    return config


def expand_arg(value, variables=None):
    value = os.path.expandvars(os.path.expanduser(str(value)))
    if variables:
        value = value.format(**variables)
    return value


def expand_command(command, variables=None):
    if not isinstance(command, list) or not command:
        raise ValueError("command must be a non-empty YAML list")
    return [expand_arg(arg, variables) for arg in command]

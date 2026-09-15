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


def load_config(path):
    path = Path(path).expanduser().resolve()
    condition_config = _load_yaml(path)

    common_ref = condition_config.pop("common", None)
    common_path = None

    if common_ref:
        common_path = _resolve_config_path(common_ref, path.parent)
        if not common_path.is_file():
            raise FileNotFoundError(f"Common config not found: {common_path}")

        common_config = _load_yaml(common_path)
        config = _deep_merge(common_config, condition_config)
    else:
        config = condition_config

    required = ("experiment", "slam", "logger", "bag")
    missing = [key for key in required if key not in config]
    if missing:
        raise ValueError(f"Missing config sections: {', '.join(missing)}")

    config["_config_path"] = str(path)
    if common_path is not None:
        config["_common_config_path"] = str(common_path)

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

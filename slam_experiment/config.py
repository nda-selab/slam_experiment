from pathlib import Path
import os
import yaml


def load_config(path):
    path = Path(path).expanduser().resolve()
    with path.open("r", encoding="utf-8") as f:
        config = yaml.safe_load(f) or {}

    required = ("experiment", "slam", "logger", "bag")
    missing = [key for key in required if key not in config]
    if missing:
        raise ValueError(f"Missing config sections: {', '.join(missing)}")

    config["_config_path"] = str(path)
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

#!/usr/bin/env python3
"""Evaluate and compare CSV trials listed in a YAML file, without ROS."""
import argparse
from pathlib import Path
import sys

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from slam_evaluation.batch import evaluate_batch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True, type=Path, help='YAML trial list')
    parser.add_argument('--plot', action='store_true',
                        help='Save an HTML comparison viewer for two or more trials (no SVG files)')
    args = parser.parse_args()
    try:
        output = evaluate_batch(args.config, plot=args.plot)
        print(f'Saved batch evaluation: {output}')
    except (ValueError, OSError, KeyError, yaml.YAMLError) as error:
        parser.exit(2, f'Error: {error}\n')


if __name__ == '__main__':
    main()

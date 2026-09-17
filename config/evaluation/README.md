# Configuration

## evaluation.yaml

| Variable | Type | Description |
|---|---|---|
| `gt_csv` | string | |
| `estimate_time_unit` | string | |
| `gt_time_unit` | string | |
| `time_min` | string | |
| `time_max` | string | |
| `alignment` | string | |
| `position_error_frame` | string | |
| `linear_velocity_error_frame` | string | |
| `angular_velocity_error_frame` | string | |

## evaluation_batch_*.yaml

| Section | Variable | Type | Description |
|---|---|---|---|
|  | `evaluation_config` | string |  |
|  | `output_dir` | string |  |
| `trials` | `label` | string |  |
| `trials` | `group` | string |  |
| `trials` | `csv` | string |  |

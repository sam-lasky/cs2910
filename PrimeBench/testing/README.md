# Testing

This directory contains the main testing infrastructure for PrimeBench,
including test configuration, distributed execution, performance
monitoring, data processing, and result aggregation.

## File Overview

### [test.py](test.py)

Serves as the main entry point for PrimeBench and is responsible for:

- Generating test configurations based on user-defined parameters.
- Allocating and establishing connections to Aster machines.
- Coordinating the setup and execution of Prime and Spines.
- Distributing workloads across participating replicas.
- Monitoring replica and driver statuses in real time.
- Dynamically adjusting workloads to satisfy minimum trial durations.
- Detecting and handling trial failures and timeouts.
- Coordinating the collection and processing of experimental results.

### [data_processing.py](data_processing.py)

Responsible for processing, aggregating, and storing experimental data.

- Collects and stores individual replica logs.
- Calculates throughput, latency, and IPC send stall metrics.
- Records individual trial results and failure information.
- Aggregates performance metrics across successful trials.
- Exports experimental results in JSON and CSV formats.

## Test Configuration

All user-configurable testing parameters are defined at the beginning
of [test.py](test.py).

| Parameter | Description |
|-----------|-------------|
| `total_replicas_used` | Number of participating replicas. |
| `min_trial_time` | Minimum trial duration in seconds. |
| `updates` | Initial number of updates per trial. |
| `num_trials` | Number of trials per test configuration. |
| `spines_encryption_status` | Spines encryption status (0 = disabled, 1 = enabled). |
| `max_po_list` | Maximum number of concurrent outstanding PO requests. |
| `emulated_list` | Number of emulated clients per driver. |
| `timeout_value` | Maximum trial duration in seconds. |
| `distribution` | Number of replicas running a driver process. |

**Note:** The current implementation restricts testing to configurations
where `MAX_PO_IN_FLIGHT` equals the number of emulated clients per driver.
This restriction can be removed in `run_tests_aster()`.

## Execution

After completing the initial setup and configuring the desired testing
parameters, execute the following command from this directory:

    python test.py

## Experimental Results

Each execution creates a timestamped directory within `results/`
containing the following files and directories:

| File / Directory | Description |
|------------------|-------------|
| `all_tests_results.json` | Aggregated results across all test configurations. |
| `all_tests_results.csv` | CSV representation of aggregated results. |
| `failures.txt` | Recorded trial failures and associated error messages. |
| `test_configurations/` | Individual test configurations and their respective trials. |
| `summary.json` | Aggregated results for a specific test configuration. |
| `results.json` | Performance metrics for an individual trial. |
| `replica_{id}_logs/` | Individual replica stdout and stderr logs. |

Failed trials are recorded but excluded from aggregated performance
metrics.

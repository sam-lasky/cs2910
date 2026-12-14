import json
import csv
from statistics import mean
from PrimeBench.common.paths import RESULTS_DIR


# ============================================================
# DATA PROCESSING GLOBAL VARIABLES
# ============================================================

logs = {}
"""
Stores accumulated replica logs where
k = (current_test_configuration, replica_id, current_trial, log_type)
v = accumulated log string
"""

final_results = {}
"""
Stores the individual trial results for each test configuration.
"""

all_tests_results = {}
"""
Stores the aggregated results across all test configurations.
"""

# CONVERTS JSON TO CSV, NOT AN IDEAL APPROACH 
def write_csv(test_name: str):
    """
    Writes aggregated test configuration results to a CSV file.
    """

    rows = []

    for results in all_tests_results.values():
        row = {
            **results["configuration"],
            **{k: v for k, v in results.items() if k != "configuration"}
        }

        rows.append(row)

    if not rows:
        return

    with open(RESULTS_DIR / test_name / "all_tests_results.csv",
              "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)



def store_logs(stdout: str, stderr: str, replica_id: int,
               current_test_configuration: tuple, current_trial: int):
    """
    Accumulates stdout and stderr logs for the specified replica
    and trial.
    """
    for log_type, content in [("stdout", stdout), ("stderr", stderr)]:
        key = (current_test_configuration, replica_id, current_trial, log_type)
        logs[key] = logs.get(key, "") + content


def process_trial_results(
    driver_results: dict[int, str],
    failed: bool,
    dynamic_updates: int,
    current_test_configuration: tuple,
    current_trial: int,
    num_trials: int,
    test_name: str
):
    """
    Processes the results of an individual trial, calculates
    performance metrics, and writes trial results and replica
    logs to their corresponding directories.
    """

    if not failed:
        elapsed_time = 0
        total_send_stalls = 0
        expected_throughput = 0
        actual_throughput = 0
        average_latency = 0
        max_latency = float("-inf")
        min_latency = float("inf")
        earliest_start = float("inf")
        latest_finish = float("-inf")

        # Process the results returned by each driver
        for result in driver_results.values():

            values = result.split(",")[1:]

            total_send_stalls += int(values[1])
            expected_throughput += float(values[2])
            min_latency = min(min_latency, float(values[4]))
            max_latency = max(max_latency, float(values[5]))
            average_latency += float(values[6])
            earliest_start = min(earliest_start, float(values[7]))
            latest_finish = max(latest_finish, float(values[8]))

        # Average latency across all drivers
        average_latency = (
            average_latency / len(driver_results)
            if driver_results else None
        )

        # Total elapsed time across all drivers
        elapsed_time = latest_finish - earliest_start

        # Calculate actual throughput
        actual_throughput = (
            dynamic_updates / elapsed_time
            if elapsed_time > 0 else None
        )

    # Failed trial
    else:
        elapsed_time = None
        total_send_stalls = None
        expected_throughput = None
        actual_throughput = None
        average_latency = None
        max_latency = None
        min_latency = None
        earliest_start = None
        latest_finish = None

    trial_outcome = "FAILED" if failed else "PASSED"

    # Stores the test configuration directory name in the form:
    #   MAX_PO_(max_po)_REPLICAS_(num_replicas)_ENCRYPT_(encryption_status)_DIST(distribution)__CLIENTS_(num_emulated_clients)
    config_name = "_".join(
        f"{name}_{value}" for name, value in zip(
            ("MAX_PO", "REPLICAS", "ENCRYPT", "DIST", "CLIENTS"),
            current_test_configuration
        )
    )
    # Create the directory associated with the current trial
    trial_dir = (
        RESULTS_DIR / test_name / 'test_configurations' /config_name /
        f"{trial_outcome}_trial_{current_trial}"
    )

    trial_dir.mkdir(parents=True, exist_ok=True)

    trial_data = {
        "outcome": trial_outcome,
        "elapsed_time": elapsed_time,
        "total_send_stalls": total_send_stalls,
        "expected_throughput": expected_throughput,
        "actual_throughput": actual_throughput,
        "average_latency": average_latency,
        "max_latency": max_latency,
        "min_latency": min_latency,
        "earliest_start": earliest_start,
        "latest_finish": latest_finish,
        "dynamic_updates": dynamic_updates
    }

    # Write the trial results
    with open(trial_dir / "results.json", "w") as f:
        json.dump(trial_data, f, indent=4)

    # Write accumulated replica logs
    handle_logs(trial_dir, current_test_configuration, current_trial)

    # Store the trial results for subsequent aggregation
    final_results.setdefault(
        current_test_configuration, []
    ).append(trial_data)

    # All trials for the current configuration have completed
    if current_trial == num_trials:
        process_configuration_results(
            current_test_configuration, test_name
        )


def handle_logs(trial_dir, current_test_configuration: tuple,
                current_trial: int):
    """
    Writes accumulated stdout and stderr logs for each replica
    participating in the current trial and removes the processed
    logs from memory.
    """

    for key, content in list(logs.items()):

        config, replica_id, trial, log_type = key

        if config == current_test_configuration and trial == current_trial:

            replica_dir = trial_dir / f"replica_{replica_id}_logs"
            replica_dir.mkdir(exist_ok=True)

            if content:
                (replica_dir / f"{log_type}.txt").write_text(
                    content, encoding="utf-8"
                )

            # Remove processed logs from memory
            del logs[key]


def process_configuration_results(
    current_test_configuration: tuple,
    test_name: str
):
    """
    Aggregates the results of all trials associated with the
    current test configuration and writes the resulting summary
    to disk.
    """

    trials = final_results[current_test_configuration]

    # Only successful trials contribute to performance metrics
    passed = [
        trial for trial in trials
        if trial["outcome"] == "PASSED"
    ]

    summary = {
        "configuration": {
            "max_po": current_test_configuration[0],
            "replica_count": current_test_configuration[1],
            "encryption": current_test_configuration[2],
            "distribution": current_test_configuration[3],
            "emulated_clients": current_test_configuration[4]
        },
        "total_trials": len(trials),
        "passed_trials": len(passed),
        "failed_trials": len(trials) - len(passed),
        "failure_rate": (len(trials) - len(passed)) / len(trials),
        "average_dynamic_updates": mean(
        t["dynamic_updates"] for t in passed
        ) if passed else None,
        "elapsed_time": mean(
            t["elapsed_time"] for t in passed
        ) if passed else None,

        "total_send_stalls": mean(
            t["total_send_stalls"] for t in passed
        ) if passed else None,

        "expected_throughput": mean(
            t["expected_throughput"] for t in passed
        ) if passed else None,

        "actual_throughput": mean(
            t["actual_throughput"] for t in passed
            if t["actual_throughput"] is not None
        ) if any(t["actual_throughput"] is not None for t in passed) else None,

        "average_latency": mean(
            t["average_latency"] for t in passed
        ) if passed else None,

        "min_latency": min(
            t["min_latency"] for t in passed
        ) if passed else None,

        "max_latency": max(
            t["max_latency"] for t in passed
        ) if passed else None
    }

    config_name = "_".join(
    f"{name}_{value}" for name, value in zip(
        ("MAX_PO", "REPLICAS", "ENCRYPT", "DIST", "CLIENTS"),
        current_test_configuration
    )
    )

    config_dir = RESULTS_DIR / test_name / "test_configurations" / config_name

    # Write the summary for the current configuration
    with open(config_dir / "summary.json", "w") as f:
        json.dump(summary, f, indent=4)

    # Update the results across all configurations
    all_tests_results[config_name] = summary

    with open(RESULTS_DIR / test_name / "all_tests_results.json", "w") as f:
        json.dump(all_tests_results, f, indent=4)

    # # Record the completed test configuration
    # with open("completed_configs.txt", "a") as f:
    #     f.write("_".join(map(str, current_test_configuration)) + "\n")
    write_csv(test_name)

def record_failure(test_name: str, current_test_configuration: tuple,
                   current_trial: int, failure_msg: str,
                   additional_info: str = ""):
    """
    Appends the failure information associated with the current
    trial to failures.txt.
    """

    with open(RESULTS_DIR / test_name / "failures.txt", "a") as f:
        f.write(
            f"{current_test_configuration} Trial {current_trial}: "
            f"{failure_msg}{additional_info}\n"
        )
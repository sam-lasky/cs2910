# CS2910: Master's Project
### Prime: An Experimental Analysis of Performance, Scalability, and System Limitations

**University of Pittsburgh**  
**School of Computing and Information**  
**M.S. in Computer Science**  
**Fall 2026**

**Author:** Samuel Lasky  
**Email:** sjl79@pitt.edu  
**Faculty Advisor:** Dr. Amy Babay

## Project Overview

This project investigates the performance and scalability of Prime, a Byzantine fault-tolerant (BFT) state machine replication protocol, through experimental analysis of throughput, latency, and system stability under varying workloads and system configurations.

Testing at higher workloads revealed several previously unidentified implementation issues that adversely affected Prime's performance and, in some cases, resulted in indefinite execution stalls. A significant portion of this project was dedicated to investigating and resolving these issues and establishing the performance limitations of Prime's current implementation.

As part of this project, an automated distributed testing framework, **PrimeBench**, was developed to facilitate experimentation with Prime.

## Getting Started

 **Entry Point:** [`PrimeBench/testing/test.py`](PrimeBench/testing/test.py) serves as the main entry point for PrimeBench. All user-configurable testing parameters are defined at the beginning of this file. Modify these parameters as desired and execute the script to begin testing. A setup guide is included in its README [PrimeBench](https://github.com/sam-lasky/cs2910/tree/main/PrimeBench). 

## PrimeBench

PrimeBench is a Python-based testing framework that automates the configuration, deployment, execution, and collection of experimental results across multiple physical machines.

Once the desired testing parameters have been specified, PrimeBench generates and executes the corresponding test configurations without requiring further user intervention. Testing progress and individual replica statuses can be monitored in real time through a terminal-based interface.

### Functionality

- Automated configuration, compilation, and deployment of Prime and Spines.
- Concurrent management of remote machines through SSH subprocesses.
- Distribution of client workloads across multiple replicas.
- Dynamic adjustment of workload sizes to satisfy minimum trial durations.
- Real-time process monitoring and failure detection.
- Automated collection and aggregation of experimental data.
- Remote process termination and cleanup.

## Testing Environment

PrimeBench was developed using Python 3.12.4 and supports execution on Windows and macOS.

The framework is currently configured for distributed testing on Local Network 1 of the University of Pittsburgh's Aster testbed. Each participating Prime replica operates on a separate physical machine.

Access to the Aster testbed requires an authorized University of Pittsburgh account.

## Configuration

Testing parameters are defined in [`PrimeBench/testing/test.py`](PrimeBench/testing/test.py), which serves as the entry point for PrimeBench.

| Parameter | Description |
|-----------|-------------|
| `total_replicas_used` | Number of participating Prime replicas. |
| `max_po_list` | Maximum number of outstanding preorder requests permitted per replica. |
| `emulated_list` | Number of clients emulated by each driver process. |
| `distribution` | Number of replicas assigned a driver process. |
| `spines_encryption_status` | Disables (`0`) or enables (`1`) Spines link encryption. |
| `updates` | Initial total number of client updates. |
| `num_trials` | Number of trials executed per test configuration. |
| `min_trial_time` | Minimum trial duration in seconds. |
| `timeout_value` | Trial timeout in seconds. |

## Experimental Results

Experimental results are stored locally in JSON format and organized by test configuration and trial number. Each trial directory contains its associated performance metrics and process logs, organized by replica.

Upon completion of all trials for a given configuration, the results are aggregated and stored in a corresponding `summary.json` file.

## Modifications to Prime

Modifications to the original Prime implementation include:

- Runtime configuration of driver workload parameters.
- Increased driver workload capacity.
- Additional throughput and latency measurements.
- Support for distributed workload generation and performance measurement.
- Non-blocking transmission of client updates and send stall tracking.
- Resolution of a preordering flow control issue that could result in indefinite execution stalls.

A detailed discussion of these modifications, their motivation, and their impact on system performance is provided in the accompanying project report.

## Dependencies

### Local Controller

- Python 3.12.4
- SSH client

### Remote Machines

The following packages are used to build and execute Prime, Spines, and the remote PrimeBench scripts.

| Package | Purpose |
|---------|---------|
| `build-essential` | Compilation tools and development libraries. |
| `gcc` | GNU C compiler. |
| `g++` | GNU C++ compiler. |
| `make` | Build automation. |
| `libssl-dev` | OpenSSL cryptographic libraries and development headers. |
| `flex` | Lexical analyzer generation. |
| `bison` | Parser generation. |
| `git` | Source code management. |
| `groff` | Document and manual page formatting. |
| `python3` | Execution of remote PrimeBench scripts. |
| `iproute2` | Network configuration and diagnostics. |
| `iputils-ping` | Network connectivity testing. |

### Installation

    sudo apt update
    sudo apt install -y \
        build-essential gcc g++ make libssl-dev \
        flex bison git groff python3 iproute2 iputils-ping

## License and Attribution

This work was developed by Samuel Lasky in fulfillment of the CS2910 Master's Project requirement for the Master of Science in Computer Science program at the University of Pittsburgh.

### Original Software

- **Prime:** https://github.com/jhu-dsn/prime
- **Spines:** Included within the original Prime source tree under `prime/spines/`.

This project builds upon and extends the original Prime and Spines software. All copyrights, licenses, and intellectual property rights associated with these projects remain with their respective original authors and contributors.

PrimeBench, project-specific source code modifications, configuration scripts, deployment utilities, and testing infrastructure were developed for academic and research purposes.

All original license terms and copyright notices remain applicable.

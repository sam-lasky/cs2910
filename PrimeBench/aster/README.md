# Aster

This directory contains the scripts responsible for remote machine
allocation, SSH communication, and distributed test execution across
the University of Pittsburgh's Aster cluster.

## File Overview

### [aster_common.py](aster_common.py)

Runs locally and is responsible for:

- Allocating available Aster machines.
- Establishing and maintaining SSH connections.
- Cloning or updating the GitHub repository on each machine.
- Launching `aster_replica.py` on each allocated machine.
- Facilitating communication between the controller and remote machines.

### [aster_replica.py](aster_replica.py)

Runs on each allocated Aster machine and is responsible for:

- Receiving and processing commands from the local controller.
- Configuring, compiling, and launching Prime and Spines.
- Launching workload drivers when instructed.
- Monitoring active processes and collecting performance metrics.
- Returning execution status, experimental results, and logs.
- Terminating processes upon completion or timeout.

## Communication Protocol

Communication occurs through the standard input and output streams
of persistent SSH subprocesses.

| Command | Description |
|---------|-------------|
| `STARTUP_STATUS` | Verify that the remote worker is ready. |
| `SETUP_TEST:` | Configure and launch Prime and Spines. |
| `DRIVER` | Launch the workload driver. |
| `CURRENT_STATUS` | Retrieve process status, results, and logs. |
| `disconnect` | Terminate the remote session. |

## Configuration

The following variables are defined in `aster_common.py`:

- `pitt_id` — Pitt username used for SSH authentication.
- `skipped_machines` — Aster machines excluded from allocation.

## Execution

Neither script requires manual execution. Both are invoked
automatically through [test.py](../testing/test.py).

## Aster Server Network Configuration [As of 10/8/2026]

| Server | Pitt Network | Local Network 1 | Local Network 2 |
|--------|--------------|-----------------|-----------------|
| aster1 | 10.27.1.10 | 192.168.53.10 | 192.168.54.10 |
| aster2 | 10.27.1.11 | 192.168.53.11 | 192.168.54.11 |
| aster3 | 10.27.1.12 | 192.168.53.12 | 192.168.54.12 |
| aster4 | 10.27.1.13 | 192.168.53.13 | 192.168.54.13 |
| aster5 | 10.27.1.14 | 192.168.53.14 | 192.168.54.14 |
| aster6 | 10.27.1.15 | 192.168.53.15 | 192.168.54.15 |
| aster7 | 10.27.1.16 | 192.168.53.16 | 192.168.54.16 |
| aster8 | 10.27.1.17 | 192.168.53.17 | 192.168.54.17 |
| aster9 | 10.27.1.18 | 192.168.53.18 | 192.168.54.18 |
| aster10 | 10.27.1.19 | 192.168.53.19 | 192.168.54.19 |
| aster11 | 10.27.1.20 | 192.168.53.20 | 192.168.54.20 |
| aster12 | 10.27.1.21 | 192.168.53.21 | 192.168.54.21 |
| aster13 | 10.27.1.22 | 192.168.53.22 | 192.168.54.22 |
| aster14 | 10.27.1.23 | 192.168.53.23 | 192.168.54.23 |
| aster15 | 10.27.1.24 | 192.168.53.24 | 192.168.54.24 |
| aster16 | 10.27.1.25 | 192.168.53.25 | 192.168.54.25 |
| aster17 | 10.27.1.26 | 192.168.53.26 | 192.168.54.26 |
| aster18 | 10.27.1.27 | 192.168.53.27 | 192.168.54.27 |
| aster19 | 10.27.1.28 | 192.168.53.28 | 192.168.54.28 |
| aster_LAN_20 | 10.27.1.29 | 192.168.53.29 | 192.168.54.29 |

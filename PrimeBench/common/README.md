# Common

This directory contains shared modules responsible for Prime and
Spines configuration, compilation, process management, directory
path management, and multithreaded communication.

## File Overview

### [config.py](config.py)

Responsible for dynamically updating Prime and Spines configuration
files based on the current test configuration.

- Updates replica IDs and IP address mappings.
- Configures Spines network topology and encryption settings.
- Updates `NUM_F`, `NUM_K`, and `MAX_PO_IN_FLIGHT` in Prime's `def.h`.
- Provides configuration file validation utilities.

### [paths.py](paths.py)

Defines centralized filesystem paths used throughout PrimeBench.
All paths are dynamically resolved relative to the repository's
root directory.

### [prime_manager.py](prime_manager.py)

Responsible for the configuration, compilation, and execution of Prime.

- Maps replica counts to their corresponding `NUM_F` and `NUM_K` values.
- Updates Prime configuration files.
- Compiles Prime using the specified test parameters.
- Loads the appropriate pre-generated cryptographic keys.
- Starts and terminates Prime processes.
- Monitors startup and captures debugging information through GDB.

### [spines_manager.py](spines_manager.py)

Responsible for the configuration, compilation, and execution of Spines.

- Updates Spines configuration files.
- Compiles Spines if the executable does not already exist.
- Validates and loads pre-generated cryptographic keys.
- Starts and terminates Spines processes.
- Verifies handshake completion between all participating replicas.

### [threads.py](threads.py)

Provides shared multithreading utilities for concurrent communication
with remote Aster machines.

- Creates and manages background threads.
- Sends commands and concurrently retrieves responses.
- Handles thread synchronization and timeouts.
- Associates responses with their corresponding Aster machines.

## Execution

None of the modules in this directory require manual execution.
They are imported and utilized by other PrimeBench components
throughout the testing process.

# PrimeBench

PrimeBench is a distributed benchmarking framework developed to automate
the deployment, configuration, execution, and performance evaluation of
Prime, a Byzantine fault-tolerant replication system.

The framework supports automated experimentation across multiple
machines within the University of Pittsburgh's Aster cluster.

# The Steps of Running PrimeBench
## Step 1. Have a valid University of Pittsburgh account that is authorized to access the Aster cluster

## Step 2. VPN Setup
The GlobalProtect VPN is required access the aster cluster remotely. You can find the download located at https://software.pitt.edu. 

In the GlobalProtect, enter `portal-palo.pitt.edu` in the portal address field. 

Use your Pitt credentials when prompted for your username and password.

## Step 3. SSH Public Key Authentication Setup

Run the [setup_aster_ssh.ps1](setup_aster_ssh.ps1) script located in this directory to generate an SSH key pair on your local machine and distribute the public key to each Aster machine (1–20, excluding 3).

You will be prompted to enter your password once per machine during the initial setup. Upon completion, PrimeBench will be able to establish SSH connections without manual password entry.

Replace "USERNAME" with your Pitt ID in the script.


## Step 4. Prime/Spines Key Generation

If your intended replica count is missing from either `cs2910/keys/prime_keys/` or `cs2910/keys/spines_keys/`, navigate to `cs2910/keys/` and execute the following command:

```bash
python3 key_gen.py both <max_replica_count>
```

For example, `python3 key_gen.py both 10` generates Prime and Spines keys for all replica counts from 6 through 10, inclusive.

**Note:** This script overwrites existing keys. If the required keys are already present, skip this step.

## Step 5. aster_common modification

Change pitt_id in PrimeBench/aster/aster_common.py to your Pitt Id. 

## Step 6. aster_common modification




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



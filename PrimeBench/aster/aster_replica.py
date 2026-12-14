import sys
import subprocess
import time
import os
import threading
import socket
import json

# local 
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from PrimeBench.common.spines_manager import *
from PrimeBench.common.prime_manager import *
from PrimeBench.aster.aster_common import generate_machine_list
from threading import Timer
from PrimeBench.common.paths import PRIME_DIR

# * * * ** * * ** * * * *
# * * * * GLOBALS * * * *
# * * * ** * * ** * * * *

# Unique integer identifier of the Replica 
local_replica_id = None
# Unique integer identifer of the Aster Machine
aster_machine_id = None
# Total # of replicas being used
num_replicas = None
# Assume Aster_1_LAN in all cases
env = 'aster_LAN_1'
# MAX_PO_IN_FLIGHT (prime/src/def.h)
max_po = None
# Encrypted or Plain (prime/spines/daemon/spines.conf, IT_LinkCrypto, IT_LinkEncrypt)
encrypt = None
# Assigned a driver (yes/no)
assigned_driver=False
# k,v = (replica ID: int), (replica IP: string)
id_to_ip={}
# Tracks make counts (spines/prime) initialized to 0
make_count_prime = 0
# Driver program output
driver_out = None

# Offset position of the stdout log 
stdout_offset = 0
# Offset position of the stderr log
stderr_offset = 0
# Fires when aster replica has not heard from the central controller after so many seconds
exit_timer = None

# Populates the id_to_ip dictionary where the >> REPLICA ID<< is passed as the
# key and its IP is assigned as the value 
def build_id_to_ip_map():
    global local_replica_id
    for replica_id, (aster_id, _) in enumerate(generate_machine_list(num_replicas),start=1):
            id_to_ip[replica_id]=f'192.168.53.{aster_id+9}'
            if aster_id==aster_machine_id:
                local_replica_id=replica_id


def kill_driver(wait_time)->None:
    """
    Terminates the driver process on this aster machine.

    Args:
        wait_time: Amount of seconds to wait before returning control to caller 

    Returns:
        None
    """
    subprocess.run(["pkill", "-x", "driver"], check=False)
    time.sleep(wait_time)


def kill_all(wait_time:float)-> None:
    """
    Terminates all relevant processes on this aster machine.

    Args:
        wait_time: Amount of seconds to wait before returning control to caller 

    Returns:
        None
    """
    kill_driver(wait_time=0)
    kill_prime(wait_time=0)
    kill_spines(wait_time=0)
    time.sleep(wait_time)


def get_active_processes() -> str:
    """
    Returns all relevant processes on this aster machine as a string.
    'p' if prime is running else ""     + 
    's' if spines is running else ""    +
    'd' if driver is running else ""    
    
    Args:
        None
    
    Returns: 
        active_processes
    """
    active_processes = ""

    for process_name in ['spines', 'prime', 'driver']:
        result = subprocess.run(
            ["pgrep", "-x", process_name],
            capture_output=True
        )

        if result.returncode == 0:
            active_processes += process_name[0]

    return active_processes


# Sets up the environment for the current testing configuration sent by the 
# central controller 
def setup_test_environment(passed_po:int, passed_rep_count:int, passed_encrypt:int):
    global max_po, num_replicas, encrypt, make_count_prime, stdout_offset, stderr_offset
    
    # Preserve old global values 
    old_max_po = max_po
    old_num_replicas = num_replicas
    old_encrypt = encrypt

    # Update globals to reflect current test config 
    max_po = passed_po
    num_replicas=passed_rep_count
    encrypt=passed_encrypt

    # Update id_to_ip mapping [replica ID -> IP address].
    # Uses generate_machine_list() which produces the same machine list on every replica
    # when given the same num_replicas value
    build_id_to_ip_map()

    # All Possible Actions 
    #   Note: Spines only needs to be made once regardless of what changes. This is handled by default when the first setup_spines is 
    #   run which checks if Spines has already been made, otherwise it makes it. 
    rebuild_prime = False
    configure_spines = False
    restart_prime = False
    restart_spines = False

    if (make_count_prime ==0) or( num_replicas != old_num_replicas):
        rebuild_prime = True
        restart_prime = True
        configure_spines = True
        restart_spines = True

    if max_po != old_max_po:
        rebuild_prime = True
        restart_prime = True

    if encrypt != old_encrypt:
        configure_spines = True
        restart_spines = True
        restart_prime = True

    # SETUP SPINES!
    if configure_spines:
        setup_spines(id_to_ip, encrypt)
    # START SPINES! (start spines exits out the curr spines process & starts it up again)
    if restart_spines:
        start_spines(id_to_ip, local_replica_id)

    # SETUP PRIME!
    if rebuild_prime:
        setup_and_build_prime(id_to_ip, num_replicas, max_po)
        make_count_prime+=1

    # START PRIME! (start prime exits out the curr prime process & starts it up again)
    if restart_prime:
        start_prime(id_to_ip, local_replica_id)
        stdout_offset = 0
        stderr_offset = 0


'''
  Alarm(PRINT, "Usage: ./client\n"
      "\t -l IP (A.B.C.D)\n"
      "\t -c count_of_transactions_to_benchmark\n"
      "\t -i client_id, indexed base 1\n"
      "\t[-s server_id, indexed base 1]\n"
      "\t[-n num_clients_to_emulate]\n"
      "\t[-r num_prime_replicas]\n"
  );
''' 
# Runs the driver process on this replica.
# The comment above describes its usage (taken from driver.c)
def run_driver(updates:int, num_clients:int):
    
    # Kill any leftover drivers from previous runs
    kill_driver(wait_time=1)
    
    # Get this replica's IP address 
    my_ip = id_to_ip[local_replica_id]
    
    # Construct the driver command
    driver_command =(
        f"./driver -l {my_ip} "
        f"-c {updates} "
        f"-i {local_replica_id} "
        f"-s {local_replica_id} "
        f"-n {num_clients} "
        f"-r {num_replicas}"
    )

    # Spawn a driver subprocess using driver_Command
    driver_subprocess = subprocess.Popen(
        driver_command.split(),
        cwd=PRIME_DIR / "bin",
        stdin=subprocess.DEVNULL,
        # Pipe child stdout to Parent 
        stdout=subprocess.PIPE,
        # Pass child stderr to stdout which gets piped to parent 
        stderr=subprocess.STDOUT,
        text=True
    )

    # Return reference to driver subprocess
    return driver_subprocess


# Reads the driver's output 
def read_driver_output(process:subprocess.Popen, state):
    line:str
    for line in process.stdout:
        if line.startswith("Highest SeqNo Processed="):
            state["progress"] = line.strip()
        elif line.startswith("RESULT,"):
            state["result"] = line.strip()


def main():

    # globals
    global assigned_driver,make_count_prime, stdout_offset, stderr_offset

    # Terminates any leftover spines/driver/prime processes 
    kill_all(wait_time=0.5)

    # Wipe the prime_status/error logs 
    for log in ("prime_status.log", "prime_err.log"):
        open(log, "w").close()
    
    # Initialize log offsets  
    stdout_offset = 0
    stderr_offset = 0

    '''
        [STEP 2] Listen for commands from test.py & respond accordingly (as described beneath)
    '''

    # driver subprocess reference
    driver_process = None
    # "progress" --> printouts by driver program (every 1k updates)
    # "result" --> metrics when driver completes successfully 
    driver_state = {"progress": None, "result": None}

    # If the replica does not hear from the central controller for 5 minutes, assume it has terminated.
    # Kill all processess associated w/ the replica & exit when timer expires. 
    exit_timer = Timer(300,timeout)
    exit_timer.start()

    # Flag that indicates whether or not this is the first msg from the central controller
    first_msg:bool = True

    # Central controller passes commands to the replica's stdin over SSH
    for command in sys.stdin:

        # reset timer 
        exit_timer.cancel()
        exit_timer = Timer(300,timeout)
        exit_timer.start()

        # remove leading/trailing whitespace
        command = command.strip()
        
        # response to central controller
        response = None

        # STARTUP_STATUS: ready to receive commands from the central controller
        if command == 'STARTUP_STATUS':
            response= 'READY'

        # CURRENT_STATUS
        # returns replica id, machine id, num replicas, encryption, max po, assigned driver (t/f), active processes
        # driver status (if applicable, running status or completed), logs (stdout/err)
        elif command == 'CURRENT_STATUS':
    
            result = driver_state["result"]
            driver_status = "FINISHED" if result else (driver_state["progress"] or "N/A")

            # Gets response as JSON (cleaner this way)
            response = get_status(result, driver_status)



        # Sets up the test environment (Spines/Prime)
        elif command.startswith('SETUP_TEST:'):

            # Terminate any leftover driver from the previous trial
            kill_driver(wait_time=0)

            # Check whether Prime or Spines has crashed
            active_processes = get_active_processes()

            # Force a complete restart if a required process is missing
            if not first_msg and ("p" not in active_processes or "s" not in active_processes):
                kill_all(wait_time=1)
                make_count_prime = 0
            
            # Reset variables associated w/ driver process (new test)
            assigned_driver=False
            driver_state = {"progress": None, "result": None}
            driver_process = None

            # Update test environment variables, remake prime if necessary, reboot spines/prime if necessary
            setup_test_environment(*map(int, command.split(':', 1)[1].split()))
            
            # This is the first message, we want to skip all the setup messages written during initialization 
            # by updating the stdout/stderr offset pointers 
            if first_msg: 
                first_msg=False
                stdout_offset = os.path.getsize("prime_status.log")
                stderr_offset = os.path.getsize("prime_err.log")

            response='READY'

        # Run the driver program on this replica: passed as DRIVER <TOTAL_UPDATES> <NUM_CLIENTS_TO_EMULATE>
        elif command.startswith('DRIVER '):
            assigned_driver=True # this replica was assigned a driver process 
            _,updates,num_clients = command.split()
            driver_process=run_driver(int(updates), int(num_clients))
            driver_state = {"progress": None, "result": None}
            # Create a new thread that monitors the driver's progress
            threading.Thread(
                target=read_driver_output,
                args=(driver_process, driver_state),
                daemon=True,
            ).start()
            response='DRIVER STARTED'

        # Terminate, try/finally will handle killing processes 
        elif command == 'disconnect':
            exit_timer.cancel()
            break

        # Print response (Written to stdout, read by SSH subprocess, flush so immediate)
        print(response,flush=True)


def get_status(result, driver_status):
    """
    Collects the current machine state, including replica configuration,
    active processes, driver status, benchmark results, and logs.

    Args:
        result: Results returned by the assigned driver.
        driver_status: Current execution status of the assigned driver.

    Returns:
        str: JSON-serialized representation of the machine state.
    """
    response = json.dumps({
        "replica_id": local_replica_id,
        "machine_id": aster_machine_id,
        "num_replicas": num_replicas,
        "encryption": encrypt,
        "max_po": max_po,
        "assigned_driver": assigned_driver,
        "processes": get_active_processes().strip(),
        "driver_status": driver_status or "",
        "driver_result": result or "",
        "logs":get_logs()
    })

    return response


# Get Prime stdout/stderr starting in the position in each log where 
# stdout/stderr_offset has last left off
def get_logs():

    global stdout_offset, stderr_offset
    logs = ['prime_status.log','prime_err.log']
    offsets = [stdout_offset, stderr_offset]
    std_out,std_err = '',''

    for log,offset in zip(logs, offsets) :
        # Use rb since we are dealing with file offsets, bytes = simpler & more suitable  
        with open(log, 'rb') as prime_log:

            # Go to the position in the log @ the offset (dont send the entire log every call = unnecessary sends)
            prime_log.seek(offset)

            # Starting at the line at the location given by the offset 
            while True: 

                # Save the starting position in the event the line is not fully written
                # (i.e. prime has started but has not finished writing this specific line)
                line_start = prime_log.tell()
                line = prime_log.readline()
                
                # Case 1: No lines remain (EOF, line="")
                if not line:
                    break

                # Case 2: Incomplete line (Prime still writing)
                if not line.endswith(b'\n'):
                    prime_log.seek(line_start)
                    break
                
                # prime stdout
                if log == 'prime_status.log':
                    # Only records lines associated with PO_CERT, all other info scrapped. (SHOULD WE RETURN MORE?)
                    # if line.startswith(b'***PO_CERT_SUCCESS'):
                    std_out += line.decode('utf-8', errors='replace')
                    stdout_offset = prime_log.tell()
                # prime stderr, returns everything
                else:
                    std_err += line.decode('utf-8', errors='replace')
                    stderr_offset = prime_log.tell()


    # return as dict
    return {"stdout": std_out, "stderr": std_err}


# TIMEOUT: Have not heard from the central controller in 5 minutes, assume it has terminated. 
# Kill all processess associated w/ aster replica on this machine & exit 
def timeout():
    # Kill all processes
    kill_all(wait_time=0)
    # Terminate the aster_replica script on this machine
    os._exit(0) 
    # This code is executing in a separate thread, not main. exit(0) will just term the thread
    # leaving the main thread running


if __name__ == "__main__":
    try:
        # Retrieve & set the machine id
        aster_machine_id = int(socket.gethostname().split('.')[0].removeprefix('aster'))
        main()
    finally:
        if exit_timer is not None:
            exit_timer.cancel()

        kill_all(wait_time=0)

        for log in ("prime_status.log", "prime_err.log"):
            if os.path.exists(log):
                os.remove(log)
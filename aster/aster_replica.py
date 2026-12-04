
import sys
import subprocess
import time
import os
import threading
import socket
import json

# local 
sys.path.insert(0, "..")
from common.spines_manager import *
from common.prime_manager import *
from aster_common import EXPECTED_ASTER_RESPONSES, generate_machine_list
from threading import Timer

# * * * ** * * ** * * * *
# * * * * GLOBALS * * * *
# * * * ** * * ** * * * *


# Unique integer identifier of the Replica 
local_replica_id = None
# Unique integer identifer of the Aster Machine
aster_machine_id = None
# Total # of replicas being used
num_replicas = None
# Assume Aster_1_LAN in all cases (for now, TODO: EXPAND TO ALL ENVs)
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

# Populates the id_to_ip dictionary where the >> REPLICA ID<< is passed as the
# key and its IP is assigned as the value 
def build_id_to_ip_map():
    global local_replica_id
    # 53 if LAN_1, 54 if LAN_2
    LAN = '53' if env == 'aster_LAN_1' else '54'
    for replica_id, (aster_id, _) in enumerate(generate_machine_list(num_replicas),start=1):
            id_to_ip[replica_id]=f'192.168.{LAN}.{aster_id+9}'
            if aster_id==aster_machine_id:
                local_replica_id=replica_id

'''
    Kills any leftover driver processes on the replica, waits
    for wait_time before returning control in order to avoid 
    buggy behavior if the caller attempts to run drive directly
    after
'''
def kill_driver(wait_time):
    subprocess.run(["pkill", "-x", "driver"], check=False)
    time.sleep(wait_time)

'''
    Kills all processes on the replica 
'''
def kill_all(wait_time:float):
    kill_driver(wait_time=0)
    kill_spines(wait_time=0)
    kill_prime(wait_time=0)
    time.sleep(wait_time)


'''
    Spawns a subprocess on the replica that checks if the
    prime, spines and driver processes are running
'''
def get_active_processes():
    active_processes = ""
    for process_name in ['spines', 'prime', 'driver']:
        result = subprocess.run(["pgrep", "-x", process_name], capture_output=True)
        active_processes += f"[{process_name.capitalize()}]: {'Running' if result.returncode == 0 else 'None'}, "
    return active_processes.rstrip(", ")


'''
    Sets up the environment for the current testing configuration
'''
def set_up_test_env(passed_po:int, passed_rep_count:int, passed_encrypt:int):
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

    # All possibilties actions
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
    Runs the driver process on this replica 
  Alarm(PRINT, "Usage: ./client\n"
      "\t -l IP (A.B.C.D)\n"
      "\t -c count_of_transactions_to_benchmark\n"
      "\t -i client_id, indexed base 1\n"
      "\t[-s server_id, indexed base 1]\n"
      "\t[-n num_clients_to_emulate]\n"
      "\t[-r num_prime_replicas]\n"
  );
'''
def run_driver(updates:int, num_clients:int):
    kill_driver(wait_time=1)
    my_ip = id_to_ip[local_replica_id]
    driver_command =(
        f"./driver -l {my_ip} "
        f"-c {updates} "
        f"-i {local_replica_id} "
        f"-s {local_replica_id} "
        f"-n {num_clients} "
        f"-r {num_replicas}"
    )
    driver_subprocess = subprocess.Popen(
        driver_command.split(),
        cwd="../prime/bin",
        stdin=subprocess.DEVNULL,
        # Pipe child stdout to Parent 
        stdout=subprocess.PIPE,
        # Pass child stderr to stdout which gets piped to parent 
        stderr=subprocess.STDOUT,
        text=True
    )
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
    # Update globals with passed args 
    global assigned_driver,make_count_prime, stdout_offset, stderr_offset

    '''
        [STEP 1] As soon as the replica launches, terminate 
        any leftover Driver/Spines/Prime processes from previous
        runs & purge the logs to avoid using stale data, reset offsets
        associated with these logs to 0 
    '''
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

    # If the replica does not hear from the remote controller for 5 minutes, assume it has terminated.
    # Kill all processess associated w/ the replica & exit when timer expires. 
    exit_timer = Timer(300,timeout)
    exit_timer.start()

    # Flag that indicates whether or not this is the first msg from the remote controller
    first_msg:bool = True

    # Remote controller passes commands to the replica's stdin over SSH
    for command in sys.stdin:

        # reset timer 
        exit_timer.cancel()
        exit_timer = Timer(300,timeout)
        exit_timer.start()

        # remove leading/trailing whitespace
        command = command.strip()
        
        # response to remote controller
        response = None

        # STARTUP_STATUS: ready to receive commands from the remote controller
        if command == 'STARTUP_STATUS':
            response= 'READY'
        
        # CURRENT_STATUS
        elif command == 'CURRENT_STATUS':
            '''
                Gets replica id, aster machine id, total replicas, encryption setting,
                MAX_PO setting, assigned driver (Yes/No) ,all active processes, 
            '''
            result = driver_state["result"]
            driver_status = "FINISHED" if result else (driver_state["progress"] or "N/A")

            # Gets response as JSON (cleaner this way)
            response = get_state(result, driver_status)

    
        # Sets up the test environment (Spines/Prime)
        elif command.startswith('SETUP_TEST:'):
            # Reset variables associated w/ driver process (new test)
            assigned_driver=False
            driver_state = {"progress": None, "result": None}
            driver_process = None

            set_up_test_env(*map(int, command.split(':', 1)[1].split()))
            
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
            threading.Thread(
                target=read_driver_output,
                args=(driver_process, driver_state),
                daemon=True,
            ).start()
            response='DRIVER STARTED'
    
        # A machine's prime/spines/driver process crashed, restart erythang
        elif command.startswith('REBOOT'):
            # Generate response to the local controller
            response = get_state(result, driver_status)
            # Kill all active processes 
            kill_all(1)
            # Reset make count prime (technically this is a hard 'reboot')
            make_count_prime=0

        # Print response (Written to stdout, read by SSH subprocess, flush so immediate)
        print(response,flush=True)

# Get machine state 
def get_state(result, driver_status):
    response = json.dumps({
        "replica_id": local_replica_id,
        "machine_id": aster_machine_id,
        "num_replicas": num_replicas,
        "encryption": encrypt,
        "max_po": max_po,
        "assigned_driver": assigned_driver,
        "processes": get_active_processes().strip(),
        "driver_status": driver_status,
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
                if log == 'prime_status.log':
                    # Only records lines associated with PO_CERT, all other info scrapped. (SHOULD WE RETURN MORE?)
                    if line.startswith(b'***PO_CERT_SUCCESS'):
                        std_out += line.decode('utf-8', errors='replace')
                    stdout_offset = prime_log.tell()
                # Returns everything in the stderr
                else:
                    std_err += line.decode('utf-8', errors='replace')
                    stderr_offset = prime_log.tell()

    # returns 'stdout|stderr' OR stdout OR stderr OR ''
    return std_out + ('|' if std_out and std_err else '') + std_err

# TIMEOUT: Have not heard from the remote controller in 5 minutes, assume process terminated. 
# Kill all processes associated w/ aster replica on this machine & exit 
def timeout():
    # Kill all processes
    kill_all()
    # Terminate aster_replica script
    exit(0)



'''
    python aster_replica
    NO ARGS
'''
if __name__ == "__main__":
    try:
        # Retrieve & set the machine id
        aster_machine_id = int(socket.gethostname().split('.')[0].removeprefix('aster'))
        main()
    finally:
        # << CLEANUP >> 
        # kills all active processes on this replica before exiting
        kill_all(wait_time=0)

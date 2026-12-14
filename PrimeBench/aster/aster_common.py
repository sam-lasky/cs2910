import subprocess
import sys
from pathlib import Path

# local imports
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from PrimeBench.common import threads


skipped_machines = [i for i in range(8,21)] + [3]
"""
    List of all the aster machines that should be skipped when allocating
    machines (in use, do not work, etc.)
"""

machines_in_use = []
"""
    List of all the aster machines currently being used by the test program.
    Each list element is a list in the form [aster_id:int, started:Bool] where
    started indicates if the start_replica(...) function has been called on 
    the machine with the associated aster_id (i.e., is this machine already setup & running)
"""

pitt_id = 'sjl79'
"""
    Used for SSH'ing into Aster. Change it to yours. 
"""

def start_replicas(sessions: dict[int, subprocess.Popen]):
    """
        Establishes SSH connections to all inactive Aster machines, synchronizes
        the remote Git repository, and launches aster_replica.py on every machine.

        Uses concurrent threads to verify successful startup and stores the
        newly created SSH subprocesses in the passed sessions dictionary.

        Args:
            sessions (dict[int, subprocess.Popen]): Dictionary mapping Aster
                machine IDs to their associated SSH subprocesses. Updated in place.

        Returns:
            None

        Raises:
            RuntimeError: If any machine fails to respond successfully within
                the specified startup timeout.
    """

    # Stores threads used to check on SSH subprocess statuses
    active_threads=[]

    # Git command sent to the machine: Clone the repo if it is not in
    # the home directory, otherwise update the repo. 
    git_command = (
        '{ if [ -d cs2910/.git ]; then '
        'git -C cs2910 fetch origin && '
        'git -C cs2910 reset --hard origin/main; '
        'else git clone https://github.com/sam-lasky/cs2910.git; '
        'fi; } > /dev/null && '
    )

    # Create SSH subprocesses for all machines in machines_in_use where
    # (aster_id=...,started=False), append these to sessions_new.
    for machine in machines_in_use:

        # started = T/F 
        started = machine[1]

        # Machine not started, start it. 
        if not started:

            # Get the machine's id
            machine_id = machine[0]

            # cd into the aster directory and run the aster_replica script on the replica
            # which will run until the parent process issues a termination message.
            replica_startup_command = (
                'cd cs2910/PrimeBench/aster && '
                f'python3 -u aster_replica.py'
            )

            # Start a new ssh subprocess & run the git and startup commands, store
            # in the sessions dictionary using key machine_id
            sessions[machine_id] = subprocess.Popen(
                ['ssh','-T','-o','ConnectTimeout=5',f'{pitt_id}@aster{machine_id}.cs.pitt.edu',
                 git_command+replica_startup_command],
                 stdin=subprocess.PIPE,
                 stdout=subprocess.PIPE,
                 stderr=subprocess.PIPE,
                 text=True
            )

            # Write to the replica on the machine requesting its status (startup)
            # Note: No delay is required after starting the SSH subprocess.
            # Input written to stdin is buffered locally until SSH establishes
            # the connection and can forward it to the remote aster machine
            sessions[machine_id]
            write_to_aster(ssh_subprocess=sessions[machine_id], msg='STARTUP_STATUS')

            # Create a thread that monitors the SSH subprocess associated with aster # machine id 
            # Wait for the machine to respond with a 'READY' to indicate the connection was successful 
            # Otherwise TIMEOUT (3 secs)/FAILURE (returns T/F, respectively)      
            thread, thread_response = threads.create_thread(read_from_aster, sessions[machine_id])
            active_threads.append((machine_id, thread, thread_response))

    # Check to see if all machines have successfully connected. If so return, otherwise print and 
    # raise a runtime error.
    # RECALL machines_in_use = [aster_id:int, started:Bool]
    results:dict = threads.wait_for_threads(active_threads, timeout=10)

    err_msg=''
    for machine_id, response in sorted(results.items()):

        # Get the subprocess reference associated with machine_id
        process = sessions[machine_id]

        if not response:
            err_msg+=f'Aster {machine_id} failed to connect.\n'

            # Subprocess terminated 
            if process.poll() is not None:
                err_msg += process.stderr.read() + '\n'
            # Timeout
            else:
                err_msg += 'Startup timed out.\n'

    if err_msg:
        raise RuntimeError(err_msg)

'''
    Writes a message to the aster replica 
'''
def write_to_aster(ssh_subprocess:subprocess.Popen, msg:str):
    # Need a newline at the end for this to work, to be consistent
    # remove any whitespace in msg and append a newline at the end
    # just to play it safe 
    msg = msg.strip()+'\n'

    # Write the message to the ssh subprocess's stdin
    ssh_subprocess.stdin.write(msg)

    # Write it ASAP
    ssh_subprocess.stdin.flush()

'''
    Read the response from the aster replica being communicated with via ssh_process subprocess 
'''
def read_from_aster(ssh_process:subprocess.Popen, response:list):
    response.append(ssh_process.stdout.readline().strip())



'''
    Starting at aster machine w/ id 20, iterate backwards and add each machine that is not in skipped_machines +
    machines_in_use to machines_in_use until num_replicas number of machines have been assigned. 

    If there are not enough available machines to fufill num_replicas, raise a runtime error  
'''
def generate_machine_list(num_replicas:int):
    # All machines already acquired 
    if len(machines_in_use)==num_replicas:
        return machines_in_use

    # Total list of skips (in use & skipped)
    total_skip_list = skipped_machines + [machine[0] for machine in machines_in_use]

    # Starting at machine 20, iterate backwards
    for aster_id in range(20,0,-1):
        # curr aster id not in the skip list, add it
        if aster_id not in total_skip_list:
            # add aster_id to in use list 
            machines_in_use.append([aster_id,False])
            # list has been filled, sort the global machines_pending and return
            if len(machines_in_use)==num_replicas:
                # sort in ascending order
                machines_in_use.sort()
                return machines_in_use
            
    # Not enough machines are available to fufill num_replicas 
    if len(machines_in_use)<num_replicas:
        raise ValueError("Not enough aster machines available. Exiting.")


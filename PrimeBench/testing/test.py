import os
import sys
from pathlib import Path
import csv
import math
import json
from time import sleep,monotonic
from datetime import datetime

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PrimeBench.aster import aster_common
from PrimeBench.common.paths import RESULTS_DIR
from PrimeBench.common import threads 
import data_processing

# ============================================================
# TEST CONFIGURATION GLOBAL VARIABLES
# ============================================================

total_replicas_used:list[int] = [6]
"""Number of replicas being used"""

min_trial_time:int = 20
"""Minimum number of seconds a test trial must run for. If this threshold is not reached, updates gets dynamically recalculated & the trial is
rerun."""

updates:int= 25000
"""Total number of updates per test configuration (updated during test time, hardcoded to 25k)"""

num_trials:int = 3 
"""Number of trials per distinct test configuration in test_configurations"""

spines_encryption_status:int = [0]
"""0 indicates plaintext, 1 encrypted (Spines network overlay)"""

# max_po_list:list[int] = [10,20,25,45,50,75,100,125,150,200,250,375,500,750,1000]
max_po_list:list[int] = [30,35,40]

"""Maximum number of PO_REQUESTS Prime allows to be in flight concurrently"""

# emulated_list:list[int] = [10,20,25,45,50,75,100,125,150,200,250,375,500,750,1000]
emulated_list:list[int] = [30,35,40]
"""The number of emulated clients a driver process is emulating (i.e., the maximum number of outstanding updates the driver permits)"""

timeout_value:int = 60
"""The amount of time a trial can run before a timeout is triggered, termininating the test and marking it a failure"""

distribution:list[int] = [6]
# distribution: list[int] = list(range(1, total_replicas_used[0] + 1))
"""The number of replicas that are assigned a driver process"""

# ============================================================
# TEST RUNTIME STATE 
# ============================================================

test_configurations = []
"""Stores all the distinct test configurations, each represented
as a tuple (max_po, replica_count, encryption, distribution, emulated_clients)
"""

ssh_sessions = {}
"""Dictionary which holds the ssh sessions (running as subprocesses) references which communicate with 
the aster machines. 
key = aster_machine_id (int, valid range 1 to 20)
value = ssh subprocess reference
"""

test_name = None
"""Name of this test instance, generated in setup()"""

current_test_configuration = None
"""The current test configuration that is being executed"""

previous_test_configuration = None
"""The previous test configuration that executed"""


current_trial = 1
"""The current trial for the current test configuration"""

failure_msg=''
"""
    Stores the reason for a trial failure. Empty if no failure has been detected. 
"""

total_failures = 0
"""
    The total number of observed trial failures across all test configurations 
"""

def generate_all_test_configurations()->None:
    """
        Generates all test configurations using in a way that 
        minimizes the number of remakes/restarts 
    """
    for replica_count in total_replicas_used:
        for max_po in max_po_list:
            for encryption_value in spines_encryption_status:
                for dist in distribution:
                    for num_emulated in emulated_list:
                        test_configurations.append((max_po, replica_count, encryption_value, dist, num_emulated))


def allocate_machines(replica_count:int, ssh_sessions:dict):
    """
        Connects to replica_count number of replicas via SSH and writes
        to ssh_sessions k,v = aster id, ssh reference
    """
    
    # Update the machines_in_use global in aster_common
    aster_common.generate_machine_list(replica_count)
    
    # Start all the newly allocated machines & return the 
    # list of subprocesses associated with these machines 
    return aster_common.start_replicas(ssh_sessions)


def print_status(curr_test: tuple, test_number: int, failure_count: int, total_trials:int,updates_per_driver,states: dict,num_clients=0):
    """
    Displays the current test configuration, trial progress, failure counts,
    and the statuses of all participating replicas.

    Args:
        curr_test (tuple): Current test configuration.
        test_number (int): Index of the current test configuration.
        failure_count (int): Number of failures for the current configuration.
        total_trials (int): Total number of trials per configuration.
        updates_per_driver (int): Number of updates assigned to each driver.
        states (dict): Replica states indexed by Aster machine ID.
        num_clients (int, optional): Number of emulated clients. Defaults to 0.

    Returns:
        None
    """

    print("\033[2J\033[H", end="", flush=True)
    print('\n')
    print("=" * 48)
    print("              ASTER TESTING STATUS")
    print(f"                 TEST {test_number+1:,} OF {len(test_configurations):,}")
    print(f"                 Total failures across all tested configs: {total_failures:,}")
    print("=" * 48)
    print(f"  CURRENT CONFIGURATION (Current failure count for this configuration = {failure_count})")
    print("-" * 48)
    print(f"  MAX PO           : {curr_test[0]:,}")
    print(f"  Replicas         : {curr_test[1]}")
    print(f"  Encryption       : {'ENABLED' if curr_test[2] else 'DISABLED'}")
    print(f"  Distribution     : {curr_test[3]}")
    print(f"  Emulated Clients : {curr_test[4]:,}")
    print(f"  Current Trial:   : {current_trial}/{total_trials}")
    print("=" * 48)
    print_replica_statuses(states,updates_per_driver)
   
def print_replica_statuses(states: dict, updates_per_driver) -> None:
    """
    Displays the current state of all participating replicas, including
    active processes, driver status, and test progress.

    Args:
        states (dict): Replica states indexed by Aster machine ID.
            None indicates that the machine did not respond.
        updates_per_driver (int): Total number of updates assigned to each
            driver, used to calculate test completion percentage.

    Returns:
        None
    """

    for machine_id, status in sorted(states.items()):

        if not status:
            print(f"ASTER {machine_id}: No response")
            continue

        # Processes running on current machine (relevant to the test)
        active_processes = status['processes']
        processes_printout ='Prime | ' if 'p' in active_processes else ''
        processes_printout += 'Spines' if 's' in active_processes else ''
        processes_printout += ' | Driver' if  'd' in active_processes else ''

        # Print test state
        print(f"ASTER {machine_id}: Replica ID: {status['replica_id']} | Aster Machine: {status['machine_id']} | Total Replicas: {status['num_replicas']} | Encryption: {status['encryption']} | MAX PO: {status['max_po']}")
        # Print all active processes
        print(f"  ACTIVE PROCESSES: {processes_printout}")
        # Print driver information if applicable
        if bool(status['assigned_driver']):
            print(f"  Assigned Driver: {status['assigned_driver']} | Driver Status: {status['driver_status']}")
            _, _, count = status["driver_status"].partition("Total Updates Processed=")

            if count and updates_per_driver:
                completed = int(count.split()[0])
                print(f"  TEST STATUS = {completed:,}/{updates_per_driver:,} ({completed / updates_per_driver:.1%})")
        print()


def collect_replica_states(ssh_sessions: dict, driver_results: dict[int, str]):
    """
    Retrieves the current states of all participating replicas, collects
    completed driver results, and stores replica logs.

    Args:
        ssh_sessions (dict): SSH subprocesses indexed by Aster machine ID.
        driver_results (dict[int, str]): Dictionary updated with completed
            driver results, indexed by Aster machine ID.

    Returns:
        dict[int, dict | None]: Parsed replica states indexed by Aster
            machine ID. None indicates that the machine did not respond.
    """
    
    results = get_replica_states(ssh_sessions)
    states = {}

    for machine_id, response in sorted(results.items()):

        if not response:
            states[machine_id] = None
            continue

        status = json.loads(response)
        states[machine_id] = status

        # Store completed driver results
        result = status["driver_result"]
        if result:
            driver_results[machine_id] = result

        # Store stdout/err logs associated with the current replica/trial #
        data_processing.store_logs(
            status["logs"]["stdout"],
            status["logs"]["stderr"],
            status["replica_id"],
            current_test_configuration,
            current_trial
        )

    return states


def get_replica_states(ssh_sessions):
    """
    Retrieves the states of all participating replicas and checks for
    missing responses or crashed processes. Updates the global failure message if a failure is detected.

    Args:
        ssh_sessions (dict): SSH subprocesses indexed by Aster machine ID.

    Returns:
        dict[int, str | None]: Raw JSON status responses indexed by Aster
            machine ID. Each response contains the replica ID, machine ID,
            replica count, encryption setting, MAX PO, driver assignment,
            active processes, driver progress, and completed driver results.
            None indicates that no response was collected.
    """

    global failure_msg

    # Retrieve status from all replicas
    results =  send_command_to_replicas(
        ssh_sessions, "CURRENT_STATUS", timeout=15,
        allow_missing=True,
    )

    # Go through every machine's out and check if a process has crashed.
    # If so, record the failure. 
    for machine_id in sorted(results.keys()):
        
        # Get the aster machine's status response 
        response = results[machine_id]

        # Trial fail check 1: The aster machine did not respond  
        if not response:
            
            failure_msg+=f'Aster {machine_id} did not respond to the status update request\n'

        else:
            
            # Get replica status (its a json now!)
            status = json.loads(response)
            
            # Get the list of all active processes on this machine 
            active_processes = status["processes"]
           
            # bool - this machine assigned a driver
            assigned_driver = status["assigned_driver"]

            # bool - is the spines process running on this machine
            spines_running = "s" in active_processes
            
            # bool - is the prime process running on this machine 
            prime_running = "p" in active_processes
            
            # bool - is the driver process running on this machine 
            driver_running = "d" in active_processes

            # Trial fail check 2
            process_status =''
            if not spines_running:
                process_status+='<Spines>'
            if not prime_running:
                process_status+='<Prime>'
            result = status["driver_result"]           
            if assigned_driver and not driver_running and not result:
                process_status+='<Driver>'
            if process_status:
                process_status+=' not running'
                failure_msg+=f'Aster {machine_id}: '+ process_status+'\n'

    return results

# Runs every test configuration stored in test_configurations
def run_tests_aster():

    # Number of total failures across all configurations | currently running test configuration
    global total_failures, current_test_configuration,previous_test_configuration

    # Iterate through all test configurations & execute each one
    for test_number,current_test in enumerate(test_configurations):

        # Set the previous test config
        previous_test_configuration = current_test_configuration
        # Set the current test config
        current_test_configuration = current_test

        # Unpack the curr test tuple
        (
            max_po,
            replica_count,
            encryption_status,
            distribution,
            num_clients_to_emulate
        ) = current_test

        # UNCOMMENT THIS IF YOU ONLY WANT CONFIGS TO RUN WHERE num emulated == max po 
        # if num_clients_to_emulate!=max_po:continue

        # Allocates more aster machines if ssh_sessions < replica_count
        if len(ssh_sessions)<replica_count:
            allocate_machines(replica_count,ssh_sessions)

        # Run all the trials for the current configuration, returns total number of failures 
        total_failures+=run_trials(current_test, test_number)


def setup_aster_replicas() -> None:
    """
    Sends the current test configuration to all participating Aster
    replicas and verifies that each successfully initialized its test
    environment (Prime and Spines).

    Updates the global failure_msg with any replicas that failed
    to initialize or respond within the specified timeout.

    Args:
        None

    Returns:
        None
    """
    global failure_msg

    max_po, replica_count, encryption_status, _, _ = current_test_configuration

    command = f"SETUP_TEST: {max_po} {replica_count} {encryption_status}"

    print("\nReplicas are currently setting up the test environment...")

    responses = send_command_to_replicas(
        ssh_sessions, command, timeout=30, allow_missing=True
    )

    for machine_id, response in responses.items():
        if not response or response.strip() != "READY":
            failure_msg += f"Aster {machine_id} failed SETUP_TEST\n"

def start_drivers(dynamic_updates: int) -> None:
    """
    Starts the driver process on the assigned Aster machines,
    selecting machines in ascending order of machine ID.

    Args:
        dynamic_updates (int): Total number of updates distributed
            evenly among the assigned drivers.

    Returns:
        None
    """
    _, _, _, distribution, num_clients_to_emulate = current_test_configuration

    # Get the machines assigned a driver
    driver_ids = sorted(ssh_sessions)[:distribution]
    driver_ssh_sessions = {
        machine_id: ssh_sessions[machine_id] for machine_id in driver_ids
    }

    # DRIVER <NUM_UPDATES> <NUM_CLIENTS_TO_EMULATE>
    command = f"DRIVER {dynamic_updates // distribution} {num_clients_to_emulate}"

    send_command_to_replicas(driver_ssh_sessions, command, timeout=5)

    # Return the aster machine ids running driver processes
    return driver_ids

def run_trials(current_test: tuple, test_number: int) -> int:
    global current_trial, failure_msg

    # Unpack the curr test tuple
    (
        max_po,
        replica_count,
        encryption_status,
        distribution,
        num_clients_to_emulate
    ) = current_test

    # The number of updates get scaled up if the current test configuration fails
    # to meet the time threshold
    dynamic_updates = updates

    # Trial counter for current config
    current_trial = 1

    # Number of failures experienced by this config
    failures = 0

    # Run the current configuration num_trials number of times
    while (current_trial<=num_trials):

        failure_msg = ''

        trial_outcome: str = ''
        """Outcome of the current trial, represented as 'SUCCESS' or a string describing the failure."""

        driver_results: dict[int, str] = {}
        """Maps each Aster machine ID to its driver program's raw
        final results for the current trial."""

        '''
            [STEP 1] Set up the test: Send the test configuration information to each aster replica. 
        '''
        setup_aster_replicas()

        # An error was encountered when setting up the current configuration, terminate. 
        if failure_msg:
            raise RuntimeError(failure_msg)

        states = collect_replica_states(ssh_sessions, driver_results)

        # Print the overall test status 
        print_status(
            current_test, test_number, failures,
            num_trials, dynamic_updates // distribution,
            states, num_clients_to_emulate
        )

        '''
            [STEP 2] Starting at the aster machine number (ascending), start the driver
            process on all the aster machines assigned one 
        '''
        driver_ids = start_drivers(dynamic_updates)

        if failure_msg:
            raise RuntimeError(failure_msg)

        '''
            [STEP 3] RUN THE TRIAL!
        '''
        # Retrieve and print the states of all participating replicas every 2 seconds
        # during trial execution. If a replica fails to respond or a required process
        # crashes, mark the trial as failed. If the 2-minute trial deadline is exceeded,
        # terminate the trial and mark it as failed.
        
        deadline = monotonic() + timeout_value 
        trial_start_time = monotonic() # time the trial started 
        trial_in_progress = True 

        print("We are here now!")
        
        # Run the trial!
        while trial_in_progress:

            states = collect_replica_states(ssh_sessions, driver_results)

            print_status(
                current_test, test_number, failures,
                num_trials, dynamic_updates // distribution,
                states, num_clients_to_emulate
            )

            # <<<FAILURE>>>
            # A failure was detected. Possible causes:
            #   - Unresponsive replica
            #   - Required Spines/Prime/Driver process not running on a replica
            if failure_msg:
                trial_outcome = failure_msg
                trial_in_progress = False

            # <<<SUCCESS>>>
            # All replicas assigned driver processes have returned their results 
            elif all(machine_id in driver_results for machine_id in driver_ids):
                trial_outcome = "SUCCESS"
                trial_in_progress = False

            # <<<FAILURE>>>
            # The time threshold has been exceeded
            elif monotonic() >= deadline:
                trial_outcome = "TIMEOUT"
                trial_in_progress = False

            # <<TRIAL STILL IN PROGRESS>
            # Sleep for two seconds before the next state request
            else:
                print(f'\nTimeout will trigger in {deadline-monotonic():.0f} seconds')
                sleep(2)

        # Time the trial ended
        trial_end_time = monotonic()

        # Trial completed successfully
        if trial_outcome=="SUCCESS":

            # Enforce time threshold
            trial_time = trial_end_time - trial_start_time

            # Time requirement satisfied
            if trial_time>=min_trial_time:
                # Analyze & Store the trial results and associated logs
                data_processing.process_trial_results(
                driver_results, False, dynamic_updates,
                current_test_configuration, current_trial,
                num_trials, test_name
                )
            # Recalculate num of updates & rerun trial
            else:
                dynamic_updates = math.ceil(
                    dynamic_updates * min_trial_time / trial_time
                )
                # reset timeout
                deadline = monotonic() + timeout_value
                continue

        # Trial Failed
        else:
            additional_msg = trial_outcome if trial_outcome!=failure_msg else ""

            # Records the failure information in failure.txt
            data_processing.record_failure(
                test_name, current_test_configuration,
                current_trial, failure_msg, additional_msg
                )

            # Stores results, failure information and logs associated with this trial
            failures += 1
            data_processing.process_trial_results(
                None, True, dynamic_updates,
                current_test_configuration, current_trial,
                num_trials, test_name
            )

        # Increment the current trial number
        current_trial += 1

    return failures

'''
    Send the command to the participating aster machines in ssh_sessions. Create a thread for each machine being sent to for monitoring. Returned 
    value is the dictionary results where k,v =replica id, response. If there is no response then an error
    is raised and the program terminates 
'''
def send_command_to_replicas(ssh_sessions:dict,command:str,timeout:float,allow_missing=False):
    # Stores all active threads 
    active_threads=[]

    # where machine_id ==> aster_id && process ==> the ssh subprocess communicating with that machine
    for machine_id, process in sorted(ssh_sessions.items()):
        # Create a thread for this machine & issue the command 
        threads.send_and_create_thread(
            active_threads,
            machine_id,
            process,
            command,
            aster_common.write_to_aster,
            aster_common.read_from_aster
        )
        
    # Wait for threads 
    results = threads.wait_for_threads(active_threads,timeout=timeout)

    # check results & issue required errs 
    for machine_id, response in sorted(results.items()):
        if not response and not allow_missing:
            process = ssh_sessions[machine_id]
            if process.poll() is not None and process.stderr is not None:
                print(f"ASTER {machine_id} STDERR:")
                print(process.stderr.read())
            raise RuntimeError(f"ASTER {machine_id} failed to reply to {command!r}")

    return results

# Set up the testing environment
def setup():

    # Clear terminal for readability
    print("\033[H\033[J", end="", flush=True)
    print("Setting things up...")

    # Directory name of the test this script instance is running  
    global test_name
    
    # Name the test directory: test_month-day-year_hour-minute-second the test was run 
    test_name = datetime.now().strftime("test_%m-%d-%y_%H-%M-%S")
    
    # results/test_name
    test_dir = RESULTS_DIR / test_name
    
    # Create the directory at the path stored in test_dir
    test_dir.mkdir(parents=True)

    # Generate all the test configurations (which gets stored in test_configurations global)
    generate_all_test_configurations()

def main():

    # Set up the testing environment
    setup()

    # Run all test configurations using the Aster machines
    run_tests_aster()

if __name__ == "__main__":
    # Run the test script
    try:
        main()
    # Issue disconnect msg to each participating aster replica (they will kill all active processes spawned by this script)
    finally:
        for process in ssh_sessions.values():
            process.stdin.write("disconnect\n")
            process.stdin.flush()
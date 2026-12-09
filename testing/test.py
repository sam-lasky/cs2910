import os
import sys
from pathlib import Path
import csv
import math
import json
from time import sleep,monotonic,strftime
from datetime import datetime
from uuid import uuid4


ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


from common.git import update_repo
from aster import aster_common
from common import threads 


# # # # # # # # # # # # # #  
# #{TEST CONFIGURATIONS}# #
# #   VARIABLES USED    # #
# #   & OTHER STUFF     # #
# # # # # # # # # # # # # #  
global total_replicas_used, spines_encryption_status, max_po_list, emulated_list,updates

# Total number of replicas being used in the test 
total_replicas_used = [6]
# Number of updates each driver program sends
updates = 25000
# Number of trials per test configuration
num_trials = 1
# Spines encryption <disabled = 0, enabled = 1>
spines_encryption_status = [0]
# Maximum number of preorder requests Prime allows to be in flight simultaneously 
# max_po_list = [20, 50, 75, 100, 250,500,750,1000]
# max_po_list = [20]
max_po_list = [250,500,750,1000]
emulated_list = [250,500,750,1000]

# Number of clients the driver program is emulating 
# emulated_list = [20]

# List of all test configurations where each config is stored as a tuple
# Each tuple has the following ordering for test configuration i:    
#   [i][0] = max_po
#   [i][1] = replica_count
#   [i][2] = encryption_value
#   [i][3] = distribution (number of machines the updates are distributed across (i.e. num machines running the driver program)) 
#   [i][4] = number of clients to emulate 
all_test_configs = []

# TOTAL TESTS TO BE PERFORMED
num_of_test_configs = 0

# Name of the test 
test_name = None
# REBOOT ALL REPLICAS -- a crashed process was detected. Wipe the slate clean & restart evertyhing
reboot = False
reboot_msg=''
# Tracks the total number of failures across all tests 
toal_failures = 0
# logging tracking 
most_recent_entry_titles = {}


logs_simplified = {}

'''
    DICTIONARY WHICH HOLDS THE SSH SUBPROCESSES THAT COMMUNICATE WITH ALL THE ASTER REPLICAS
    KEY = machine id, VALUE  = reference to ssh subprocess associated with that machine
'''
sessions = {}
'''
    Stores the results for each replica running a driver program. 
    driver_results[machine_id]['progress'] stores the most up to date progress output from the driver program
    driver_results[machine_id]['results'] stores the results once the driver program concludes 
'''
driver_results={}
'''
    final_results[test_key][trial_num] stores all the results for the current trial (across all driver program result data)
    and averages them out & stores them in the results file once trial_num == num_trials
'''
final_results={}

'''
Generate all possible test configurations using the global variables:

(1) total_replicas_used
    - Prime: Modify def.h and config files, recompile and restart
    - Spines: Modify config files and restart

(2) max_po_list
    - Prime: Modify def.h, recompile and restart

(3) spines_encryption_status
    - Spines: Modify config files and restart
    - Prime: Restart to reestablish connections

(4) distribution
    - No file modifications or restarts required

(5) emulated_list
    - No file modifications or restarts required

The test variables are ordered to minimize restarts (config file changes)
and recompilations (def.h changes) to minimize testing time.
'''
def generate_all_test_configurations():
        #TODO: SET DIST BACK TO 1,replica..... INSTEAD OF 2!!!
        for replica_count in total_replicas_used:
            for max_po in max_po_list:
                for encryption_value in spines_encryption_status:
                    for dist in range(1,replica_count+1):
                        for num_emulated in emulated_list:
                            all_test_configs.append((max_po, replica_count, encryption_value, dist, num_emulated))


'''
    Creates num_to_allocate SSH subprocesses where each 
    connects to its own distinct aster machine. 

    Returns a list of newly allocated machines (SSH subprocesses connected to those aster machines) 
'''
def allocate_machines(replica_count:int, curr_sessions:int, sessions:dict):
    
    # Update the machines_in_use global in aster_common
    aster_common.generate_machine_list(replica_count)
    
    # Start all the newly allocated machines & return the 
    # list of subprocesses associated with these machines 
    return aster_common.start_replicas(sessions)


'''
    Prints the current test information & replica status
'''
def print_status(curr_test: tuple, test_number: int, failure_count: int, trial_num:int,total_trials:int,updates_per_driver,num_clients=0):

    print("\033[2J\033[H", end="", flush=True)
    print('\n')
    print("=" * 48)
    print("              ASTER TESTING STATUS")
    print(f"                 TEST {test_number+1:,} OF {len(all_test_configs):,}")
    print(f"                 Total failures across all tested configs: {toal_failures:,}")
    print("=" * 48)
    print(f"  CURRENT CONFIGURATION (TOTAL FAILURES FOR THIS CONFIG = {failure_count})")
    print("-" * 48)
    print(f"  MAX PO           : {curr_test[0]:,}")
    print(f"  Replicas         : {curr_test[1]}")
    print(f"  Encryption       : {'ENABLED' if curr_test[2] else 'DISABLED'}")
    print(f"  Distribution     : {curr_test[3]}")
    print(f"  Emulated Clients : {curr_test[4]:,}")
    print(f"  Current Trial:   : {trial_num}/{total_trials}")
    print("=" * 48)
    print_replica_statuses(sessions,updates_per_driver,curr_test)
'''
    Prints replica status 
'''
def print_replica_statuses(sessions: dict, updates_per_driver, curr_test):
    global most_recent_entry_titles

    print("Active sessions:", list(sessions.keys()), flush=True)

    results = get_all_replica_statuses(sessions)

    print("Received responses:", list(results.keys()), flush=True)

    for machine_id, response in sorted(results.items()):
        if not response:
            print(f"ASTER {machine_id}: No response")
            continue

        status = json.loads(response)

        result = status["driver_result"]
        if result:
            driver_results[machine_id] = result

        print(f"ASTER {machine_id}: Replica ID: {status['replica_id']} | Aster Machine: {status['machine_id']} | Total Replicas: {status['num_replicas']} | Encryption: {status['encryption']} | MAX PO: {status['max_po']}")
        print(f"  {status['processes']}")
        print(f"  Assigned Driver: {status['assigned_driver']} | Driver Status: {status['driver_status']}")

        _, _, count = status["driver_status"].partition("Total Updates Processed=")
        if count and updates_per_driver:
            completed = int(count.split()[0])
            print(f"  TEST STATUS = {completed:,}/{updates_per_driver:,} ({completed / updates_per_driver:.1%})")
        print()


    
        # logs_simplified = {}
        handle_logs(status,curr_test)

'''
    Parse stdout & stderr logs from the replicas 

    Written to stderr/stdout in packets.c as:
    
    STDERR,***PO_CERT_TOO_BIG,current_bytes=val,attempted_bytes=val,size_limit_bytes=val,ack_bytes=val,
    ack_parts=val,max_ack_parts=val,highest_ack_parts_seen=val,acks_included=val,acks_needed=val 

    STDOUT,***PO_CERT_SUCCESS,PO_CERT_SIZE=val,SIZE_LIMIT_BYTES=val,REMAINING_BYTES=val,max_ack_parts=val,
    highest_ack_parts_seen=val,acks_included=val,acks_needed=val

    logs is constructed as string stdout+stderr where stdout=='' if empty and stderr=='' if empty
'''
def handle_logs(status, curr_test):
    # Extract stdout and stderr from the replica's response
    stdout = status["logs"]["stdout"]
    stderr = status["logs"]["stderr"]

    # Initialize log storage for this test configuration if necessary
    if curr_test not in logs_simplified:
        logs_simplified[curr_test] = {'stdout': '', 'stderr': ''}

    # Append newly received logs
    logs_simplified[curr_test]['stdout'] += stdout
    logs_simplified[curr_test]['stderr'] += stderr

    # Create the raw logs directory if it doesn't exist
    log_dir = Path("results") / test_name / "raw_logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    # Write stdout to file
    if stdout:
        with open(log_dir / "stdout.txt", "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.now()}] CONFIG: {curr_test}\n")
            f.write(stdout)
            f.write("\n")

    # Write stderr to file
    if stderr:
        with open(log_dir / "stderr.txt", "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.now()}] CONFIG: {curr_test}\n")
            f.write(stderr)
            f.write("\n")
    
'''
    Returns the statues of all active replicas in the results dictionary 
    where k,v = machine_id, raw_status_info

    raw_status_info = replica ID, ASTER machine ID, total replicas, 
    encryption setting, MAX PO, whether a driver is assigned, active processes, 
    driver status, and the driver result if available.
'''
def get_all_replica_statuses(sessions):
    global reboot, reboot_msg

    # Retrieve status from all replicas
    results =  send_command_to_replicas(
        sessions, "CURRENT_STATUS", timeout=15,
        allow_missing=True,
    )

    # Go through every machine's out and check if a process has crashed.
    # If so, mark the global reboot flag to true. 
    for machine_id in sorted(results.keys()):
        
        # Get the aster machine's status response 
        response = results[machine_id]

        # Trial fail check 1: empty response or none
        if not response:
            reboot_msg+=f'ASTER {machine_id} did not respond to the status update request\n'
            reboot=True
            continue

        # Get status (its a json now!)
        status = json.loads(response)
        # Get the list of all active processes on this machine 
        active_processes = status["processes"]
        # bool - this machine assigned a driver
        assigned_driver = status["assigned_driver"]

        # bool - is the spines process running on this machine
        spines_running = "[Spines]: Running" in active_processes
        # bool - is the prime process running on this machine 
        prime_running = "[Prime]: Running" in active_processes
        # bool - is the driver process running on this machine 
        driver_running = "[Driver]: Running" in active_processes

        # Trial fail check 2
        process_status =''
        if not spines_running:
            process_status+='(no spines process)'
        if not prime_running:
            process_status+='(no prime process)'
        result = status["driver_result"]           
        if assigned_driver and not driver_running and not result:
            process_status+='(assigned driver but no driver process)'
        if process_status:
            reboot=True
            reboot_msg+=f'Aster {machine_id}: '+ process_status+'\n'

    return results



'''
    Handles a given test config's output 
    test_confgig =(max_po, replica_count,encryption_status,distribution,num_clients_to_Emulate,trial_num,failures)

    results = 
        # [0] "RESULT",
        # [1] Elapsed time (seconds),
        # [2] Send stalls,
        # [3] Expected throughput (updates/sec),
        # [4] Actual throughput (updates/sec),
        # [5] Minimum latency (ms),
        # [6] Maximum latency (ms),
        # [7] Average latency (ms),
        # [8] Start timestamp,
        # [9] End timestamp

'''
def handle_output(test_config,min_test_time,driver_ids,failures,failed:bool):

    # Extract local vars from passed test config
    (max_po, # MAX_PO_IN_FLIGHT (int)
     replica_count, # Total number of replicas being used (int) 
     encryption_status, # Encrypted or unecrypted 
     distribution,
     num_clients_to_Emulate,
     trial_num,
     updates)=test_config

    test_key = (max_po,replica_count,encryption_status,distribution,num_clients_to_Emulate)

    if not failed:

        # key = machine_id, val = dict{....}
        driver_results_by_machine = {}

        # Go through the results, parse each machines output and store it in driver_results_by_machine
        for machine_id in driver_ids:
            result = driver_results[machine_id]
            fields= result.split(",")
            print(f"Trial {trial_num} | ASTER {machine_id} | start={fields[8]} | end={fields[9]}")
            # input("Press enter to continue...")
            elapsed_seconds = float(fields[1])

            # test failed to exceed threshold
            if elapsed_seconds<min_test_time:
                return False, elapsed_seconds

            # store the driver results for each machine
            driver_results_by_machine[machine_id] = {
                'elapsed_time':elapsed_seconds,
                'send_stalls':int(fields[2]),
                'expected_tp':float(fields[3]),
                'actual_tp':float(fields[4]),
                'min_lat':float(fields[5]),
                'max_lat':float(fields[6]),
                'avg_lat':float(fields[7]),
                'start_ts':float(fields[8]),
                'end_ts':float(fields[9])
            }

        # Total number of participating drivers
        total_drivers = len(driver_results_by_machine.keys())

        # Total number of updates = passed updates
        # Store final results
        mean_elapsed_time_secs= 0
        mean_send_stalls = 0
        mean_min_lat = 0
        mean_max_lat = 0
        mean_avg_lat = 0

        latest_driver_endtime = 0
        earliest_driver_start_time = float("inf")

        for machine_id in sorted(driver_results_by_machine.keys()):
            mean_elapsed_time_secs+=    driver_results_by_machine[machine_id]['elapsed_time']
            mean_send_stalls+=          driver_results_by_machine[machine_id]['send_stalls']
            mean_min_lat +=             driver_results_by_machine[machine_id]['min_lat']
            mean_max_lat +=             driver_results_by_machine[machine_id]['max_lat']
            mean_avg_lat +=             driver_results_by_machine[machine_id]['avg_lat']

            start_time = driver_results_by_machine[machine_id]['start_ts']
            end_time = driver_results_by_machine[machine_id]['end_ts']

            earliest_driver_start_time = min(earliest_driver_start_time, start_time)
            latest_driver_endtime = max(latest_driver_endtime, end_time)

        mean_elapsed_time_secs /= total_drivers
        mean_send_stalls /= total_drivers
        mean_min_lat /= total_drivers
        mean_max_lat /= total_drivers
        mean_avg_lat /= total_drivers

        overall_elapsed_time = latest_driver_endtime - earliest_driver_start_time
        overall_tp = updates / overall_elapsed_time

        final_results.setdefault(test_key, {})[trial_num] = {
            "total_updates": updates,
            "overall_elapsed_time": overall_elapsed_time,
            "overall_tp": overall_tp,
            "mean_send_stalls": mean_send_stalls,
            "mean_min_lat": mean_min_lat,
            "mean_max_lat": mean_max_lat,
            "mean_avg_lat": mean_avg_lat,
        }

    trials = final_results.get(test_key, {})

    if trial_num == num_trials:
        successful_trials = len(trials)
        failed_trials = num_trials - successful_trials

        with open(f"results/{test_name}/results.csv", "a", newline="", encoding="utf-8") as file:
            writer = csv.writer(file)

            if successful_trials:
                csv_row = [
                    *test_key,
                    sum(row["total_updates"] for row in trials.values()) / successful_trials,
                    f'{sum(row["overall_elapsed_time"] for row in trials.values()) / successful_trials:.2f}',
                    f'{sum(row["overall_tp"] for row in trials.values()) / successful_trials:.2f}',
                    round(sum(row["mean_send_stalls"] for row in trials.values()) / successful_trials),
                    f'{sum(row["mean_min_lat"] for row in trials.values()) / successful_trials:.2f}',
                    f'{sum(row["mean_max_lat"] for row in trials.values()) / successful_trials:.2f}',
                    f'{sum(row["mean_avg_lat"] for row in trials.values()) / successful_trials:.2f}',
                    successful_trials,
                    failed_trials,
                ]
            else:
                csv_row = [*test_key, *(["N/A"] * 7), successful_trials, failed_trials]

            if file.tell() == 0:
                writer.writerow([
                    "max_po",
                    "replica_count",
                    "encryption_status",
                    "distribution",
                    "emulated_clients_per_driver",
                    "mean_updates_per_trial",
                    "mean_elapsed_seconds",
                    "mean_throughput_updates_per_sec",
                    "mean_send_stalls",
                    "mean_min_latency_ms",
                    "mean_max_latency_ms",
                    "mean_avg_latency_ms",
                    "successful_trials",
                    "failed_trials",
                ])

            writer.writerow(csv_row)

        # mark this config as completed to avoid redundant test configs
        with open("results/completed_configs.txt", "a", encoding="utf-8") as file_computer_readable, \
            open("results/completed_configs_human_readable.txt","a",encoding="utf-8") as file_human_readable:
                # for the program
                file_computer_readable.write(
                    f"{max_po},{replica_count},{encryption_status},"
                    f"{distribution},{num_clients_to_Emulate}\n"
                )
                # for me
                file_human_readable.write(
                    f"FAILURES: {failures} | "
                    f"MAX PO: {max_po} | "
                    f"REPLICAS: {replica_count} | "
                    f"ENCRYPTION: {encryption_status} | "
                    f"DISTRIBUTION: {distribution} | "
                    f"EMULATED CLIENTS: {num_clients_to_Emulate}\n"
                )

    return True,None


# Completed test configs are tracked in completed_configs.txt
def load_completed():
    # all completed trials as a set 
    try:
        with open("results/completed_trials.txt", encoding="utf-8") as file:
            completed_trials = {
                tuple(map(int, line.strip().split(",")))
                for line in file
                if line.strip()
            }
    except FileNotFoundError:
        completed_trials = set()

    # all completed tests configs as a set 
    try:
        with open("results/completed_configs.txt", encoding="utf-8") as file:
            completed_configs = {
                tuple(map(int, line.strip().split(",")))
                for line in file
                if line.strip()
            }
    except FileNotFoundError:
        completed_configs = set()

    return completed_trials,completed_configs


def print_status_and_handle_reboot(
    sessions, current_test, test_number, failures,
    trial_num, total_trials, updates_per_driver,num_clients
):
    global reboot, reboot_msg

    print_status(
        current_test, test_number, failures, trial_num,
        total_trials, updates_per_driver,num_clients
    )

    if not reboot:
        return False


    responses = send_command_to_replicas(
        sessions, "REBOOT", timeout=60
    )

    for response in responses.values():
        if response:
            handle_logs(json.loads(response), current_test)

    # Write reboot msg before wiping it 
    if reboot_msg:
        with open(f"results/{test_name}/failures.txt", "a") as f:
            f.write(f"{current_test}: {reboot_msg}\n")
    # Reset reboot global variables 
    reboot_msg = ""
    reboot = False

    return True


# Runs every test configuration stored in all_test_configs
def run_tests_aster():

    # completed_trials,completed_configs = load_completed()
    # completed_trials,completed_configs = [],[]


    # Minimum amount of time a test needs to take. If the test does not meet
    # or exceed threshold, dynamic_updates is adjusted & the test gets rerun
    # using this updated value until it meets or exceeds the threshold.
    min_test_time = 20 #seconds

    # Holds the test success results, if true ignore msg otherwise
    # store the cause as the msg
    test_sucessful = [False,'Failure_Msg if False']

    global toal_failures
    failures = 0
    # Iterate through all test configurations & execute each one
    for test_number,current_test in enumerate(all_test_configs):
        # Unpack the curr test tuple
        (
            max_po,
            replica_count,
            encryption_status,
            distribution,
            num_clients_to_Emulate
        ) = current_test

        # REMOVE ME
        if num_clients_to_Emulate!= max_po:continue

        # Test config already complete & test config written, skip
        # if current_test in completed_configs:
        #     continue

        # The number of updates get scaled up if the current test configuration fails
        # to meet the time threshold
        dynamic_updates = updates

        # Trial counter for current config
        trial_num = 1

        # Number of failures experienced by this config (reset per config)
        toal_failures +=failures # update total b4 resetting failures
        failures = 0

        # Allocates more aster machines if sessions < replica_count
        if len(sessions)<replica_count:
            allocate_machines(replica_count, len(sessions), sessions)

        while (trial_num<=num_trials):

            # TODO: IMPLEMENT THIS trial ahs already executed, skip it and update trial num
            # if (*current_test, trial_num) in completed_trials:
            #     trial_num += 1
            #     continue
            test_sucessful=[False, 'JUST STARTED'] #RESET
            driver_results.clear() # RESET


            # Setup the test - send the configuration information to each replica, print all replica statuses if successful
            command=f"SETUP_TEST: {max_po} {replica_count} {encryption_status}"
            send_command_to_replicas(sessions,command,timeout=30)

            if print_status_and_handle_reboot(
                sessions, current_test, test_number, failures,
                trial_num, num_trials, dynamic_updates // distribution,num_clients_to_Emulate
            ):
                failures += 1
                test_config = (*current_test, trial_num, dynamic_updates)
                handle_output(test_config, min_test_time, [], failures, True)
                trial_num += 1
                continue

            print("\nREPLICAS ARE CURRENTLY SETTING UP THE TEST ENVIRONMENT....")

            '''
                EXECUTE: Starting at the aster machine number (ascending), distribute the update

            '''
            # Get the machines that will be assigned a driver prog
            driver_ids = sorted(sessions)[:distribution]
            driver_sessions = {machine_id: sessions[machine_id] for machine_id in driver_ids}
            # DRIVER <NUM_UPDATES> <NUM_CLIENTS_TO_EMULATE>
            command=f"DRIVER {dynamic_updates//distribution} {num_clients_to_Emulate}"
            send_command_to_replicas(driver_sessions,command,timeout=5)

            # 2 min timeout
            deadline = monotonic() + 120
            # deadline = monotonic() + 300


            # Print status of all replicas every 2 seconds during the test
            # 2 minute timeout, if exceeded break & repeat test
            while True:
                if print_status_and_handle_reboot(
                    sessions, current_test, test_number, failures,
                    trial_num, num_trials, dynamic_updates // distribution,num_clients_to_Emulate
                ):
                    failures += 1
                    test_sucessful[1] = "REBOOT"
                    break

                if all(machine_id in driver_results for machine_id in driver_ids):
                    test_sucessful[0]=True
                    break
                if monotonic() >=deadline:
                    test_sucessful[1]='TIMEOUT'
                    failures+=1
                    break
                sleep(2)

            test_config =(max_po, replica_count,encryption_status,distribution,num_clients_to_Emulate,trial_num,dynamic_updates)
            # Test successful, handle the output
            if test_sucessful[0]:
                # time threshold met
                success, test_time = handle_output(test_config, min_test_time, driver_ids, failures,False)
                if success:
                    trial_num+=1
                # time threshold not met, discard results & scale up dynamic updates
                else:
                    test_sucessful[0]=False
                    dynamic_updates = math.ceil(
                        dynamic_updates * min_test_time / test_time
                    )
            elif not test_sucessful[0]:
                trial_num += 1
                handle_output(test_config, min_test_time, driver_ids, failures, True)

'''
    Send the command to the participating aster machines in sessions. Create a thread for each machine being sent to for monitoring. Returned 
    value is the dictionary results where k,v =replica id, response. If there is no response then an error
    is raised and the program terminates 
'''
def send_command_to_replicas(sessions:dict,command:str,timeout:float,allow_missing=False):
    # Stores all active threads 
    active_threads=[]

    # where machine_id ==> aster_id && process ==> the ssh subprocess communicating with that machine
    for machine_id, process in sorted(sessions.items()):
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
            process = sessions[machine_id]
            if process.poll() is not None and process.stderr is not None:
                print(f"ASTER {machine_id} STDERR:")
                print(process.stderr.read())
            raise RuntimeError(f"ASTER {machine_id} failed to reply to {command!r}")

    # ret
    return results


#     STDERR,***PO_CERT_TOO_BIG,current_bytes=val,attempted_bytes=val,size_limit_bytes=val,ack_bytes=val,
#     ack_parts=val,max_ack_parts=val,highest_ack_parts_seen=val,acks_included=val,acks_needed=val 

#     STDOUT,***PO_CERT_SUCCESS,PO_CERT_SIZE=val,SIZE_LIMIT_BYTES=val,REMAINING_BYTES=val,max_ack_parts=val,
#     highest_ack_parts_seen=val,acks_included=val,acks_needed=val

#     logs is constructed as string stdout+stderr where stdout=='' if empty and stderr=='' if empty
def write_logs_csv():
    with open(f"results/{test_name}/stdout.log", "w") as out_log, \
        open(f"results/{test_name}/stderr.log", "w") as err_log, \
        open(f"results/{test_name}/stderr_other.txt", "w", encoding="utf-8", errors="replace") as err_other:
            out_writer = csv.writer(out_log)
            err_writer = csv.writer(err_log)
            # test_config:tuple = (max_po, replica_count, encryption_status, distribution, num_clients_to_Emulate)
            for test_config in logs_simplified.keys():
                # writes row header: max_po, replica_count, encrpytion_status ,distribution, num_clients_to_emulate
                # used to distinguish between test configs 
                config_header: list = [
                    f'max_po: {test_config[0]}',
                    f'replica_count: {test_config[1]}',
                    f'encryption_status: {test_config[1]}',
                    f'distribution: {test_config[3]}',
                    f'num_clients_emulate: {test_config[4]}'
                ]

                # Handle stdout first cus its ez
                stdout:str = logs_simplified[test_config]['stdout']
                
                if stdout:

                    # min | max | avg PO_Cert sizes
                    min_cert,max_cert,avg_cert = 32001,0,0
                    # Free bytes remaining, lowest
                    min_remaining = 32001
                    # Highest number of ack parts seen 
                    max_ack_parts_seen = 0
                    # Largest po ack seen 
                    largest_ack_overall=0
                    # Count
                    cert_count = 0

                    ## TODO: ADD FUNCTIONALITY FOR TRACKING # OF VIEW CHANGES 

                    for entry in stdout.splitlines():

                        # Currently ignores all stdout not associated with po_cert
                        if not entry.startswith('***PO_CERT_SUCCESS,'):
                            continue

                        fields = entry.split(',', 1)[1].split(',')
                        '''
                        [
                            'PO_CERT_SIZE=val',           # [0]
                            'SIZE_LIMIT_BYTES=val',       # [1]
                            'REMAINING_BYTES=val',        # [2]
                            'largest_po_ack_bytes=val',   # [3]
                            'max_ack_parts=val',          # [4]
                            'highest_ack_parts_seen=val'  # [5]
                        ]
                        '''
                        cert_size = int(fields[0].split('=')[1])
                        cert_size_limit = int(fields[1].split('=')[1])
                        remaining_bytes = int(fields[2].split('=')[1])
                        largest_po_ack_size = int(fields[3].split('=')[1])
                        max_ack_parts = int(fields[4].split('=')[1])
                        highest_ack_parts_seen = int(fields[5].split('=')[1])

                        # Extend the config header with packet size limit, max ACK parts,
                        # and largest PO_ACK size from the first entry
                        if cert_count == 0:
                            config_header.extend([
                                f'pkt_size_limit: {cert_size_limit}',
                                f'max_ack_parts: {max_ack_parts}'
                            ])
                            # Write config header, this identifies the curr config associated with the subsequent rows
                            out_writer.writerow(config_header)
                            # Write column headers for this config
                            # out_writer.writerow([
                            #     'PO_CERT_SIZE',
                            #     'FREE_BYTES_REMAINING',
                            #     'HIGHEST_ACK_PARTS_SEEN'
                            # ])

                        # # Write this entry
                        # out_writer.writerow([
                        #     cert_size,
                        #     remaining_bytes,
                        #     highest_ack_parts_seen
                        # ])

                        # Final overall row tracking
                        min_cert = min(min_cert, cert_size)
                        max_cert = max(max_cert, cert_size)
                        min_remaining = min(min_remaining, remaining_bytes)
                        max_ack_parts_seen = max(max_ack_parts_seen, highest_ack_parts_seen)
                        largest_ack_overall = max(largest_ack_overall, largest_po_ack_size)
                        avg_cert += cert_size # Avg cert size 
                        cert_count += 1 # Total number of PO_CERTS 
                    
                    # Get the average
                    avg_cert /= cert_count
                    # write the 'overall' row
                    out_writer.writerow([
                        'MIN_CERT_SIZE',
                        'MAX_CERT_SIZE',
                        'AVG_CERT_SIZE',
                        'MIN_BYTES_REMAINING',
                        'MAX_ACK_PARTS_SEEN',
                        'LARGEST_PO_ACK_BYTES',
                        'TOTAL_CERTS'
                    ])
                    out_writer.writerow([
                        min_cert,
                        max_cert,
                        round(avg_cert, 2),
                        min_remaining,
                        max_ack_parts_seen,
                        largest_ack_overall,
                        cert_count
                    ])

                # Handle stderr
                stderr:str = logs_simplified[test_config]['stderr']
                if stderr:
                    # used to distinguish between 
                    config_header: list = [
                        f'max_po: {test_config[0]}',
                        f'replica_count: {test_config[1]}',
                        f'encryption_status: {test_config[2]}',
                        f'distribution: {test_config[3]}',
                        f'num_clients_emulate: {test_config[4]}'
                    ]

                    po_cert_err_count = 0
                    max_exceeded,avg_exceeded = 0,0
                    largest_po_ack_fail = 0
                    highest_ack_parts_seen = 0
                    
                    for line in stderr.splitlines():
                        # PO CERT TOO BIG failure
                        # ***PO_CERT_TOO_BIG,current_bytes=12000,attempted_bytes=34000,size_limit_bytes=32000,
                        # ack_bytes=22000,ack_parts=64,max_ack_parts=64,highest_ack_parts_seen=64,acks_included=2,acks_needed=4
                        if '***PO_CERT_TOO_BIG' in line:
                            fields = line.split('***PO_CERT_TOO_BIG,')[1].split(',')

                            values = [int(field.split('=')[1]) for field in fields]

                            # Write headers 
                            if po_cert_err_count == 0:
                                config_header.extend([
                                    f'size_limit_bytes: {values[2]}',
                                    f'max_ack_parts: {values[5]}'
                                ])
                                err_writer.writerow(config_header)
                                err_writer.writerow([
                                    'CURRENT_BYTES',
                                    'ATTEMPTED_BYTES',
                                    'AMOUNT_EXCEEDED',
                                    'FAILED_PO_ACK_BYTES',
                                    'FAILED_PO_ACK_ACK_PARTS',
                                    'HIGHEST_ACK_PARTS_SEEN',
                                    'ACKS_INCLUDED',
                                    'ACKS_NEEDED'
                                ])

                            amount_exceeded = values[1] - values[2]
                            err_writer.writerow([
                                values[0],         # CURRENT_BYTES
                                values[1],         # ATTEMPTED_BYTES
                                amount_exceeded,   # AMOUNT_EXCEEDED
                                values[3],         # FAILED_PO_ACK_BYTES
                                values[4],         # FAILED_PO_ACK_ACK_PARTS
                                values[6],         # HIGHEST_ACK_PARTS_SEEN
                                values[7],         # ACKS_INCLUDED
                                values[8]          # ACKS_NEEDED
                            ])

                            max_exceeded = max(max_exceeded, amount_exceeded)
                            avg_exceeded += amount_exceeded
                            largest_po_ack_fail = max(largest_po_ack_fail, values[3])
                            highest_ack_parts_seen = max(highest_ack_parts_seen,values[6])

                            po_cert_err_count += 1
                    
                        else:
                            if line.strip():
                                err_other.write(f"\nCONFIG: {', '.join(config_header)}\n")
                                err_other.write(line + '\n')

                    if po_cert_err_count > 0:
                        avg_exceeded /= po_cert_err_count

                        err_writer.writerow([
                            'OVERALL',
                            po_cert_err_count,
                            max_exceeded,
                            round(avg_exceeded, 2),
                            largest_po_ack_fail,
                            highest_ack_parts_seen
                        ])

# Set up the testing environment
def setup():

    # Clear terminal for readability
    print("\033[H\033[J", end="", flush=True)
    print("Setting things up...\n")

    # Directory name of the test this script instance is running  
    global test_name
    # Name the test directory: test_month-day-year_hour-minute-second the test was run 
    test_name = datetime.now().strftime("test_%m-%d-%y_%H-%M-%S")
    # results/test_name
    test_dir = Path("results") / test_name
    # Create the directory at the path stored in test_dir
    test_dir.mkdir(parents=True)

    # Update the local repo 
    update_repo()

    # Generate all the test configurations (which gets stored in all_test_configs global)
    generate_all_test_configurations()


def main():

    # Set up the testing environment
    setup()

    # Run all test configurations using the Aster machines
    run_tests_aster()

    # Write log results 
    write_logs_csv() # this is stupid if the test fails/program crashes the results are lost 


if __name__ == "__main__":
    # Run the test script
    try:
        main()
    # Issue disconnect msg to each participating aster replica (they will kill all active processes spawned by this script)
    finally:
        for process in sessions.values():
            process.stdin.write("disconnect\n")
            process.stdin.flush()



# benchmark.py
# last updated: 7/16/2026
# Author: Nelson Nguyen


from governors import get_current_governor, restore_governor, set_governor
from logger import Logger
from workloads import run_workload


def run(governor, workload, duration):

    original = get_current_governor()
    logger = Logger()

    # Testing section
    print(f"Original governor: {original}")
    print(f"Switching to: {governor}")
    print(f"Running workload: {workload}")

    try:
        # Change CPU governor
        set_governor(governor)

        logger.start_logging("results.csv", governor, workload)

        run_workload(workload, duration)

        logger.stop_logging()

    finally:
        restore_governor(original)

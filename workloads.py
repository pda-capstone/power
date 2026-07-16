import subprocess
import time

import serial


def idle(duration: int):
    time.sleep(duration)


def display_active(duration):
    subprocess.run(["wlr-randr", "--output", "DSI-1", "--on"])

    time.sleep(duration)


def peripheral(duration):
    ser = serial.Serial("dev/ttyUSB0", 115200)

    start = time.time()

    while time.time() - start < duration:
        ser.write(b"PING\n")

        response = ser.readline()

        print(response)

        time.sleep(0.1)

    ser.close()


def run_workload(workload, duration):
    if workload == "idle":
        idle(duration)

    elif workload == "display":
        display_active(duration)

    elif workload == "peripheral":
        peripheral(duration)

    else:
        raise ValueError(f"Unknown workload: {workload}")

## cpulogging.py
# Author: Nelson Nguyen
# Date: 08/18/2026

import csv
import time

import psutil


def get_current_governor():
    """Reads the active CPU scaling governor directly from the system."""
    try:
        with open("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor", "r") as f:
            return f.read().strip()
    except Exception:
        return "Unknown"


def get_cpu_frequency():
    freq = psutil.cpu_freq()

    if freq:
        return freq.current

    return 0


def get_cpu_usage():
    return psutil.cpu_percent(interval=0.1)


def get_temperature():
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            return int(f.read()) / 1000
    except Exception:
        return 0


def monitor(duration):
    print(f"Starting System Monitor for {duration} seconds...\n")

    with open("results.csv", "w", newline="") as file:

        writer = csv.writer(file)

        writer.writerow(
            [
                "timestamp",
                "governor",
                "cpu_frequency_mhz",
                "cpu_usage_percent",
                "temperature_c",
            ]
        )

        start_time = time.time()

        try:
            while time.time() - start_time < duration:

                timestamp = time.time()
                governor = get_current_governor()
                cpu_freq = get_cpu_frequency()
                cpu_usage = get_cpu_usage()
                temperature = get_temperature()

                # Print to console
                print("--------------------------------")
                print(f"Governor      : {governor}")
                print(f"CPU Frequency : {cpu_freq:.2f} MHz")
                print(f"CPU Usage     : {cpu_usage:.2f}%")
                print(f"Temperature   : {temperature:.2f} °C")

                # Save to CSV
                writer.writerow(
                    [
                        timestamp,
                        governor,
                        f"{cpu_freq:.2f}",
                        f"{cpu_usage:.2f}",
                        f"{temperature:.2f}",
                    ]
                )

                file.flush()

                time.sleep(1)

        except KeyboardInterrupt:
            print("\nMonitoring stopped manually.")

    print("\nMonitoring complete.")
    print("Results saved to results.csv")


if __name__ == "__main__":
    monitor(30)

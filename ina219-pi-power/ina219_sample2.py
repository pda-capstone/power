import argparse
import csv
import sys
import time
from pathlib import Path

from smbus2 import SMBus

DEFAULT_ADDR = 0x40

REG_CONFIG = 0x00
REG_SHUNT = 0x01
REG_BUS = 0x02
REG_POWER = 0x03
REG_CURRENT = 0x04
REG_CAL = 0x05


# INA219 configuration:
#
# Bus voltage: 32V
# PGA: ±320mV
# ADC: 12-bit
# Mode: continuous shunt + bus

CONFIG = (
    0x2000  # BRNG 32V
    | 0x1800  # PGA /8
    | 0x0180  # BADC 12-bit
    | 0x0018  # SADC 12-bit
    | 0x0007  # continuous mode
)


def signed16(value):
    """Convert unsigned 16-bit to signed."""
    if value > 32767:
        return value - 65536
    return value


def read_register(bus, address, register):
    data = bus.read_i2c_block_data(address, register, 2)
    return (data[0] << 8) | data[1]


def write_register(bus, address, register, value):
    bus.write_i2c_block_data(address, register, [(value >> 8) & 0xFF, value & 0xFF])


def find_i2c_bus():
    """
    Find available I2C device.
    Raspberry Pi usually uses i2c-1.
    """

    possible = ["/dev/i2c-1", "/dev/i2c-0", "/dev/i2c-10"]

    for dev in possible:
        if Path(dev).exists():
            return int(dev.split("-")[1])

    return None


def main():

    parser = argparse.ArgumentParser(
        description="INA219 Raspberry Pi 5 postmarketOS sampler"
    )

    parser.add_argument("--bus", type=int, default=None, help="I2C bus number")

    parser.add_argument(
        "--addr", type=lambda x: int(x, 0), default=DEFAULT_ADDR, help="INA219 address"
    )

    parser.add_argument("--shunt", type=float, default=0.1, help="Shunt resistor value")

    parser.add_argument(
        "--max-amps", type=float, default=3.2, help="Maximum expected current"
    )

    parser.add_argument("--seconds", type=float, default=30, help="Capture time")

    parser.add_argument("--out", default="ina219_log.csv", help="CSV filename")

    parser.add_argument("--fast", action="store_true", help="Skip shunt/power reads")

    args = parser.parse_args()

    bus_number = args.bus

    if bus_number is None:
        bus_number = find_i2c_bus()

    if bus_number is None:
        sys.exit("No I2C bus found. Check i2c-dev module.")

    print(f"Using I2C bus {bus_number}, " f"INA219 address 0x{args.addr:x}")

    #
    # Calculate calibration
    #

    if args.max_amps * args.shunt > 0.320:

        print("WARNING: Shunt voltage exceeds INA219 range", file=sys.stderr)

    current_lsb = args.max_amps / 32768

    calibration = int(0.04096 / (current_lsb * args.shunt))

    calibration &= 0xFFFE

    if calibration == 0:

        sys.exit("Invalid calibration")

    current_lsb = 0.04096 / (calibration * args.shunt)

    power_lsb = current_lsb * 20

    try:

        bus = SMBus(bus_number)

    except PermissionError:

        sys.exit("Permission denied. Run with sudo.")

    with bus:

        #
        # Configure INA219
        #

        write_register(bus, args.addr, REG_CONFIG, CONFIG)

        write_register(bus, args.addr, REG_CAL, calibration)

        time.sleep(0.01)

        csv_file = open(args.out, "w", newline="")

        writer = csv.writer(csv_file)

        if args.fast:

            writer.writerow(["time", "bus_voltage", "current"])

        else:

            writer.writerow(["time", "bus_voltage", "shunt_mv", "current", "power"])

        print(f"Calibration: {calibration}")

        print("Starting capture...")

        start = time.perf_counter()

        samples = 0

        vmin = 99
        vmax = 0

        imin = 999
        imax = -999

        try:

            while True:

                now = time.perf_counter() - start

                if now >= args.seconds:
                    break

                #
                # Bus voltage
                #

                bus_raw = read_register(bus, args.addr, REG_BUS)

                voltage = (bus_raw >> 3) * 0.004

                #
                # Current
                #

                current_raw = read_register(bus, args.addr, REG_CURRENT)

                amps = signed16(current_raw) * current_lsb

                if args.fast:

                    row = [f"{now:.6f}", f"{voltage:.4f}", f"{amps:.5f}"]

                else:

                    shunt_raw = read_register(bus, args.addr, REG_SHUNT)

                    shunt_voltage = signed16(shunt_raw) * 0.00001

                    power_raw = read_register(bus, args.addr, REG_POWER)

                    watts = power_raw * power_lsb

                    row = [
                        f"{now:.6f}",
                        f"{voltage:.4f}",
                        f"{shunt_voltage*1000:.3f}",
                        f"{amps:.5f}",
                        f"{watts:.4f}",
                    ]

                writer.writerow(row)

                print(f"{now:7.3f}s " f"{voltage:6.3f}V " f"{amps:7.3f}A")

                samples += 1

                vmin = min(vmin, voltage)

                vmax = max(vmax, voltage)

                imin = min(imin, amps)

                imax = max(imax, amps)

        except KeyboardInterrupt:

            print("\nStopped")

        csv_file.close()

    elapsed = time.perf_counter() - start

    print("\nFinished")
    print(f"Samples: {samples}")

    print(f"Rate: {samples/elapsed:.1f} Hz")

    print(f"Voltage range: " f"{vmin:.3f}-{vmax:.3f}V")

    print(f"Current range: " f"{imin:.3f}-{imax:.3f}A")


if __name__ == "__main__":
    main()

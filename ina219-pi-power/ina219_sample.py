#!/usr/bin/env python3
"""INA219 fast sampler for tracking supply-rail current/voltage dips.

Direct register access, no vendor library. Configured for 12-bit,
single-sample conversions (532 us per ADC) so dips are not averaged away.

Register map (INA219 datasheet, SBOS448):
  0x00 config   0x01 shunt V (10 uV/LSB, signed)
  0x02 bus V    (LSB=4 mV, value in bits 15:3; bit1=CNVR, bit0=OVF)
  0x03 power    (LSB = 20 * current_LSB)
  0x04 current  (signed, LSB set by calibration)
  0x05 calibration (bit 0 reserved, must be 0)

Calibration: cal = trunc(0.04096 / (current_LSB * R_shunt))
"""

import argparse
import csv
import sys
import time

from smbus2 import SMBus

ADDR = 0x40
REG_CONFIG, REG_SHUNT, REG_BUS, REG_POWER, REG_CURRENT, REG_CAL = range(6)

# BRNG=32V | PGA=/8 (+-320mV) | BADC=12bit/1sample | SADC=12bit/1sample
# | MODE=shunt+bus continuous  -> 0x399F
CONFIG = 0x2000 | 0x1800 | 0x0180 | 0x0018 | 0x0007


def s16(v: int) -> int:
    return v - 65536 if v > 32767 else v


def rd(bus: SMBus, reg: int) -> int:
    d = bus.read_i2c_block_data(ADDR, reg, 2)
    return (d[0] << 8) | d[1]


def wr(bus: SMBus, reg: int, val: int) -> None:
    bus.write_i2c_block_data(ADDR, reg, [(val >> 8) & 0xFF, val & 0xFF])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--shunt", type=float, default=0.1,
                   help="shunt resistance in ohms (default 0.1, stock board)")
    p.add_argument("--max-amps", type=float, default=3.2,
                   help="full-scale current (default 3.2)")
    p.add_argument("--seconds", type=float, default=30,
                   help="capture duration (default 30)")
    p.add_argument("--out", default="ina219_log.csv", help="output CSV")
    p.add_argument("--bus-num", type=int, default=1, help="I2C bus (default 1)")
    p.add_argument("--addr", type=lambda x: int(x, 0), default=ADDR,
                   help="I2C address (default 0x40)")
    p.add_argument("--fast", action="store_true",
                   help="read only bus V + current (skip shunt/power regs) "
                        "for higher sample rate")
    a = p.parse_args()

    global ADDR
    ADDR = a.addr

    # Full-scale sanity: PGA /8 limits shunt voltage to +-320 mV.
    if a.max_amps * a.shunt > 0.320:
        print(f"WARNING: {a.max_amps} A * {a.shunt} ohm = "
              f"{a.max_amps * a.shunt:.3f} V exceeds the +-0.320 V shunt "
              f"range; readings will clip at "
              f"{0.320 / a.shunt:.2f} A", file=sys.stderr)

    current_lsb = a.max_amps / 32768.0
    cal = int(0.04096 / (current_lsb * a.shunt)) & 0xFFFE  # bit 0 reserved
    if cal == 0 or cal > 0xFFFE:
        sys.exit(f"calibration value {cal} out of range; "
                 "check --shunt/--max-amps")
    current_lsb = 0.04096 / (cal * a.shunt)  # recompute from written cal
    power_lsb = 20 * current_lsb

    with SMBus(a.bus_num) as bus, open(a.out, "w", newline="") as f:
        wr(bus, REG_CONFIG, CONFIG)
        wr(bus, REG_CAL, cal)
        time.sleep(0.01)

        w = csv.writer(f)
        if a.fast:
            w.writerow(["t_s", "bus_v", "amps"])
        else:
            w.writerow(["t_s", "bus_v", "shunt_mv", "amps", "watts"])

        print(f"cal={cal}  current_lsb={current_lsb * 1e6:.1f} uA/bit  "
              f"logging to {a.out}", file=sys.stderr)

        t0 = time.perf_counter()
        n = 0
        vmin, vmax, imin, imax = 99.0, 0.0, 999.0, 0.0
        try:
            while True:
                t = time.perf_counter() - t0
                if t >= a.seconds:
                    break
                busv = (rd(bus, REG_BUS) >> 3) * 0.004
                amps = s16(rd(bus, REG_CURRENT)) * current_lsb
                if a.fast:
                    w.writerow([f"{t:.6f}", f"{busv:.4f}", f"{amps:.5f}"])
                else:
                    shunt = s16(rd(bus, REG_SHUNT)) * 1e-5
                    watts = rd(bus, REG_POWER) * power_lsb
                    w.writerow([f"{t:.6f}", f"{busv:.4f}",
                                f"{shunt * 1000:.3f}",
                                f"{amps:.5f}", f"{watts:.4f}"])
                n += 1
                vmin, vmax = min(vmin, busv), max(vmax, busv)
                imin, imax = min(imin, amps), max(imax, amps)
        except KeyboardInterrupt:
            pass

        el = time.perf_counter() - t0
        print(f"{n} samples in {el:.2f} s ({n / el:.0f} Hz)", file=sys.stderr)
        print(f"bus V  min {vmin:.3f}  max {vmax:.3f}", file=sys.stderr)
        print(f"amps   min {imin:.3f}  max {imax:.3f}", file=sys.stderr)


if __name__ == "__main__":
    main()

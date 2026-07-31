# Pi 5 Power Monitoring: INA219 Between Two Adafruit P4090 Breakouts

Inline current/voltage logger for a Raspberry Pi 5's USB-C supply, built from
an Adafruit INA219 breakout (PID 904) and two Adafruit USB-C downstream
breakouts (PID 4090). Intended for characterizing current dips / low spots,
not microsecond transients.

## Known limits of this rig

- Stock 0.1 ohm shunt: 0.3 V drop and 0.9 W dissipation at 3 A. The Pi sees
  ~4.7 V under load. Pi undervoltage warning threshold is ~4.63 V, so heavy
  load will sit close to the warning line. Fine for low-spot hunting; not a
  calibrated full-load setup.
- PGA is set to /8 (+-320 mV shunt range) = +-3.2 A max with the stock shunt.
  Pi 5 peaks can exceed this; readings clip at 3.2 A.
- INA219 conversion time at these settings is 532 us per ADC (shunt + bus
  pipelined), so new data arrives at ~940 Hz max. Python I2C overhead lands
  you at roughly 250-600 Hz in practice. Sub-millisecond transients are
  invisible.
- If you swap the shunt for 0.01 ohm, run with `--shunt 0.01 --max-amps 8`.

## IMPORTANT: the P4090 is not a passive feedthrough

Each P4090 has two 5.1k pulldown resistors on CC1/CC2 (it is a *downstream*
breakout that advertises itself as a 5V/1.5A sink). Jumpering CC straight
through two of these boards puts four extra Rd pulldowns on the CC line in
parallel with the Pi's own Rd. That is out-of-spec termination and will break
or corrupt USB-PD negotiation. Pick one of the two options below.

### Option A: proper PD path (requires desoldering)

Remove the two 5.1k resistors from **both** P4090 boards (four resistors
total), then jumper CC straight through. The Pi's internal Rd is then the only
sink termination and PD negotiation (including 5 V / 5 A) works normally.

Use a **non-e-marked** (plain USB 2.0) cable between the output breakout and
the Pi. An e-marker chip in that cable would add its own Ra load on the CC
line outside the segment the source expects.

### Option B: no desoldering, no CC passthrough

Leave both boards stock. Do **not** wire CC between the boards. The input
board's onboard 5.1k resistors tell the PSU to enable VBUS (advertised
5 V / 1.5 A). The Pi never sees a PD source, boots in default-current mode,
and limits its USB ports to 600 mA.

On the Pi under test, force high-current mode by adding to
`/boot/firmware/config.txt`:

```
usb_max_current_enable=1
```

Caveats: the PSU is only *advertised* 1.5 A. Most supplies (including the
official 27 W unit) do not enforce the advertisement and will source whatever
is drawn up to their hardware limit, but a strictly compliant source could
current-limit. Verify your supply behaves before trusting load data.

## Power-path wiring

```
PSU cable -> [P4090 #1] ----------- [INA219] ----------- [P4090 #2] -> cable -> Pi 5

P4090 #1  V   ------------------->  VIN+
                                    VIN-  ------------->  V   P4090 #2
P4090 #1  G   ------------------------------------------> G   P4090 #2
                                    GND (logic) --------- (same GND net)

Option A only:
P4090 #1  CC1 ------------------------------------------> CC1 P4090 #2
P4090 #1  CC2 ------------------------------------------> CC2 P4090 #2
```

D+/D- can be left disconnected (no data needed) or jumpered through if you
want the port to also carry USB data.

Keep the V and G runs short and thick (18-20 AWG or doubled-up jumpers).
Tens of milliohms of wiring is another 100+ mV of droop at 3 A.

## Logic wiring (INA219 to the logging Pi)

Log from a **second** Pi (or a Pico) if at all possible. If the measured Pi
also does the logging, any brownout hits the logger at the exact moment of
interest and you get gaps in the data.

```
INA219 VCC -> 3V3   (pin 1)
INA219 GND -> GND   (pin 6)
INA219 SCL -> GPIO3 (pin 5)
INA219 SDA -> GPIO2 (pin 3)
```

INA219 GND is common with the measured power path GND (required for the
measurement; it happens automatically via the wiring above, just do not
deliberately isolate the grounds). Default I2C address is 0x40 with no
address jumpers bridged.

## Logger Pi setup

```bash
sudo raspi-config nonint do_i2c 0
sudo sed -i 's/^dtparam=i2c_arm=on.*/dtparam=i2c_arm=on,i2c_arm_baudrate=400000/' /boot/firmware/config.txt
sudo reboot
```

After reboot:

```bash
sudo apt update
sudo apt install -y i2c-tools python3-smbus2
i2cdetect -y 1
```

Expect `40` in the grid. If `python3-smbus2` is unavailable on your image:

```bash
python3 -m venv ~/ina219-venv
~/ina219-venv/bin/pip install smbus2
```

and run the script with `~/ina219-venv/bin/python3`.

## Usage

```bash
chmod +x ina219_sample.py

# Stock 0.1 ohm shunt, 60 s capture
./ina219_sample.py --seconds 60 --out idle.csv

# Higher sample rate (bus V + current only)
./ina219_sample.py --fast --seconds 60 --out idle_fast.csv

# After swapping in a 0.01 ohm shunt
./ina219_sample.py --shunt 0.01 --max-amps 8 --seconds 60 --out load.csv
```

CSV columns: `t_s, bus_v, shunt_mv, amps, watts` (or `t_s, bus_v, amps` with
`--fast`). Ctrl-C stops early and still writes the summary.

## Interpreting dips

- `bus_v` is the Pi-side rail. The firmware undervoltage warning fires around
  4.63 V. Sustained readings below that = the stock shunt drop is eating your
  margin; consider the 0.01 ohm swap.
- On the measured Pi, correlate timestamps against:

  ```bash
  vcgencmd get_throttled
  ```

  Bit 0 = undervoltage now, bit 16 = undervoltage has occurred since boot.
  Dips that never set these bits are riding along harmlessly.
- Remember the clip ceiling: a flat line at ~3.2 A is saturation, not a
  plateau.

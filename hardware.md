# Hardware

A bill of materials and wiring for the year-long room logger. Prices are
rough 2026 figures and vary by region; substitute freely — nothing here is
exotic.

## Core

| Part | Suggested | Why | ~Cost |
|---|---|---|---|
| Single-board computer | **Raspberry Pi 5, 4 GB** | Feature extraction is ~10 small FFTs/s — trivial for the Pi 5. 4 GB is ample; the daemon holds one block plus a day of features (~30 MB). | €60 |
| Cooling | Active cooler / case with fan | 24/7 operation; keep it well below throttling. | €10 |
| Storage (data) | **USB 3 SSD, 256 GB** | Continuous logging kills SD cards. Features + light for a year are only a few GB, but the transient hourly WAV (~2.7 GB) lands here too. | €30 |
| Storage (OS) | 32 GB A2 microSD | OS only; keep it read-mostly. | €8 |
| Power | 5 V/5 A official USB-C PSU | The Pi 5 wants a stiff supply, especially with a bus-powered interface. | €15 |
| Power resilience (optional) | UPS HAT (e.g. PiSugar / X1200) | Rides out brief outages so a write isn't corrupted mid-block. | €30 |

## Ambisonic audio

Pick **one** of these two paths.

### A. Soundfield mic + audio interface (recommended for a year)

| Part | Notes |
|---|---|
| **Soundfield / tetrahedral mic** | Your existing mic. Outputs **A-format** (4 capsules); you will convert to B-format on the Pi with the maker's matrix. Examples: Sennheiser Ambeo, Rode NT-SF1, Core Sound TetraMic, original SoundField. |
| **4-input USB audio interface with phantom power** | Must be **class-compliant** (works on Linux/ALSA with no driver) and record **4 channels at 48 kHz/24-bit**. Focusrite Scarlett 18i, MOTU M-series (4-in), Behringer UMC404HD, Zoom U-44/F-series. Confirm it exposes all four capsule channels simultaneously. |

This path is calibrated, rugged, mains-powered, and designed to sit still for
months — the right choice for the continuous instrument.

### B. Self-contained AmbiX recorder as USB interface

A Zoom H3-VR (or similar) can present itself as a 4-channel USB audio
interface, giving native AmbiX out with no A→B step. Simpler, but check it can
run indefinitely on USB power without sleeping, and that it exposes the
raw B-format (not a decoded stereo mix) over USB.

> **Verify the encoding before trusting a year of it.** Record a minute, run
> `ambiscape probe`, and confirm the **Z (elevation) channel carries real
> energy**. Some devices claim ambisonics but record silence on Z, which
> destroys every elevation and diffuseness measurement.

## Light sensor (I2C)

Pick **one**; the logger auto-detects. All are tiny breakout boards wired to
the Pi's I2C pins.

| Sensor | Gives | Range | Note |
|---|---|---|---|
| **AS7341** (recommended) | 11-channel spectrum → brightness **+ colour** + **flicker** flag | good indoors | Colour balance reveals daylight vs warm LED vs fluorescent; the flicker flag catches mains-driven lighting — a nice light analogue of the audio mains-hum keynote. |
| **TSL2591** | lux | 0.0001–88,000 lux | Enormous dynamic range: moonlight to direct sun. Brightness only. |
| **BH1750** | lux | 1–65,535 lux | Cheapest, simplest fallback. |

### Wiring (all three use the same four pins)

| Sensor pin | Pi 5 pin | Pi function |
|---|---|---|
| VIN / VCC | pin 1 | 3.3 V |
| GND | pin 6 | GND |
| SDA | pin 3 | GPIO 2 / SDA1 |
| SCL | pin 5 | GPIO 3 / SCL1 |

Enable I2C (`sudo raspi-config nonint do_i2c 0`, done by the installer) and
confirm the sensor appears: `i2cdetect -y 1` should show its address (e.g.
`0x39` for AS7341/TSL2591, `0x23` for BH1750). Mount the sensor where it sees
the room's ambient light, not pointed at a single lamp or the window glare.

## Optional: vision tier

If you add the visual layer (see the README):

| Part | Use |
|---|---|
| Raspberry Pi Camera Module 3 (wide) or a USB fisheye camera | Always-on per-frame visual features (brightness, colour, motion proxy). |
| 360 camera (GoPro / Insta360) | **Not** for continuous use — reserve for short high-quality spatial excerpts for ambiviz. |

## Placement

- Put the microphone where a person would be, at listener ear height
  (~1.2–1.3 m), away from walls and the interface's own fan.
- Put the light sensor near the mic, facing into the room.
- Keep the Pi and interface on a non-resonant surface; a running fan or a
  buzzing PSU couples into a sensitive ambisonic mic.
- Note the mic's front (X+) bearing and a compass heading so mic-relative
  azimuths can later be turned into room bearings.

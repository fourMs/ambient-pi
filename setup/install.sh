#!/usr/bin/env bash
# ambient-pi installer for Raspberry Pi OS (Bookworm, 64-bit).
# Idempotent-ish: safe to re-run. Run as a sudo-capable user.
set -euo pipefail

ROOT="${ROOT:-/data/room}"           # where features/light are written (an SSD!)
PREFIX="${PREFIX:-/opt/ambient}"     # install location
USER_NAME="${USER_NAME:-ambient}"

echo "==> ambient-pi install: data root=$ROOT, prefix=$PREFIX, user=$USER_NAME"

# 1. system packages: audio (PortAudio), I2C, camera, build basics
sudo apt-get update
sudo apt-get install -y python3-venv python3-dev libportaudio2 portaudio19-dev \
    i2c-tools libatlas-base-dev git python3-picamera2 python3-opencv

# 2. enable I2C for the light sensor (no-op if already on)
sudo raspi-config nonint do_i2c 0 || true

# 3. dedicated unprivileged user in the audio + i2c groups
if ! id "$USER_NAME" &>/dev/null; then
    sudo useradd -r -s /usr/sbin/nologin "$USER_NAME"
fi
sudo usermod -aG audio,i2c,plugdev "$USER_NAME"

# 4. data + install dirs on the SSD
sudo mkdir -p "$ROOT" "$PREFIX"
sudo chown -R "$USER_NAME":"$USER_NAME" "$ROOT" "$PREFIX"

# 5. clone this repo alongside the venv (skip if running from it)
if [ ! -d "$PREFIX/ambient-pi" ]; then
    sudo -u "$USER_NAME" git clone https://github.com/fourMs/ambient-pi "$PREFIX/ambient-pi" || \
        echo "  (clone manually into $PREFIX/ambient-pi)"
fi

# 6. python venv with ambiscape[capture] + light-sensor libs.
#    --system-site-packages so the apt-installed picamera2/opencv are visible.
sudo -u "$USER_NAME" python3 -m venv --system-site-packages "$PREFIX/venv"
sudo -u "$USER_NAME" "$PREFIX/venv/bin/pip" install --upgrade pip
sudo -u "$USER_NAME" "$PREFIX/venv/bin/pip" install "ambiscape[capture]" \
    adafruit-blinka adafruit-circuitpython-as7341 \
    adafruit-circuitpython-tsl2591 adafruit-circuitpython-bh1750

# 7. NTP (chrony) so the year-long clock is true
sudo apt-get install -y chrony
sudo systemctl enable --now chrony

# 8. camera group + install and enable the services
sudo usermod -aG video "$USER_NAME"
sudo cp "$PREFIX/ambient-pi/systemd/ambient-capture.service" /etc/systemd/system/
sudo cp "$PREFIX/ambient-pi/systemd/ambient-light.service" /etc/systemd/system/
sudo cp "$PREFIX/ambient-pi/systemd/ambient-vision.service" /etc/systemd/system/
sudo systemctl daemon-reload

cat <<EOF

==> Installed. Next steps:
  1. Find your audio interface:   $PREFIX/venv/bin/ambiscape capture --list-devices
  2. Edit /etc/systemd/system/ambient-capture.service (set DEVICE, ROOT).
  3. Check the light sensor:      i2cdetect -y 1
  4. (camera) test it:           libcamera-hello -t 2000   # or: rpicam-hello
  5. Start:  sudo systemctl enable --now ambient-capture ambient-light ambient-vision
  6. Watch:  journalctl -u ambient-capture -f
              tail -f $ROOT/capture.log
EOF

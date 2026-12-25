#!/bin/bash
# Block P sign: take away every microphone input and leave playback alone. deploy.py runs this on each
# deploy. Safe to run again: it changes nothing, and doesn't interrupt sound, if it's already in place.
# Exits 1 if an audio input is still there at the end.
here="$(cd "$(dirname "$0")" && pwd)"
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
changed=0

put() {   # file, destination
  cmp -s "$1" "$2" && return
  sudo install -D -m 644 "$1" "$2" && changed=1 || echo "Couldn't install $2"
}
inputs() { find /dev/snd -name 'pcmC*D*c' 2>/dev/null; find /dev -maxdepth 1 \( -name 'dsp*' -o -name 'adsp*' -o -name 'audio*' \) 2>/dev/null; }

put "$here/72-blockp-no-microphone.rules" /etc/udev/rules.d/72-blockp-no-microphone.rules
put "$here/90-blockp-no-microphone.conf" /etc/wireplumber/wireplumber.conf.d/90-blockp-no-microphone.conf
put "$here/blockp-no-microphone.json" /etc/chromium/policies/managed/blockp-no-microphone.json

if [ $changed = 1 ] || [ -n "$(inputs)" ]; then
  sudo udevadm control --reload
  # Only the inputs are re-checked, so playback devices aren't disturbed
  sudo udevadm trigger --action=add --subsystem-match=sound --sysname-match='pcmC*D*c' \
    --sysname-match='dsp*' --sysname-match='adsp*' --sysname-match='audio*'
  sudo udevadm settle --timeout=10
  # The sound server may still hold an input it opened earlier. Restarting it lets go
  systemctl --user try-restart wireplumber pipewire pipewire-pulse 2>/dev/null
  echo "Microphone inputs removed."
fi

left="$(inputs)"
if [ -n "$left" ]; then
  echo "WARNING: an audio input is still there:" $left
  exit 1
fi

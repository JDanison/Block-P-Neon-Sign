#!/bin/bash
# Tries to get sound in past the microphone block, on a real Linux sound system. Use a throwaway virtual
# machine with a sound card that records (such as QEMU's hda-duplex), PipeWire, alsa-utils and
# pulseaudio-utils, as a user in the "audio" group with sudo:
#     no_microphone.sh <folder with install.sh>     install the block, then attack it
#     no_microphone.sh                              attack only (run again after a restart)
# snd-aloop, a sound card whose two ends hear each other, stands in for the dongle: a "voice" plays into one
# end the whole time, so a recording from the other end would really hear something.
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
fails=0
ok()   { echo "  ok    $1"; }
bad()  { echo "  FAIL  $1"; fails=$((fails + 1)); }
inputs() { ls /dev/snd 2>/dev/null | grep -E '^pcmC[0-9]+D[0-9]+c$'; }
plug()   { echo snd_aloop.0 | sudo tee /sys/bus/platform/drivers/snd_aloop/bind >/dev/null; }     # works while in use, as a real unplugging does
unplug() { echo snd_aloop.0 | sudo tee /sys/bus/platform/drivers/snd_aloop/unbind >/dev/null; }
cards()  { grep -oP '^ *\K[0-9]+(?= \[)' /proc/asound/cards; }
settle() { sudo udevadm settle --timeout=10; sleep 1; }

try_everything() {   # when
  [ -z "$(inputs)" ] && ok "$1: no input devices" || bad "$1: input devices: $(inputs | xargs)"
  ls /dev/snd | grep -qE '^pcmC[0-9]+D[0-9]+p$' && ok "$1: playback devices are there" || bad "$1: playback devices are gone"
  local c d said heard=0
  for c in $(cards); do
    for d in 0 1; do
      for as in "" sudo; do for name in hw plughw dsnoop; do
        # Only "no such device" counts as blocked. Any other error means it got as far as a device
        said=$(timeout 3 $as arecord -q -D "$name:$c,$d" -d 1 -f S16_LE -r 48000 -c 2 /dev/null 2>&1) && said="recorded"
        grep -qE "No such (file|device)" <<<"$said" || { heard=1; echo "        ${as:-user} $name:$c,$d: $said"; }
      done; done
    done
  done
  [ $heard = 0 ] && ok "$1: arecord can't record, even as root" || bad "$1: arecord reached a device"
  local sources; sources=$(pactl list short sources | grep -v '\.monitor')
  [ -z "$sources" ] && ok "$1: the sound server offers no input" || bad "$1: the sound server offers: $sources"
}

plays() {   # when: play a tone through the sound server and through ALSA
  pactl list short sinks | grep -q alsa_output && ok "$1: the sound server has its output" || bad "$1: no output in the sound server"
  timeout 20 pw-play /tmp/tone.wav && ok "$1: plays through the sound server" || bad "$1: can't play through the sound server"
}

python3 - <<'PY'
import math, struct, wave
with wave.open("/tmp/tone.wav", "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000)
    w.writeframes(b"".join(struct.pack("<hh", *[int(12000 * math.sin(i * 0.0576))] * 2) for i in range(48000)))
PY

sudo modprobe snd-aloop; settle
( while :; do aplay -q -D plughw:Loopback,1 /tmp/tone.wav 2>/dev/null || sleep 0.2; done ) & voice=$!
trap 'kill $voice 2>/dev/null' EXIT

if [ -n "$1" ]; then
  echo "Before: this machine must be able to record, or the test proves nothing"
  [ -n "$(inputs)" ] && ok "it has input devices" || bad "no input devices to begin with"
  pactl list short sources | grep -v '\.monitor' | grep -q alsa_input && ok "the sound server offers an input" || bad "the sound server offers no input"
  timeout 8 arecord -q -D plughw:Loopback,0 -d 2 -f S16_LE -r 48000 -c 2 /tmp/heard.wav
  python3 - <<'PY' && ok "arecord hears the voice" || bad "arecord can't hear the voice"
import struct
data = open("/tmp/heard.wav", "rb").read()[44:]
data = data[:len(data) // 2 * 2]
raise SystemExit(max(map(abs, struct.unpack(f"<{len(data) // 2}h", data)), default=0) < 1000)
PY
  # A program that is already recording when the block goes in must lose the microphone too
  pw-record /tmp/held.wav & held=$!; sleep 2
  bash "$1/install.sh" || bad "install.sh reported a problem"
  settle; sleep 3
  grep -l RUNNING /proc/asound/card*/pcm*c/sub*/status 2>/dev/null | grep -q . && bad "something is still recording" || ok "a recording in progress lost the microphone"
  kill $held 2>/dev/null
  before=$(systemctl --user show -p ActiveEnterTimestamp wireplumber); bash "$1/install.sh" || bad "the second install reported a problem"
  [ "$before" = "$(systemctl --user show -p ActiveEnterTimestamp wireplumber)" ] && ok "installing again doesn't interrupt sound" || bad "installing again restarted the sound server"
fi

try_everything "Installed"; plays "Installed"

echo "Plug in and out 25 times while another program keeps trying to open any input"
python3 - <<'PY' &
import glob, os, time
end, got = time.time() + 40, set()
while time.time() < end and not os.path.exists("/tmp/stop-race"):
    for p in glob.glob("/dev/snd/pcmC*c"):
        try:
            os.close(os.open(p, os.O_RDONLY | os.O_NONBLOCK)); got.add(p)
        except OSError:
            pass
open("/tmp/race", "w").write(" ".join(sorted(got)))
PY
race=$!; rm -f /tmp/stop-race /tmp/race
for i in $(seq 25); do unplug; plug; sudo udevadm settle --timeout=10; [ -n "$(inputs)" ] && { bad "input left after plug-in $i"; break; }; done
touch /tmp/stop-race; wait $race; rm -f /tmp/stop-race
[ -e /tmp/race ] && [ ! -s /tmp/race ] && ok "no input could be opened, even for a moment" || bad "opened: $(cat /tmp/race 2>&1)"
settle; try_everything "Plugged in again"; plays "Plugged in again"

sudo udevadm trigger --action=add --subsystem-match=sound; sudo udevadm trigger --action=change --subsystem-match=sound; settle
try_everything "After every device was announced again"
echo; [ $fails = 0 ] && echo "All passed." || { echo "$fails failed."; exit 1; }

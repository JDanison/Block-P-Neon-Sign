"""Block P LED helper: the one small program that runs as root, because the rpi_ws281x driver needs
root to reach the PWM and DMA hardware behind GPIO 18. The sign server stays an ordinary user and
sends each frame here over a local socket; this program only dithers it and pushes it to the strip.

Keeping the strip on GPIO 18 (header pin 12) means the wiring, the level shifter board and the CAD
wire routes stay as they are. It also moves the ~6 ms strip send off the server's event loop, so
touches and phones never wait on the strip.

Frames are datagrams: b"BP1", a little-endian float32 level (brightness after the gamma curve and
power limit), then 200 x RGB bytes at full level. The server never blocks on this program: if it
isn't running, the server just shows the on-screen preview. Run by blockp-leds.service."""
import os, signal, socket, struct, sys

N = 200
PIN, FREQ, DMA = 18, 800_000, 10          # GPIO 18 = header pin 12, PWM channel 0
HEADER = struct.Struct("<3sf")
MAGIC = b"BP1"
FRAME_SIZE = HEADER.size + N * 3
SOCK = os.environ.get("BLOCKP_LED_SOCK", "/run/blockp/leds.sock")


def pack(colors, k):
    """A frame for the helper: colors are N (r, g, b) at full level (0..255 floats), k the level."""
    body = bytes(min(255, max(0, int(v + 0.5))) for c in colors for v in c)
    return HEADER.pack(MAGIC, float(k)) + body


def unpack(data):
    """(level, rgb bytes) from a frame, or None if it isn't one."""
    if len(data) != FRAME_SIZE:
        return None
    magic, k = HEADER.unpack_from(data)
    if magic != MAGIC or not (0.0 <= k <= 1.0):
        return None
    return k, data[HEADER.size:]


class Dither:
    """Temporal dithering: each channel carries the fraction it couldn't show into the next frame, so
    slow, dim fades stay smooth even where 8-bit steps are coarse."""
    def __init__(self, n=N):
        self.res = [0.0] * (n * 3)

    def apply(self, rgb, k):
        res, out = self.res, bytearray(len(rgb))
        for j, c in enumerate(rgb):
            t = c * k
            if t <= 0.0:                        # truly off stays off: no stray flicker on dark LEDs
                res[j] = 0.0
                continue
            v = t + res[j]
            q = min(255, max(0, int(v + 0.5)))
            # Carry the error either way (the old code dropped it when it went below zero, which
            # made dim LEDs slightly too bright); the clamp stops it piling up at full level
            res[j] = max(-1.0, min(1.0, v - q))
            out[j] = q
        return out


def open_strip():
    from rpi_ws281x import PixelStrip
    s = PixelStrip(N, PIN, FREQ, DMA, False, 255, 0)
    s.begin()
    return s


def show(strip, out):
    for i in range(N):
        strip.setPixelColorRGB(i, out[3 * i], out[3 * i + 1], out[3 * i + 2])
    strip.show()


def bind(path, group="pi"):
    """The socket the server sends to, writable by the server's group only."""
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    old = os.umask(0o177)                       # created private, never briefly open to everyone
    try:
        s.bind(path)
    finally:
        os.umask(old)
    try:
        import grp                              # Unix only, so imported here: tests also run on Windows
        os.chown(path, -1, grp.getgrnam(group).gr_gid)
        os.chmod(path, 0o660)
    except (KeyError, PermissionError):         # no "pi" group (a test machine): leave it to this user
        os.chmod(path, 0o600)
    return s


def serve(strip, path=SOCK, frames=None):
    """Receive frames forever (or `frames` of them, for tests) and send each to the strip."""
    sock, dither, blank = bind(path), Dither(), bytes(N * 3)
    show(strip, blank)                          # a helper restart starts dark, never with stale colors
    try:
        n = 0
        while frames is None or n < frames:
            f = unpack(sock.recv(FRAME_SIZE + 16))
            if f is None:
                continue
            show(strip, dither.apply(f[1], f[0]))
            n += 1
    finally:
        sock.close()
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass


def main():
    try:
        strip = open_strip()
    except Exception as e:                      # driver missing or no access: systemd retries later
        print(f"LED strip couldn't start: {type(e).__name__}: {e}", flush=True)
        sys.exit(1)

    def stop(*_):
        show(strip, bytes(N * 3))               # lights off when the helper stops
        sys.exit(0)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    print(f"LED strip ready on GPIO {PIN}, {N} LEDs, socket {SOCK}", flush=True)
    serve(strip)


if __name__ == "__main__":
    main()

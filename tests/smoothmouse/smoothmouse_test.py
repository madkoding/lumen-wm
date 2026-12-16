"""lumen-smoothmouse: the pointer it gives moves evenly frame after frame, whatever
the pace of the mouse's reports and the hand's jerks, and loses no motion."""
import fcntl, os, select, statistics, struct, subprocess, sys, time, unittest

PREFIX = sys.argv.pop(1)
PROGRAM = PREFIX + "/bin/lumen-smoothmouse"
NAME = "smoothmouse-test-source"
VIRTUAL = "smoothmouse virtual pointer"
EV_SYN, EV_KEY, EV_REL, REL_X, BTN_LEFT = 0, 1, 2, 0, 0x110
UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_RELBIT = 0x40045564, 0x40045565, 0x40045566
UI_DEV_SETUP, UI_DEV_CREATE, UI_DEV_DESTROY = 0x405C5503, 0x5501, 0x5502
FRAME = 1 / 75


def nodes(name):
    """The event devices of the input devices called `name`."""
    found = set()
    with open("/proc/bus/input/devices") as f:
        text = f.read()
    for block in text.split("\n\n"):
        if 'Name="%s"' % name in block:
            found |= {"/dev/input/" + w for w in block.split() if w.startswith("event")}
    return found


def node(name):
    return min(nodes(name), default=None)


def new_node(name, before):
    """The device called `name` that wasn't among `before` (a service may run one)."""
    for _ in range(100):
        new = nodes(name) - before
        if new:
            return new.pop()
        time.sleep(0.02)
    raise AssertionError("no new " + name)


def wait_for(name, present=True):
    for _ in range(100):
        if (node(name) is not None) == present:
            return node(name)
        time.sleep(0.02)
    raise AssertionError("%s never %s" % (name, "came" if present else "left"))


class Mouse:
    """A test mouse, through uinput."""
    def __init__(self):
        self.fd = os.open("/dev/uinput", os.O_WRONLY)
        fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_KEY)
        fcntl.ioctl(self.fd, UI_SET_KEYBIT, BTN_LEFT)
        fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_REL)
        fcntl.ioctl(self.fd, UI_SET_RELBIT, REL_X)
        fcntl.ioctl(self.fd, UI_SET_RELBIT, 1)
        setup = struct.pack("HHHH80sI", 0x06, 0, 0, 1, NAME.encode(), 0)
        fcntl.ioctl(self.fd, UI_DEV_SETUP, setup)
        fcntl.ioctl(self.fd, UI_DEV_CREATE)
        wait_for(NAME)

    def move(self, dx):
        os.write(self.fd, struct.pack("llHHi", 0, 0, EV_REL, REL_X, dx) +
                 struct.pack("llHHi", 0, 0, EV_SYN, 0, 0))

    def close(self):
        fcntl.ioctl(self.fd, UI_DEV_DESTROY)
        os.close(self.fd)


def record(path, seconds):
    """(time, dx) of the motion on an event device."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    got, end = [], time.monotonic() + seconds
    while time.monotonic() < end:
        select.select([fd], [], [], 0.05)
        try:
            data = os.read(fd, 24 * 256)
        except BlockingIOError:
            continue
        for i in range(0, len(data), 24):
            sec, usec, kind, code, value = struct.unpack("llHHi", data[i:i + 24])
            if kind == EV_REL and code == REL_X:
                got.append((sec + usec / 1e6, value))
    os.close(fd)
    return got


def per_frame(motion):
    """Pixels each 75 Hz frame, frames whose edges fall between pixels."""
    start = motion[0][0] - 0.0013
    frames = [0] * (int((motion[-1][0] - start) / FRAME) + 1)
    for t, dx in motion:
        frames[int((t - start) / FRAME)] += dx
    return frames[2:-2]


def change(frames):
    return statistics.mean(abs(b - a) for a, b in zip(frames, frames[1:]))


class Case(unittest.TestCase):
    def setUp(self):
        self.mouse = Mouse()
        self.addCleanup(self.mouse.close)

    def smoothed(self, *args, hand, seconds=1.5):
        """Run lumen-smoothmouse on the test mouse while `hand` moves it: what
        its pointer did, and how far the hand moved."""
        before = nodes(VIRTUAL)
        proc = subprocess.Popen([PROGRAM, "--match", NAME, *args], stderr=subprocess.PIPE, text=True)
        try:
            virtual = new_node(VIRTUAL, before)
            # it looks over every input device first, which takes a while
            ready, end = select.select([proc.stderr], [], [], 10)[0], time.monotonic() + 10
            while ready and NAME not in proc.stderr.readline() and time.monotonic() < end:
                ready = select.select([proc.stderr], [], [], 10)[0]
            r, w = os.pipe()
            pid = os.fork()
            if pid == 0:
                try:
                    os.write(w, str(hand()).encode())
                finally:
                    os._exit(0)
            os.close(w)
            motion = record(virtual, seconds + 0.6)
            os.waitpid(pid, 0)
            moved = int(os.read(r, 32) or b"0")
            os.close(r)
        finally:
            proc.terminate()
            proc.wait()
            proc.stderr.close()
        return motion, moved

    def paced(self, steps, interval, dx):
        """Report dx every interval seconds, on time."""
        def hand():
            at = time.monotonic()
            for _ in range(steps):
                self.mouse.move(dx)
                at += interval
                time.sleep(max(0, at - time.monotonic()))
            return steps * dx
        return hand

    def jerky(self, seconds):
        """A hand surging 6 times a second, reported about every 8 ms."""
        import math, random
        rand = random.Random(7)

        def hand():
            start = last = time.monotonic()
            pos = sent = 0.0
            while last - start < seconds:
                time.sleep(0.007 + rand.random() * 0.002)
                now = time.monotonic()
                speed = 500 * (1 + 0.6 * math.sin(2 * math.pi * 6 * (now - start))) * (0.6 + 0.8 * rand.random())
                pos += speed * (now - last)
                last = now
                if int(pos) != sent:
                    self.mouse.move(int(pos) - int(sent))
                    sent = int(pos)
            return int(sent)
        return hand

    def test_a_125_hz_mouse_moves_the_pointer_evenly(self):
        motion, moved = self.smoothed("--stabilize", "0", hand=self.paced(150, 0.008, 3))
        self.assertEqual(sum(dx for _, dx in motion), moved)
        frames = per_frame(motion)
        # unsmoothed: 3, 6, 6, 3, 6, 6...
        self.assertLessEqual(max(frames) - min(frames), 1, frames)

    def test_the_stabilizer_evens_out_a_jerky_hand_and_loses_nothing(self):
        steady, moved = self.smoothed("--stabilize", "30", hand=self.jerky(1.5))
        self.assertEqual(sum(dx for _, dx in steady), moved)
        raw, moved = self.smoothed("--smooth", "0.5", "--stabilize", "0", hand=self.jerky(1.5))
        self.assertEqual(sum(dx for _, dx in raw), moved)
        self.assertLess(change(per_frame(steady)), 0.6 * change(per_frame(raw)))

    def test_a_test_mouse_is_only_taken_when_asked(self):
        before = nodes(VIRTUAL)
        proc = subprocess.Popen([PROGRAM], stderr=subprocess.PIPE, text=True)
        new_node(VIRTUAL, before)
        time.sleep(0.3)
        proc.terminate()
        self.assertNotIn(NAME, proc.communicate()[1])


if __name__ == "__main__":
    unittest.main(verbosity=2)

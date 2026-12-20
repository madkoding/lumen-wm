// lumen-smoothmouse: draws the pointer along the path the mouse's reports trace, a couple
// of report intervals late, through a virtual mouse. A mouse reporting 125 times a
// second on a 75 Hz monitor otherwise moves the pointer 1 or 2 reports a frame, in
// uneven steps, more so when a report comes late or is lost; along the path, it
// moves at the hand's speed every frame. A stabilizer then evens out the hand's own
// little jerks, as in drawing programs. Buttons and wheels go through at once,
// the pointer first brought to where the hand is. Motion goes out at up to 4000 Hz,
// so each pixel leaves close to when it is due.
//
// usage: lumen-smoothmouse [--match NAME] [--smooth INTERVALS] [--stabilize MS] [--verbose]
//   --smooth: how many report intervals late the pointer follows the hand's path,
//   0.5 to 6 (default 1). More rides out later reports, and is later.
//   --stabilize: how far behind, in milliseconds, the stabilizer may leave the
//   pointer, 0 (off) to 200 (default 25): more evens out more of the hand's jerks.
//   Takes every mouse (relative X/Y and a left button) whose name contains NAME, or
//   all of them, takes new ones as they are plugged in, and lets go of them when it
//   exits.

#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <linux/uinput.h>
#include <math.h>
#include <poll.h>
#include <signal.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/inotify.h>
#include <sys/ioctl.h>
#include <sys/timerfd.h>
#include <time.h>
#include <unistd.h>

#define VIRTUAL_NAME "smoothmouse virtual pointer"
#define MAX_SOURCES 16
#define TICK_NS 250000LL                   // 4000 Hz out, while moving
#define MIN_INTERVAL_NS 1000000LL          // a 1000 Hz mouse: pass through
#define MAX_INTERVAL_NS 16000000LL         // slower than 62 Hz: don't wait longer
#define START_INTERVAL_NS 8000000LL        // until measured: 125 Hz
#define GAP_NS 40000000LL                  // a pause, not a report interval
#define SETTLE_AFTER_NS 10000000LL         // the hand has stopped: stop trailing it
#define SETTLE_SPEEDUP 5.0                 // how much faster the pointer then arrives

#define BITS_LONG (8 * sizeof(long))
#define NLONGS(n) (((n) + BITS_LONG - 1) / BITS_LONG)
static bool test_bit(const unsigned long *bits, int bit) {
	return (bits[bit / BITS_LONG] >> (bit % BITS_LONG)) & 1;
}

struct source {
	int fd;
	char path[300];
	char name[256];
	// the report being read
	int dx, dy;
	struct input_event other[64];
	int nother;
	bool wheel, wheel_hr, hwheel, hwheel_hr;
	int wheel_v, hwheel_v;
};

static struct source sources[MAX_SOURCES];
static int nsources;
static int uifd = -1, timerfd = -1;
static const char *match;
static bool verbose;
static volatile sig_atomic_t quit;

// The hand's path: where the pointer was at each report, the reports' motion added
// up. The pointer is drawn along it `smooth` report intervals late, between the
// reports around that time, so it moves at the hand's speed even when a report is
// late or lost (the next one then carries its motion, over twice the time).
struct point {
	int64_t t;
	double x, y;
};
#define MAX_POINTS 64
static struct point path[MAX_POINTS];
static int npoints;
static double hand_x, hand_y;        // where the reports have brought the pointer
static double drawn_x, drawn_y;      // where it has been sent
static double smooth = 1.0;
// Stabilizer: the pointer follows the path through two smoothing stages, as if it
// had some inertia, so the hand's little jerks come out as even changes of speed.
// `stabilize` is how far behind that leaves it, in seconds (0: off).
static double stabilize = 0.025;
static double f1_x, f1_y, f2_x, f2_y;
static int64_t last_tick;
static int64_t last_report;
static int64_t interval = START_INTERVAL_NS;
static bool ticking;

static int64_t now_ns(void) {
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (int64_t)ts.tv_sec * 1000000000LL + ts.tv_nsec;
}

static void emit(int type, int code, int value) {
	struct input_event ev = {.type = (unsigned short)type,
	                         .code = (unsigned short)code,
	                         .value = value};
	if (write(uifd, &ev, sizeof(ev)) != sizeof(ev)) {
		perror("lumen-smoothmouse: write to uinput");
	}
}

/// Move the pointer to `x`, `y` on the hand's path, in whole pixels.
static void move_to(double x, double y, bool sync) {
	int ix = (int)(round(x) - round(drawn_x)), iy = (int)(round(y) - round(drawn_y));
	drawn_x = x;
	drawn_y = y;
	if (ix != 0) {
		emit(EV_REL, REL_X, ix);
	}
	if (iy != 0) {
		emit(EV_REL, REL_Y, iy);
	}
	if (sync && (ix != 0 || iy != 0)) {
		emit(EV_SYN, SYN_REPORT, 0);
	}
}

static void set_ticking(bool on) {
	if (on == ticking) {
		return;
	}
	struct itimerspec its = {0};
	if (on) {
		its.it_value.tv_nsec = TICK_NS;
		its.it_interval.tv_nsec = TICK_NS;
	}
	timerfd_settime(timerfd, 0, &its, NULL);
	ticking = on;
}

/// Bring the pointer to where the hand is, at once.
static void flush_motion(bool sync) {
	move_to(hand_x, hand_y, sync);
	f1_x = f2_x = hand_x;
	f1_y = f2_y = hand_y;
	npoints = 0;
	set_ticking(false);
}

static void tick(void) {
	int64_t now = now_ns();
	int64_t q = now - (int64_t)((double)interval * smooth);
	// Drop points the drawn time has passed, keeping the one just before it
	while (npoints >= 2 && path[1].t <= q) {
		memmove(&path[0], &path[1], sizeof(*path) * (size_t)(npoints - 1));
		npoints--;
	}
	// Where the path is at the drawn time
	double tx, ty;
	bool path_done = npoints <= 1 || q >= path[npoints - 1].t;
	if (path_done) {
		tx = hand_x;
		ty = hand_y;
	} else if (q <= path[0].t) {
		tx = path[0].x;
		ty = path[0].y;
	} else {
		struct point *a = &path[0], *b = &path[1];
		double f = (double)(q - a->t) / (double)(b->t - a->t);
		tx = a->x + (b->x - a->x) * f;
		ty = a->y + (b->y - a->y) * f;
	}
	// Stabilize
	double dt = (double)(now - last_tick) / 1e9;
	last_tick = now;
	if (stabilize > 0) {
		// Once the hand has been still for a moment the stabilizer has nothing
		// left to even out: the pointer hurries to where it stopped, so it is
		// there before the click and does not jump to it at the click.
		double tau = stabilize / 2;
		if (path_done && now - last_report > SETTLE_AFTER_NS) {
			tau /= SETTLE_SPEEDUP;
		}
		double k = 1 - exp(-dt / tau);
		f1_x += (tx - f1_x) * k;
		f1_y += (ty - f1_y) * k;
		f2_x += (f1_x - f2_x) * k;
		f2_y += (f1_y - f2_y) * k;
	} else {
		f1_x = f2_x = tx;
		f1_y = f2_y = ty;
	}
	if (path_done && fabs(f2_x - hand_x) < 0.3 && fabs(f2_y - hand_y) < 0.3 &&
	    fabs(f1_x - hand_x) < 0.3 && fabs(f1_y - hand_y) < 0.3) {
		// Caught up with the hand
		flush_motion(true);
		return;
	}
	move_to(f2_x, f2_y, true);
}

static void add_motion(int dx, int dy) {
	int64_t t = now_ns();
	int64_t gap = t - last_report;
	last_report = t;
	if (gap < GAP_NS) {
		interval = (interval * 4 + gap) / 5;
		interval = interval < MIN_INTERVAL_NS   ? MIN_INTERVAL_NS
		           : interval > MAX_INTERVAL_NS ? MAX_INTERVAL_NS
		                                        : interval;
	}
	if (npoints == 0) {
		// Starting to move: from here, as if it had been still until a
		// report interval ago
		path[npoints++] = (struct point){.t = t - interval, .x = hand_x, .y = hand_y};
	}
	if (npoints == MAX_POINTS) {
		flush_motion(false);
		path[npoints++] = (struct point){.t = t - interval, .x = hand_x, .y = hand_y};
	}
	hand_x += dx;
	hand_y += dy;
	path[npoints++] = (struct point){.t = t, .x = hand_x, .y = hand_y};
	if (!ticking) {
		f1_x = f2_x = drawn_x;
		f1_y = f2_y = drawn_y;
		last_tick = t;
		set_ticking(true);
	}
}

/// A whole report has been read from `s`.
static void end_report(struct source *s) {
	if (s->nother > 0) {
		// A click lands where the pointer is by then: all motion first
		hand_x += s->dx;
		hand_y += s->dy;
		flush_motion(false);
		for (int i = 0; i < s->nother; i++) {
			emit(s->other[i].type, s->other[i].code, s->other[i].value);
		}
		// Wheels: the virtual mouse has high resolution ones, which then are
		// all libinput reads
		if (s->wheel && !s->wheel_hr) {
			emit(EV_REL, REL_WHEEL_HI_RES, s->wheel_v * 120);
		}
		if (s->hwheel && !s->hwheel_hr) {
			emit(EV_REL, REL_HWHEEL_HI_RES, s->hwheel_v * 120);
		}
		emit(EV_SYN, SYN_REPORT, 0);
	} else if (s->dx != 0 || s->dy != 0) {
		add_motion(s->dx, s->dy);
	}
	s->dx = s->dy = 0;
	s->nother = 0;
	s->wheel = s->wheel_hr = s->hwheel = s->hwheel_hr = false;
}

static void read_source(struct source *s) {
	struct input_event evs[64];
	ssize_t n = read(s->fd, evs, sizeof(evs));
	if (n < 0 && (errno == EAGAIN || errno == EINTR)) {
		return;
	}
	if (n <= 0) {
		fprintf(stderr, "lumen-smoothmouse: lost %s (%s)\n", s->name, s->path);
		close(s->fd);
		*s = sources[--nsources];
		return;
	}
	for (size_t i = 0; i < (size_t)n / sizeof(*evs); i++) {
		struct input_event *ev = &evs[i];
		if (ev->type == EV_SYN && ev->code == SYN_REPORT) {
			end_report(s);
		} else if (ev->type == EV_SYN && ev->code == SYN_DROPPED) {
			s->dx = s->dy = 0;
			s->nother = 0;
		} else if (ev->type == EV_REL && ev->code == REL_X) {
			s->dx += ev->value;
		} else if (ev->type == EV_REL && ev->code == REL_Y) {
			s->dy += ev->value;
		} else if (ev->type == EV_KEY || ev->type == EV_REL) {
			if (ev->type == EV_REL) {
				s->wheel |= ev->code == REL_WHEEL;
				s->wheel_hr |= ev->code == REL_WHEEL_HI_RES;
				s->hwheel |= ev->code == REL_HWHEEL;
				s->hwheel_hr |= ev->code == REL_HWHEEL_HI_RES;
				if (ev->code == REL_WHEEL) {
					s->wheel_v = ev->value;
				} else if (ev->code == REL_HWHEEL) {
					s->hwheel_v = ev->value;
				}
			}
			if (s->nother < (int)(sizeof(s->other) / sizeof(*s->other))) {
				s->other[s->nother++] = *ev;
			}
		}
	}
}

static bool is_mouse(int fd) {
	unsigned long ev[NLONGS(EV_CNT)] = {0}, rel[NLONGS(REL_CNT)] = {0},
	              key[NLONGS(KEY_CNT)] = {0};
	if (ioctl(fd, EVIOCGBIT(0, sizeof(ev)), ev) < 0 ||
	    ioctl(fd, EVIOCGBIT(EV_REL, sizeof(rel)), rel) < 0 ||
	    ioctl(fd, EVIOCGBIT(EV_KEY, sizeof(key)), key) < 0) {
		return false;
	}
	return test_bit(ev, EV_REL) && test_bit(rel, REL_X) && test_bit(rel, REL_Y) &&
	       test_bit(ev, EV_KEY) && test_bit(key, BTN_LEFT);
}

/// Whether bit `bit` is set in a sysfs capability mask: hex words, most
/// significant first, each as wide as a long.
static bool sysfs_bit(const char *text, int bit) {
	unsigned long words[16];
	int n = 0;
	char *end;
	for (const char *p = text; n < 16;) {
		unsigned long w = strtoul(p, &end, 16);
		if (end == p) {
			break;
		}
		words[n++] = w;
		p = end;
	}
	int i = bit / (int)BITS_LONG;
	return i < n && ((words[n - 1 - i] >> (bit % BITS_LONG)) & 1);
}

static bool read_sysfs(const char *dev, const char *what, char *out, size_t size) {
	char path[400];
	snprintf(path, sizeof(path), "/sys/class/input/%s/device/%s", dev, what);
	int fd = open(path, O_RDONLY | O_CLOEXEC);
	if (fd < 0) {
		return false;
	}
	ssize_t n = read(fd, out, size - 1);
	close(fd);
	out[n > 0 ? n : 0] = '\0';
	char *nl = strchr(out, '\n');
	if (nl) {
		*nl = '\0';
	}
	return n > 0;
}

/// Take the device at `path` if it is a mouse to smooth.
static void probe(const char *path) {
	if (nsources >= MAX_SOURCES) {
		return;
	}
	for (int i = 0; i < nsources; i++) {
		if (strcmp(sources[i].path, path) == 0) {
			return;
		}
	}
	// What it is, from sysfs: closing an input device can take the kernel a
	// while (it waits for an RCU grace period), so only mice are opened
	const char *dev = strrchr(path, '/') + 1;
	char name[256] = "", rel[256], key[1024];
	if (!read_sysfs(dev, "name", name, sizeof(name)) ||
	    !read_sysfs(dev, "capabilities/rel", rel, sizeof(rel)) ||
	    !read_sysfs(dev, "capabilities/key", key, sizeof(key)) || !sysfs_bit(rel, REL_X) ||
	    !sysfs_bit(rel, REL_Y) || !sysfs_bit(key, BTN_LEFT)) {
		return;
	}
	// Test mice are only for a smoothmouse told to take them
	bool test = strncmp(name, "smoothmouse-test", 16) == 0;
	if (strcmp(name, VIRTUAL_NAME) == 0 || (match ? strstr(name, match) == NULL : test)) {
		return;
	}
	int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
	if (fd < 0) {
		return;
	}
	if (!is_mouse(fd)) {
		close(fd);
		return;
	}
	if (ioctl(fd, EVIOCGRAB, 1) < 0) {
		fprintf(stderr, "lumen-smoothmouse: can't take %s (%s): %s\n", name, path,
		        strerror(errno));
		close(fd);
		return;
	}
	struct source *s = &sources[nsources++];
	memset(s, 0, sizeof(*s));
	s->fd = fd;
	snprintf(s->path, sizeof(s->path), "%s", path);
	snprintf(s->name, sizeof(s->name), "%s", name);
	fprintf(stderr, "lumen-smoothmouse: smoothing %s (%s)\n", name, path);
}

static void scan(void) {
	DIR *dir = opendir("/dev/input");
	if (!dir) {
		return;
	}
	struct dirent *de;
	while ((de = readdir(dir)) != NULL) {
		if (strncmp(de->d_name, "event", 5) == 0) {
			char path[300];
			snprintf(path, sizeof(path), "/dev/input/%s", de->d_name);
			probe(path);
		}
	}
	closedir(dir);
}

/// New devices in /dev/input: take the mice among them.
static void read_inotify(int fd) {
	char buf[4096] __attribute__((aligned(__alignof__(struct inotify_event))));
	ssize_t n = read(fd, buf, sizeof(buf));
	for (char *p = buf; n > 0 && p < buf + n;) {
		struct inotify_event *ev = (struct inotify_event *)p;
		if (ev->len > 0 && strncmp(ev->name, "event", 5) == 0) {
			char path[300];
			snprintf(path, sizeof(path), "/dev/input/%s", ev->name);
			probe(path);
		}
		p += sizeof(*ev) + ev->len;
	}
}

static int create_virtual(void) {
	int fd = open("/dev/uinput", O_WRONLY | O_NONBLOCK | O_CLOEXEC);
	if (fd < 0) {
		perror("lumen-smoothmouse: /dev/uinput");
		return -1;
	}
	ioctl(fd, UI_SET_EVBIT, EV_KEY);
	for (int b = BTN_MOUSE; b <= BTN_TASK; b++) {
		ioctl(fd, UI_SET_KEYBIT, b);
	}
	ioctl(fd, UI_SET_EVBIT, EV_REL);
	const int rels[] = {REL_X, REL_Y, REL_WHEEL, REL_HWHEEL, REL_WHEEL_HI_RES,
	                    REL_HWHEEL_HI_RES};
	for (size_t i = 0; i < sizeof(rels) / sizeof(*rels); i++) {
		ioctl(fd, UI_SET_RELBIT, rels[i]);
	}
	ioctl(fd, UI_SET_PROPBIT, INPUT_PROP_POINTER);
	struct uinput_setup setup = {0};
	setup.id.bustype = BUS_VIRTUAL;
	setup.id.vendor = 0x1d6b;
	setup.id.product = 0x5a00;
	setup.id.version = 1;
	snprintf(setup.name, sizeof(setup.name), VIRTUAL_NAME);
	if (ioctl(fd, UI_DEV_SETUP, &setup) < 0 || ioctl(fd, UI_DEV_CREATE) < 0) {
		perror("lumen-smoothmouse: creating the virtual mouse");
		close(fd);
		return -1;
	}
	return fd;
}

static void on_signal(int sig) {
	(void)sig;
	quit = 1;
}

int main(int argc, char **argv) {
	for (int i = 1; i < argc; i++) {
		if (strcmp(argv[i], "--match") == 0 && i + 1 < argc) {
			match = argv[++i];
		} else if (strcmp(argv[i], "--smooth") == 0 && i + 1 < argc) {
			smooth = atof(argv[++i]);
			smooth = smooth < 0.5 ? 0.5 : smooth > 6 ? 6 : smooth;
		} else if (strcmp(argv[i], "--stabilize") == 0 && i + 1 < argc) {
			stabilize = atof(argv[++i]) / 1000.0;
			stabilize = stabilize < 0 ? 0 : stabilize > 0.2 ? 0.2 : stabilize;
		} else if (strcmp(argv[i], "--verbose") == 0) {
			verbose = true;
		} else {
			fprintf(stderr,
			        "usage: %s [--match NAME] [--smooth INTERVALS] [--stabilize MS] "
			        "[--verbose]\n",
			        argv[0]);
			return 2;
		}
	}
	struct sigaction sa = {.sa_handler = on_signal};
	sigaction(SIGINT, &sa, NULL);
	sigaction(SIGTERM, &sa, NULL);

	uifd = create_virtual();
	timerfd = timerfd_create(CLOCK_MONOTONIC, TFD_NONBLOCK | TFD_CLOEXEC);
	if (uifd < 0 || timerfd < 0) {
		return 1;
	}
	int ifd = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
	if (ifd < 0 || inotify_add_watch(ifd, "/dev/input", IN_CREATE | IN_ATTRIB) < 0) {
		perror("lumen-smoothmouse: watching /dev/input");
		return 1;
	}
	scan();
	int64_t next_report = now_ns() + 5000000000LL;

	while (!quit) {
		struct pollfd pfds[MAX_SOURCES + 2];
		for (int i = 0; i < nsources; i++) {
			pfds[i] = (struct pollfd){.fd = sources[i].fd, .events = POLLIN};
		}
		pfds[nsources] = (struct pollfd){.fd = timerfd, .events = POLLIN};
		pfds[nsources + 1] = (struct pollfd){.fd = ifd, .events = POLLIN};
		int nsrc = nsources;
		int r = poll(pfds, (nfds_t)nsrc + 2, verbose ? 5000 : -1);
		if (r < 0 && errno != EINTR) {
			perror("lumen-smoothmouse: poll");
			break;
		}
		if (r > 0 && (pfds[nsrc].revents & POLLIN)) {
			uint64_t expirations;
			if (read(timerfd, &expirations, sizeof(expirations)) > 0 && ticking) {
				tick();
			}
		}
		for (int i = nsrc - 1; r > 0 && i >= 0; i--) {
			if (pfds[i].revents & (POLLIN | POLLHUP | POLLERR)) {
				read_source(&sources[i]);
			}
		}
		if (r > 0 && (pfds[nsrc + 1].revents & POLLIN)) {
			read_inotify(ifd);
		}
		int64_t t = now_ns();
		if (verbose && t >= next_report) {
			fprintf(stderr, "lumen-smoothmouse: report interval %.2f ms\n",
			        (double)interval / 1e6);
			next_report = t + 5000000000LL;
		}
	}
	flush_motion(true);
	for (int i = 0; i < nsources; i++) {
		ioctl(sources[i].fd, EVIOCGRAB, 0);
		close(sources[i].fd);
	}
	ioctl(uifd, UI_DEV_DESTROY);
	close(uifd);
	return 0;
}

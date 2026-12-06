#define _GNU_SOURCE

#include <dlfcn.h>
#include <fcntl.h>
#include <math.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define ACCEL_TYPE_MOTION 1
#define ACCEL_TYPE_SCROLL 2
#define DEFAULT_SCROLL_SCALE 0.2968
#define SHIM_SONAME "libmutter_scroll_fix.so"

typedef int (*set_points_fn_t)(void *, int, double, size_t, const double *);

__attribute__((constructor))
static void strip_ld_preload(void) {
    const char *preload = getenv("LD_PRELOAD");
    if (!preload || !strstr(preload, SHIM_SONAME)) {
        return;
    }

    char buf[4096];
    char out[4096];
    snprintf(buf, sizeof(buf), "%s", preload);
    out[0] = '\0';

    size_t out_len = 0;
    char *saveptr = NULL;
    for (char *tok = strtok_r(buf, ": ", &saveptr); tok != NULL;
         tok = strtok_r(NULL, ": ", &saveptr)) {
        if (strstr(tok, SHIM_SONAME)) {
            continue;
        }
        size_t tlen = strlen(tok);
        if (out_len + tlen + 2 >= sizeof(out)) {
            break;
        }
        if (out_len > 0) {
            out[out_len++] = ':';
        }
        memcpy(out + out_len, tok, tlen);
        out_len += tlen;
        out[out_len] = '\0';
    }

    if (out_len == 0) {
        unsetenv("LD_PRELOAD");
    } else {
        setenv("LD_PRELOAD", out, 1);
    }
}

static double read_scroll_scale(void) {
    const char *home = getenv("HOME");
    if (!home || !home[0]) {
        return DEFAULT_SCROLL_SCALE;
    }

    char path[1024];
    int plen = snprintf(path, sizeof(path), "%s/.local/state/dotfiles/trackpad-current.json", home);
    if (plen <= 0 || (size_t)plen >= sizeof(path)) {
        return DEFAULT_SCROLL_SCALE;
    }

    int fd = open(path, O_RDONLY);
    if (fd < 0) {
        return DEFAULT_SCROLL_SCALE;
    }

    char buf[1024];
    ssize_t n = read(fd, buf, sizeof(buf) - 1);
    close(fd);
    if (n <= 0) {
        return DEFAULT_SCROLL_SCALE;
    }
    buf[n] = '\0';

    const char *key = strstr(buf, "\"scroll\"");
    if (!key) {
        return DEFAULT_SCROLL_SCALE;
    }
    const char *colon = strchr(key + 8, ':');
    if (!colon) {
        return DEFAULT_SCROLL_SCALE;
    }

    char *endptr = NULL;
    double val = strtod(colon + 1, &endptr);
    if (endptr == colon + 1 || !isfinite(val)) {
        return DEFAULT_SCROLL_SCALE;
    }
    if (val < 0.02) {
        return 0.02;
    }
    if (val > 5.0) {
        return 5.0;
    }
    return val;
}

int libinput_config_accel_set_points(
    void *accel_config,
    int accel_type,
    double step,
    size_t npoints,
    const double *points
) {
    static set_points_fn_t real_fn = NULL;
    if (!real_fn) {
        void *sym = dlsym(RTLD_NEXT, "libinput_config_accel_set_points");
        memcpy(&real_fn, &sym, sizeof(real_fn));
    }
    if (!real_fn) {
        return 2; /* LIBINPUT_CONFIG_STATUS_INVALID */
    }

    int rc = real_fn(accel_config, accel_type, step, npoints, points);
    if (rc == 0 && accel_type == ACCEL_TYPE_MOTION) {
        double scroll = read_scroll_scale();
        double scroll_pts[2] = {0.0, scroll};
        (void)real_fn(accel_config, ACCEL_TYPE_SCROLL, 1.0, 2, scroll_pts);
    }
    return rc;
}

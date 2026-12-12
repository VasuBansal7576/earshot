#include "runtime.h"
#include "websocket.h"
#include "local_http.h"
#include <sys/iofunc.h>
#include <sys/dispatch.h>
#include <sys/socket.h>
#include <sys/select.h>
#include <sys/neutrino.h>
#include <dirent.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <errno.h>
#include <math.h>
#include <time.h>
#include <stddef.h>
#define CLIENTS 8
#define TX_CAP 262144
#define RX_CAP 16384
static dispatch_t *dpp;
static shared_ctl *ctl;
static iofunc_attr_t attrs[9];
static const char *names[] = {"",     "mix",   "preset", "fit", "stats",
                              "laws", "chaos", "tracks", "horn"};
static char readbuf[4096];
typedef struct {
    int fd, ws, closing;
    size_t rn, tn, to;
    uint64_t touched;
    unsigned char rx[RX_CAP], tx[TX_CAP];
} client;
static client clients[CLIENTS];
static char *html;
static size_t html_len;
/* Authorize both the open and the message sender. A descriptor passed
 * to a different process must not transfer the controller's authority. */
static int authorize_writer(resmgr_context_t *ctp) {
    struct _client_info info;
    if (ConnectClientInfo(ctp->info.scoid, &info, 0) < 0)
        return errno;
    return info.cred.euid == 0 ? EOK : EPERM;
}
static int config_open(resmgr_context_t *ctp, io_open_t *msg, iofunc_attr_t *attr, void *extra) {
    if (msg->connect.ioflag & _IO_FLAG_WR) {
        int result = authorize_writer(ctp);
        if (result != EOK)
            return result;
    }
    return iofunc_open_default(ctp, msg, attr, extra);
}
static int io_read_fn(resmgr_context_t *ctp, io_read_t *msg, iofunc_ocb_t *ocb) {
    int status = iofunc_read_verify(ctp, msg, ocb, NULL);
    if (status)
        return status;
    int idx = (int)(ocb->attr - attrs);
    int xtype = msg->i.xtype & _IO_XTYPE_MASK;
    if (xtype != _IO_XTYPE_NONE && !(idx == 0 && xtype == _IO_XTYPE_READDIR))
        return ENOSYS;
    size_t len = 0, want = _IO_READ_GET_NBYTES(msg);
    if (idx == 0) {
        for (int i = (int)ocb->offset + 1; i < 9; i++) {
            size_t rec = (offsetof(struct dirent, d_name) + strlen(names[i]) + 1 + 7) & ~7U;
            if (len + rec > want || len + rec > sizeof(readbuf))
                break;
            struct dirent *de = (void *)(readbuf + len);
            memset(de, 0, rec);
            de->d_ino = i;
            de->d_offset = i;
            de->d_reclen = rec;
            de->d_namelen = strlen(names[i]);
            strcpy(de->d_name, names[i]);
            len += rec;
            ocb->offset = i;
        }
    } else {
        if (idx == 4 || idx == 5 || idx >= 7) {
            es_stats(ctl, readbuf, sizeof(readbuf));
            len = strlen(readbuf);
            readbuf[len++] = '\n';
        } else if (idx == 1)
            len = snprintf(readbuf, sizeof(readbuf), "speech=%g rest=%g\n", ctl->cfg.speech_db,
                           ctl->cfg.rest_db);
        else if (idx == 2)
            len = snprintf(readbuf, sizeof(readbuf), "%s\n", ctl->preset);
        else if (idx == 3)
            len = snprintf(readbuf, sizeof(readbuf), "%s\n", ctl->cfg.fit_profile);
        if ((uint64_t)ocb->offset >= len)
            len = 0;
        else {
            len -= ocb->offset;
            if (len > want)
                len = want;
            memmove(readbuf, readbuf + ocb->offset, len);
            ocb->offset += len;
        }
    }
    _IO_SET_READ_NBYTES(ctp, len);
    if (!len)
        return _RESMGR_NPARTS(0);
    SETIOV(ctp->iov, readbuf, len);
    return _RESMGR_NPARTS(1);
}
static int io_write_fn(resmgr_context_t *ctp, io_write_t *msg, iofunc_ocb_t *ocb) {
    int st = authorize_writer(ctp);
    if (st)
        return st;
    st = iofunc_write_verify(ctp, msg, ocb, NULL);
    if (st)
        return st;
    int idx = (int)(ocb->attr - attrs);
    if (idx < 1 || idx == 4 || idx == 5)
        return EACCES;
    size_t n = _IO_WRITE_GET_NBYTES(msg);
    if (n == 0 || n > 255)
        return EINVAL;
    char b[256];
    int got = resmgr_msgread(ctp, b, n, sizeof(msg->i));
    if (got != (int)n)
        return EINVAL;
    while (n && (b[n - 1] == '\n' || b[n - 1] == '\r' || b[n - 1] == ' '))
        n--;
    b[n] = 0;
    st = es_command(ctl, names[idx], b);
    if (st)
        return st;
    _IO_SET_WRITE_NBYTES(ctp, got);
    return EOK;
}
static void disconnect(client *c) {
    if (c->fd >= 0) {
        select_detach(dpp, c->fd);
        close(c->fd);
    }
    memset(c, 0, sizeof(*c));
    c->fd = -1;
}
static int queue(client *c, const void *b, size_t n) {
    if (c->to) {
        memmove(c->tx, c->tx + c->to, c->tn - c->to);
        c->tn -= c->to;
        c->to = 0;
    }
    if (n > TX_CAP - c->tn) {
        disconnect(c);
        return -1;
    }
    memcpy(c->tx + c->tn, b, n);
    c->tn += n;
    return 0;
}
static void frame(client *c, int op, const void *p, size_t n) {
    unsigned char h[4] = {128 | op, 0};
    size_t hn = 2;
    if (n < 126)
        h[1] = n;
    else {
        h[1] = 126;
        h[2] = n >> 8;
        h[3] = n;
        hn = 4;
    }
    if (!queue(c, h, hn))
        queue(c, p, n);
}
static void textframe(client *c, const char *s) {
    frame(c, 1, s, strlen(s));
}
static void flush(client *c) {
    while (c->fd >= 0 && c->to < c->tn) {
        ssize_t n = send(c->fd, c->tx + c->to, c->tn - c->to, 0);
        if (n > 0)
            c->to += n;
        else {
            if (!n || (errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR))
                disconnect(c);
            return;
        }
    }
    if (c->fd >= 0 && c->to == c->tn) {
        c->to = c->tn = 0;
        if (c->closing)
            disconnect(c);
    }
}
/* Flat protocol objects only. Values are bounded; strings with escapes/control
 * chars are rejected. Unknown commands return an event, never shell execution. */
static const char *value(const char *j, const char *key) {
    char pat[64];
    snprintf(pat, sizeof(pat), "\"%s\"", key);
    const char *p = strstr(j, pat);
    if (!p)
        return NULL;
    p += strlen(pat);
    while (*p == ' ' || *p == '\t')
        p++;
    if (*p++ != ':')
        return NULL;
    while (*p == ' ' || *p == '\t')
        p++;
    return p;
}
static int stringval(const char *j, const char *k, char *out, size_t cap) {
    const char *p = value(j, k);
    if (!p || *p++ != '"')
        return 0;
    size_t n = 0;
    while (*p && *p != '"') {
        if ((unsigned char)*p < 32 || *p == '\\' || n + 1 >= cap)
            return 0;
        out[n++] = *p++;
    }
    if (*p != '"')
        return 0;
    out[n] = 0;
    return 1;
}
static void command(client *c, char *j) {
    char t[32], v[128];
    int err = EINVAL;
    if (!stringval(j, "t", t, sizeof(t)))
        goto done;
    if (!strcmp(t, "set")) {
        float s = ctl->cfg.speech_db, r = ctl->cfg.rest_db;
        const char *p = value(j, "g_voice_db"), *q = value(j, "g_rest_db");
        if (!p && !q)
            goto done;
        char *e;
        if (p) {
            s = strtof(p, &e);
            if (e == p || (*e != ',' && *e != '}' && *e != ' '))
                goto done;
        }
        if (q) {
            r = strtof(q, &e);
            if (e == q || (*e != ',' && *e != '}' && *e != ' '))
                goto done;
        }
        snprintf(v, sizeof(v), "speech=%g rest=%g", s, r);
        err = es_command(ctl, "mix", v);
    } else {
        const char *key = !strcmp(t, "preset")                           ? "name"
                          : !strcmp(t, "fit")                            ? "profile"
                          : !strcmp(t, "empathy")                        ? "mode"
                          : !strcmp(t, "chaos")                          ? "action"
                          : (!strcmp(t, "tracks") || !strcmp(t, "horn")) ? "value"
                                                                         : NULL;
        if (key && stringval(j, key, v, sizeof(v)))
            err = es_command(ctl, t, v);
    }
done:
    if (err)
        textframe(c, "{\"t\":\"event\",\"kind\":\"chaos\",\"msg\":\"Rejected invalid or "
                     "unavailable command\",\"ts\":0}");
    char stats[4096];
    es_stats(ctl, stats, sizeof(stats));
    textframe(c, stats);
}
static void consume(client *c, size_t n) {
    memmove(c->rx, c->rx + n, c->rn - n);
    c->rn -= n;
}
static void parse(client *c) {
    if (!c->ws) {
        c->rx[c->rn] = 0;
        char *end = strstr((char *)c->rx, "\r\n\r\n");
        if (!end)
            return;
        size_t n = end - (char *)c->rx + 4;
        char *req = (char *)c->rx;
        if (!local_request(req, end)) {
            const char *no =
                "HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n";
            queue(c, no, strlen(no));
            c->closing = 1;
            c->rn = 0;
            return;
        }
        if (!strncmp(req, "GET /ws HTTP/1.1\r\n", 18)) {
            char *key = NULL;
            for (char *p = strstr(req, "\r\n") + 2; p < end;) {
                char *next = strstr(p, "\r\n");
                if (!next)
                    break;
                if (!strncasecmp(p, "Sec-WebSocket-Key:", 18)) {
                    key = p + 18;
                    while (*key == ' ')
                        key++;
                    size_t z = next - key;
                    if (z != 24) {
                        disconnect(c);
                        return;
                    }
                    char k[25], a[29], h[256];
                    memcpy(k, key, z);
                    k[z] = 0;
                    ws_accept(k, a);
                    int hn = snprintf(
                        h, sizeof(h),
                        "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: "
                        "Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n",
                        a);
                    queue(c, h, hn);
                }
                p = next + 2;
            }
            if (!key) {
                disconnect(c);
                return;
            }
            c->ws = 1;
            consume(c, n);
            char stats[4096];
            es_stats(ctl, stats, sizeof(stats));
            textframe(c, stats);
        } else {
            if (!strncmp(req, "GET / HTTP/1.", 13) ||
                !strncmp(req, "GET /index.html HTTP/1.", 23)) {
                char h[256];
                int hn = snprintf(
                    h, sizeof(h),
                    "HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nCache-Control: "
                    "no-store\r\nX-Frame-Options: DENY\r\nReferrer-Policy: "
                    "no-referrer\r\nContent-Length: %zu\r\nConnection: close\r\n\r\n",
                    html_len);
                queue(c, h, hn);
                queue(c, html, html_len);
            } else if (!strncmp(req, "GET /stats HTTP/1.", 18)) {
                char h[256], s[4096];
                es_stats(ctl, s, sizeof(s));
                int hn =
                    snprintf(h, sizeof(h),
                             "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nCache-Control: "
                             "no-store\r\nContent-Length: %zu\r\nConnection: close\r\n\r\n",
                             strlen(s));
                queue(c, h, hn);
                queue(c, s, strlen(s));
            } else {
                const char *no =
                    "HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n";
                queue(c, no, strlen(no));
            }
            c->closing = 1;
            c->rn = 0;
            return;
        }
    }
    while (c->fd >= 0 && c->ws && c->rn >= 2) {
        unsigned char *p = c->rx;
        int op = p[0] & 15;
        if (!(p[0] & 128) || (p[0] & 112) || !(p[1] & 128)) {
            disconnect(c);
            return;
        }
        size_t n = p[1] & 127, h = 2;
        if (n == 127) {
            disconnect(c);
            return;
        }
        if (n == 126) {
            if (c->rn < 4)
                return;
            n = ((size_t)p[2] << 8) | p[3];
            h = 4;
        }
        if (n > 4096 || (op >= 8 && n > 125)) {
            disconnect(c);
            return;
        }
        if (c->rn < h + 4 + n)
            return;
        char payload[4097];
        for (size_t i = 0; i < n; i++)
            payload[i] = p[h + 4 + i] ^ p[h + i % 4];
        payload[n] = 0;
        consume(c, h + 4 + n);
        if (op == 1) {
            if (memchr(payload, 0, n) || payload[0] != '{' || payload[n - 1] != '}') {
                disconnect(c);
                return;
            }
            command(c, payload);
        } else if (op == 8) {
            frame(c, 8, payload, n);
            c->closing = 1;
            return;
        } else if (op == 9)
            frame(c, 10, payload, n);
        else if (op != 10) {
            disconnect(c);
            return;
        }
    }
}
static int ready(select_context_t *ctx, int fd, unsigned flags, void *handle) {
    (void)ctx;
    (void)flags;
    client *c = handle;
    for (int k = 0; k < 8 && c->fd >= 0; k++) {
        if (c->rn >= RX_CAP - 1) {
            disconnect(c);
            break;
        }
        ssize_t n = recv(fd, c->rx + c->rn, RX_CAP - 1 - c->rn, 0);
        if (n > 0) {
            c->rn += n;
            c->touched = es_now();
            parse(c);
        } else {
            if (!n || (errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR))
                disconnect(c);
            break;
        }
    }
    if (c->fd >= 0)
        flush(c);
    return 0;
}
static int accept_ready(select_context_t *ctx, int fd, unsigned flags, void *h) {
    (void)ctx;
    (void)flags;
    (void)h;
    for (int k = 0; k < CLIENTS; k++) {
        int f = accept(fd, 0, 0);
        if (f < 0)
            break;
        int i;
        for (i = 0; i < CLIENTS; i++)
            if (clients[i].fd < 0)
                break;
        if (i == CLIENTS) {
            close(f);
            continue;
        }
        client *c = &clients[i];
        memset(c, 0, sizeof(*c));
        c->fd = f;
        c->touched = es_now();
        es_nonblock(f);
        if (select_attach(dpp, 0, f, SELECT_FLAG_READ, ready, c) < 0)
            disconnect(c);
    }
    return 0;
}
static int tick(message_context_t *ctx, int code, unsigned flags, void *h) {
    (void)ctx;
    (void)code;
    (void)flags;
    (void)h;
    /* select() flushes writable clients, with a zero timeout, in this same dispatch
     * thread. QNX select_attach integrates read readiness with resource messages. */
    fd_set wf;
    FD_ZERO(&wf);
    int max = -1;
    for (int i = 0; i < CLIENTS; i++)
        if (clients[i].fd >= 0) {
            FD_SET(clients[i].fd, &wf);
            if (clients[i].fd > max)
                max = clients[i].fd;
        }
    struct timeval tv = {0, 0};
    if (max >= 0)
        select(max + 1, 0, &wf, 0, &tv);
    char s[4096];
    es_stats(ctl, s, sizeof(s));
    static uint64_t serial;
    uint64_t next = atomic_load(&ctl->event_serial);
    for (int i = 0; i < CLIENTS; i++) {
        client *c = &clients[i];
        if (c->fd < 0)
            continue;
        if (!c->ws && es_now() - c->touched > 10000000000ULL) {
            disconnect(c);
            continue;
        }
        if (c->ws) {
            textframe(c, s);
            if (next != serial)
                textframe(c, "{\"t\":\"event\",\"kind\":\"chaos\",\"msg\":\"Runtime action or AI "
                             "restart; exact outcome in guest logs\",\"ts\":0}");
        }
        if (c->fd >= 0 && FD_ISSET(c->fd, &wf))
            flush(c);
    }
    serial = next;
    return 0;
}
int main(int argc, char **argv) {
    es_setup(12, 0);
    shared_maps m = es_open(0, -1, -1, -1, -1);
    ctl = m.ctl;
    for (int i = 0; i < CLIENTS; i++)
        clients[i].fd = -1;
    FILE *f = fopen(argc > 1 ? argv[1] : "/data/earshot/index.html", "rb");
    if (!f)
        es_die("phone HTML");
    fseek(f, 0, SEEK_END);
    html_len = ftell(f);
    rewind(f);
    if (html_len > TX_CAP - 4096)
        es_die("HTML size");
    html = malloc(html_len + 1024);
    if (!html || fread(html, 1, html_len, f) != html_len)
        es_die("read HTML");
    fclose(f);
    html[html_len] = 0;
    char banner[512];
#ifdef STUB_AI
    const char *ainame = "STUB";
#else
    const char *ainame = "ONNX Runtime";
#endif
#ifdef STUB_PIPELINE
    const char *pipename = "passthrough STUB";
#else
    const char *pipename = "real DSP";
#endif
#ifdef STUB_SAFETY
    const char *safename = "STUB";
#else
    const char *safename = "real detector";
#endif
    int bn = snprintf(banner, sizeof(banner),
                      "<div style=\"padding:6px 10px;font:11px "
                      "system-ui;background:#142b36;color:#fff;text-align:center\">QNX live | AI: "
                      "%s | %s | safety: %s<br>Research prototype; simulated scenes</div>",
                      ainame, pipename, safename);
    char *body = strstr(html, "<body>");
    if (body) {
        size_t at = body - html + 6;
        memmove(html + at + bn, html + at, html_len - at + 1);
        memcpy(html + at, banner, bn);
        html_len += bn;
    }
    dpp = dispatch_create();
    if (!dpp)
        es_die("dispatch_create");
    resmgr_connect_funcs_t cf;
    resmgr_io_funcs_t io;
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &cf, _RESMGR_IO_NFUNCS, &io);
    cf.open = config_open;
    io.read = io_read_fn;
    io.read64 = io_read_fn;
    io.write = io_write_fn;
    io.write64 = io_write_fn;
    resmgr_attr_t ra = {.nparts_max = 1, .msg_max_size = 4096};
    for (int i = 0; i < 9; i++) {
        char path[64];
        snprintf(path, sizeof(path), "/dev/earshot%s%s", i ? "/" : "", names[i]);
        iofunc_attr_init(
            &attrs[i], i ? (S_IFCHR | ((i == 4 || i == 5) ? 0444 : 0644)) : (S_IFDIR | 0755), 0, 0);
        if (resmgr_attach(dpp, &ra, path, _FTYPE_ANY, i ? 0 : _RESMGR_FLAG_DIR, &cf, &io,
                          &attrs[i]) < 0)
            es_die(path);
    }
    int l = es_listener(7001);
    if (select_attach(dpp, 0, l, SELECT_FLAG_READ, accept_ready, 0) < 0)
        es_die("select_attach");
    int pc = pulse_attach(dpp, MSG_FLAG_ALLOC_PULSE, 0, tick, 0);
    if (pc < 0)
        es_die("pulse_attach");
    int co = message_connect(dpp, MSG_FLAG_SIDE_CHANNEL);
    if (co < 0)
        es_die("message_connect");
    struct sigevent ev;
    SIGEV_PULSE_INIT(&ev, co, 12, pc, 0);
    timer_t t;
    if (timer_create(CLOCK_MONOTONIC, &ev, &t) < 0)
        es_die("ctl timer");
    struct itimerspec its = {{0, 100000000}, {0, 100000000}};
    timer_settime(t, 0, &its, 0);
    dispatch_context_t *ctx = dispatch_context_alloc(dpp);
    if (!ctx)
        es_die("dispatch_context");
    fprintf(stderr,
            "/dev/earshot and HTTP/WebSocket :7001 ready (single dispatch/select thread)\n");
    for (;;) {
        ctx = dispatch_block(ctx);
        if (ctx)
            dispatch_handler(ctx);
    }
}

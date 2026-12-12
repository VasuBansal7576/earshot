#ifndef EARSHOT_LOCAL_HTTP_H
#define EARSHOT_LOCAL_HTTP_H
#include <string.h>
#include <strings.h>

/* A browser can send a WebSocket handshake even when it cannot read HTTP.
 * Accept browser requests only from the same loopback page. Non-browser
 * clients (including the optional phone relay) need no Origin header.
 * This protects the browser boundary. Local programs are trusted. */
static int local_request(const char *req, const char *end) {
    const char *line = strstr(req, "\r\n"), *host = NULL, *origin = NULL;
    size_t hlen = 0, olen = 0;
    if (!line || line >= end)
        return 0;
    while (line < end) {
        const char *p = line + 2;
        line = strstr(p, "\r\n");
        if (!line || line > end || *p == ' ' || *p == '\t')
            return 0;
        const char *sep = memchr(p, ':', line - p);
        if (!sep || sep == p || sep[-1] == ' ' || sep[-1] == '\t')
            return 0;
        const char *v = sep + 1;
        while (v < line && (*v == ' ' || *v == '\t'))
            v++;
        if (sep - p == 4 && !strncasecmp(p, "host", 4)) {
            if (host)
                return 0;
            host = v;
            hlen = line - v;
        } else if (sep - p == 6 && !strncasecmp(p, "origin", 6)) {
            if (origin)
                return 0;
            origin = v;
            olen = line - v;
        }
    }
    if (!host || hlen != 14 ||
        (strncasecmp(host, "localhost:", 10) && strncmp(host, "127.0.0.1:", 10)) ||
        (strncmp(host + 10, "7001", 4) && strncmp(host + 10, "7101", 4)))
        return 0;
    return !origin || (olen == 7 + hlen && !strncasecmp(origin, "http://", 7) &&
                       !strncasecmp(origin + 7, host, hlen));
}
#endif

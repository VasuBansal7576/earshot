/* Loopback front end only. LAN access goes through the temporary phone relay. */
#include <assert.h>
#include <stdio.h>
#include "../qnx/include/local_http.h"

static int allowed(const char *headers) {
    char text[1024];
    int n = snprintf(text, sizeof text, "GET / HTTP/1.1\r\n%s\r\n\r\n", headers);
    assert(n > 0 && (size_t)n < sizeof text);
    return local_request(text, text + n - 4);
}

int main(void) {
    assert(allowed("Host: localhost:7001"));
    assert(allowed("Host: 127.0.0.1:7001"));
    assert(!allowed("Host: 127.0.0.1:17001"));
    assert(!allowed("Host: 127.0.0.1:7001\r\nOrigin: http://127.0.0.1:17001"));
    assert(allowed("Host: 127.0.0.1:7101\r\nOrigin: http://127.0.0.1:7101"));
    assert(allowed("Origin:\thttp://localhost:7001\r\nhost: localhost:7001\r\nConnection: Upgrade"));
    assert(!allowed("Host: localhost:7001\r\nOrigin: null"));
    assert(!allowed("Host: localhost:7001\r\nOrigin: http://localhost:7101"));
    assert(!allowed("Host: other.invalid:7001"));
    assert(!allowed("Host: localhost:7001\r\nOrigin: http://example.invalid"));
    assert(!allowed("Host: localhost:7001\r\nHost: localhost:7001"));
    assert(!allowed("Host: localhost:7001\r\nOrigin: http://localhost:7001\r\nOrigin: null"));
    assert(!allowed("Origin: http://localhost:7001"));
    puts("PASS controller origin policy");
}

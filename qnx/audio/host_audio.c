/* A file-backed pair of QEMU D-Bus audio listeners.
 * Uses a private inherited Unix socket. It never opens an audio device,
 * connects to a system bus or exchanges data with the guest over the network. */
#include <gio/gio.h>
#include <glib-unix.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <unistd.h>

#define NAME "org.qemu.Display1.Audio"
#define PATH "/org/qemu/Display1/Audio"
#define IN_ARG(type) "<arg type='" type "' direction='in'/>"
#define VOICE IN_ARG("t")
#define INFO                                                                                       \
    "<property name='Interfaces' type='as' access='read'/>"                                        \
    "<method name='Init'>" VOICE IN_ARG("y") IN_ARG("b") IN_ARG("b") IN_ARG("u") IN_ARG("y")       \
        IN_ARG("u") IN_ARG("u") IN_ARG("b") "</method>"                                            \
                                            "<method name='SetEnabled'>" VOICE IN_ARG(             \
                                                "b") "</method>"                                   \
                                                     "<method name='SetVolume'>" VOICE IN_ARG("b") \
                                                         IN_ARG("ay") "</method>"                  \
                                                                      "<method name='Fini'>" VOICE \
                                                                      "</method>"

static const char spec[] =
    "<node><interface name='" NAME "OutListener'>" INFO "<method name='Write'>" VOICE IN_ARG(
        "ay") "</method></interface>"
              "<interface name='" NAME "InListener'>" INFO
              "<method name='Read'>" VOICE IN_ARG("t") "<arg type='ay' direction='out'/>"
                                                       "</method></interface></node>";

static GMainLoop *loop;
static GDBusConnection *display, *peers[2];
static GDBusNodeInfo *types;
static gsize source_size, cursor, returned;
static gint64 enabled_us;
static guint64 delivered;
static char *source;
static FILE *output, *trace;
static gboolean initialized[2], armed;

static void fail(const char *what, GError *error) {
    fprintf(stderr, "%s: %s\n", what, error ? error->message : "invalid stream");
    exit(2);
}

static GDBusConnection *client(int fd, gboolean defer) {
    GError *e = NULL;
    GSocket *socket = g_socket_new_from_fd(fd, &e);
    if (!socket)
        fail("audio socket", e);
    GSocketConnection *channel = g_socket_connection_factory_create_connection(socket);
    g_object_unref(socket);
    GDBusConnectionFlags flags = G_DBUS_CONNECTION_FLAGS_AUTHENTICATION_CLIENT;
    if (defer)
        flags |= G_DBUS_CONNECTION_FLAGS_DELAY_MESSAGE_PROCESSING;
    GDBusConnection *c =
        g_dbus_connection_new_sync(G_IO_STREAM(channel), NULL, flags, NULL, NULL, &e);
    if (!c)
        fail("peer handshake", e);
    g_object_unref(channel);
    g_dbus_connection_set_exit_on_close(c, FALSE);
    return c;
}

static GVariant *metadata(GDBusConnection *c, const char *sender, const char *path,
                          const char *interface, const char *property, GError **error, void *info) {
    (void)c;
    (void)sender;
    (void)path;
    (void)interface;
    (void)error;
    (void)info;
    return !strcmp(property, "Interfaces") ? g_variant_new_strv(NULL, 0) : NULL;
}

static void record_event(const char *name, gsize bytes) {
    if (fprintf(trace, "%" G_GINT64_FORMAT ",%s,%zu,%zu,%zu,%d\n", g_get_monotonic_time(), name,
                bytes, cursor, returned, armed) < 0)
        fail("listener log", NULL);
}

static void dispatch(GDBusConnection *c, const char *sender, const char *path,
                     const char *interface, const char *method, GVariant *args,
                     GDBusMethodInvocation *call, void *info) {
    (void)c;
    (void)sender;
    (void)path;
    (void)interface;
    int input = GPOINTER_TO_INT(info);
    GVariant *reply = NULL;
    if (!strcmp(method, "Init")) {
        guint64 id;
        guint8 bits, channels;
        gboolean sign, floating, be;
        guint32 rate, frame, per_second;
        g_variant_get(args, "(tybbuyuub)", &id, &bits, &sign, &floating, &rate, &channels, &frame,
                      &per_second, &be);
        fprintf(stderr, "%s: %u Hz, %u x %u bits, frame %u, %u B/s\n", input ? "input" : "output",
                rate, channels, bits, frame, per_second);
        if (bits != 16 || channels != 2 || !sign || floating || be || rate != 16000 || frame != 4 ||
            per_second != 64000)
            fail("expected stereo S16LE at 16 kHz", NULL);
        initialized[input] = TRUE;
        record_event(input ? "in_init" : "out_init", 0);
    } else if (!strcmp(method, "SetEnabled")) {
        gboolean on;
        g_variant_get_child(args, 1, "b", &on);
        if (input && on) {
            enabled_us = g_get_monotonic_time();
            delivered = 0;
        }
        record_event(input ? (on ? "in_on" : "in_off") : (on ? "out_on" : "out_off"), 0);
    } else if (!strcmp(method, "Fini")) {
        initialized[input] = FALSE;
        record_event(input ? "in_closed" : "out_closed", 0);
    } else if (!strcmp(method, "Read")) {
        guint64 request;
        g_variant_get_child(args, 1, "t", &request);
        if (!initialized[1] || request > 1048576 || request % 4)
            fail("capture size", NULL);
        /* QEMU requests its entire free FIFO, sometimes several times per
         * period. Only return samples a 16 kHz clock could have produced. */
        if (!enabled_us)
            fail("capture before enable", NULL);
        guint64 due = (guint64)(g_get_monotonic_time() - enabled_us) * 16000 / 1000000;
        guint64 frames = MIN(request / 4, due - delivered);
        delivered += frames;
        request = frames * 4;
        guint8 *block = g_malloc0(MAX((gsize)request, (gsize)1));
        if (armed) {
            gsize n = MIN((gsize)request, source_size - cursor);
            if (n)
                memcpy(block, source + cursor, n);
            cursor += n;
        }
        GVariant *bytes = g_variant_new_from_data(G_VARIANT_TYPE("ay"), block, (gsize)request, TRUE,
                                                  g_free, block);
        reply = g_variant_new("(@ay)", bytes);
        record_event("read", (gsize)request);
    } else if (!strcmp(method, "Write")) {
        GVariant *payload = g_variant_get_child_value(args, 1);
        gsize n;
        const void *bytes = g_variant_get_fixed_array(payload, &n, 1);
        if (!initialized[0] || n % 4 || n > 1048576 || returned > 64000 * 1200 ||
            fwrite(bytes, 1, n, output) != n)
            fail("playback write", NULL);
        g_variant_unref(payload);
        returned += n;
        record_event("write", n);
    }
    g_dbus_method_invocation_return_value(call, reply);
}

static const GDBusInterfaceVTable delegate = {.method_call = dispatch, .get_property = metadata};

static void connect_stream(int input) {
    int pair[2];
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, pair))
        fail("socket pair", NULL);
    GError *e = NULL;
    GUnixFDList *list = g_unix_fd_list_new();
    int index = g_unix_fd_list_append(list, pair[1], &e);
    if (index < 0)
        fail("passing listener", e);
    close(pair[1]);
    GVariant *res = g_dbus_connection_call_with_unix_fd_list_sync(
        display, NULL, PATH, NAME, input ? "RegisterInListener" : "RegisterOutListener",
        g_variant_new("(h)", index), G_VARIANT_TYPE_UNIT, G_DBUS_CALL_FLAGS_NONE, 5000, list, NULL,
        NULL, &e);
    if (!res)
        fail("register audio peer", e);
    g_variant_unref(res);
    g_object_unref(list);
    GDBusConnection *ch = client(pair[0], TRUE);
    if (!g_dbus_connection_register_object(ch, input ? PATH "InListener" : PATH "OutListener",
                                           types->interfaces[input], &delegate,
                                           GINT_TO_POINTER(input), NULL, &e))
        fail("export listener", e);
    peers[input] = ch;
    g_dbus_connection_start_message_processing(ch);
}

static gboolean end_loop(void *unused) {
    (void)unused;
    g_main_loop_quit(loop);
    return G_SOURCE_REMOVE;
}

static gboolean start_input(void *unused) {
    (void)unused;
    connect_stream(1);
    puts("READY");
    fflush(stdout);
    return G_SOURCE_REMOVE;
}

static gboolean arm(void *unused) {
    (void)unused;
    armed = TRUE;
    record_event("armed", 0);
    puts("ARMED");
    fflush(stdout);
    return G_SOURCE_CONTINUE;
}

int main(int argc, char **argv) {
    if (argc != 5) {
        fprintf(stderr, "usage: host-audio SOCKET_FD input.s16 output.s16 host.csv\n");
        return 2;
    }
    GError *e = NULL;
    if (!g_file_get_contents(argv[2], &source, &source_size, &e))
        fail("read source", e);
    if (!source_size || source_size % 4 || source_size > 64000 * 1200)
        fail("expected stereo S16LE", NULL);
    output = fopen(argv[3], "wbx");
    trace = fopen(argv[4], "wx");
    if (!output || !trace)
        fail("need two new recording paths", NULL);
    fputs("host_us,op,bytes,source_bytes,output_bytes,armed\n", trace);
    types = g_dbus_node_info_new_for_xml(spec, &e);
    if (!types)
        fail("introspection schema", e);
    loop = g_main_loop_new(NULL, FALSE);
    g_unix_signal_add(SIGTERM, end_loop, NULL);
    g_unix_signal_add(SIGINT, end_loop, NULL);
    g_unix_signal_add(SIGUSR1, arm, NULL);
    display = client(atoi(argv[1]), FALSE);
    connect_stream(0);
    /* Allow QEMU's first peer to read the exported properties before it
     * enters the second registration handshake. */
    g_timeout_add(150, start_input, NULL);
    g_main_loop_run(loop);
    if (fclose(output) || fclose(trace))
        return 3;
    fprintf(stderr, "source %zu of %zu bytes, output %zu bytes\n", cursor, source_size, returned);
    for (int i = 0; i < 2; i++)
        if (peers[i])
            g_object_unref(peers[i]);
    g_object_unref(display);
    g_dbus_node_info_unref(types);
    g_main_loop_unref(loop);
    g_free(source);
    return 0;
}

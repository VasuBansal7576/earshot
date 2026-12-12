#ifndef EARSHOT_VIRTIO_SND_H
#define EARSHOT_VIRTIO_SND_H

#include <stdint.h>

enum { SND_FRAMES = 96, SND_SAMPLES = 2 * SND_FRAMES, SND_PERIODS = 8 };
typedef struct {
    int16_t audio[SND_SAMPLES];
} pcm_period;

typedef struct {
    unsigned version, rate, channels;
    unsigned capture, playback, events, xruns;
    unsigned capture_latency_bytes, playback_latency_bytes;
} device_stats;

/* One owner and one device, on QEMU virt with three existing MMIO devices.
 * Explicit setup. No hardware discovery outside this synthetic machine. */
void snd_open(void);
void snd_start(void);
void snd_poll(void);
int snd_read(pcm_period *out);
int snd_write(const pcm_period *in);
unsigned snd_outstanding(void);
void snd_stop(void);
device_stats snd_counts(void);
#endif

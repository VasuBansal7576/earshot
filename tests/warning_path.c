/* Test the shipping singleton adapter, including independently rejected AI
 * estimates, both ears and tone-only devices without second harmonics. */
#include "../core/adapter.h"
#include "../core/common.h"
#include "../core/limiter.h"
extern void pipeline_new_stream(void);
#include <stdio.h>
#include <string.h>

static int failures;

static void pattern(double pitch, int pulses, int expected, int max_open) {
  float x[192];
  int first = -1, classified = 0;
  safety_init();
  for (int b = 0; b < 870; b++) {
    for (int i = 0; i < 96; i++) {
      int k = b * 96 + i;
      double t = k / 16000.;
      int on = pulses == 3   ? (t < 2.5 && k % 16000 < 8000)
               : pulses == 4 ? (t < .8 && k % 3200 < 1600)
                             : 1;
      double a = on ? .06 : 0;
      double phase = 2 * ES_PI * (t * pitch + (pulses == 1 ? 310 * t * t : 0));
      x[i * 2] = (float)(a * sin(phase));
      x[i * 2 + 1] = (float)(.6 * a * sin(phase + .45));
    }
    int cls = safety_process(x);
    if (cls && first < 0)
      first = (b + 1) * 6;
    if (cls == expected && cls)
      classified = cls;
  }
  printf("%.0fHz x%d first=%dms class=%d expected=%d\n", pitch, pulses, first,
         classified, expected);
  failures += expected
                  ? (first < 0 || first > max_open || classified != expected)
                  : first >= 0;
}

static void cancellation(void) {
  pipeline_cfg config = {0, -120, -6, "normal"};
  pipeline_stats st;
  pipeline_init(&config);
  float raw[192], voice[96], y[192];
  double power = 0, emitted = 0;
  for (int b = 0; b < 360; b++) {
    for (int i = 0; i < 96; i++) {
      double t = (b * 96 + i) / 16000.;
      raw[2 * i] = raw[2 * i + 1] = (float)(.05 * sin(2 * ES_PI * 1000 * t));
      voice[i] = (float)(-raw[2 * i] / es_gain(-12));
    }
    pipeline_process(raw, voice, 2, b >= 300 ? 1 : 0, y, &st);
    for (int i = 0; i < 192; i++) {
      if (!isfinite(y[i]) || fabs(y[i]) > es_gain(-6))
        failures++;
      if (b > 303) {
        power += raw[i] * raw[i];
        emitted += y[i] * y[i];
      }
    }
  }
  printf("Opposite-phase AI during override, energy ratio %.7f\n",
         emitted / power);
  failures += emitted < power * .99999 || emitted > power * 2.00001;
}
static void protection(void) {
  float x[192], y[192], ref[192], ai[96];
  pipeline_stats st;
  int prior = failures;
  for (int k = 0; k < 4; k++) {
    const char *profiles[] = {"normal", "moderate", "sloping", "mild"};
    pipeline_cfg cfg = {12, -120, -6, ""};
    strcpy(cfg.fit_profile, profiles[k]);
    pipeline_init(&cfg);
    for (int i = 0; i < 96; i++) {
      ai[i] = (i % 2 ? 1 : -1) * 10.f;
      x[i * 2] = .04f;
      x[i * 2 + 1] = -.08f;
    }
    for (int b = 0; b < 200; b++)
      pipeline_process(x, ai, 2, 0, y, &st);
    for (int b = 0; b < 50; b++) {
      pipeline_process(x, ai, 2, 1, y, &st);
      if (!b)
        continue;
      for (int i = 0; i < 96; i++) {
        failures += fabsf(y[i * 2 + 1] + 2 * y[i * 2]) > 1e-6f;
        failures += y[i * 2] < .03999f || y[i * 2] > .0566f;
      }
    }
    if (!k)
      memcpy(ref, y, sizeof(y));
    else
      failures += memcmp(ref, y, sizeof(y)) != 0;
    pipeline_process(x, ai, 2, 6, y, &st);
    failures += st.safety_class != 6 || memcmp(x, y, sizeof(y)) != 0;
    pipeline_new_stream();
    memset(x, 0, sizeof(x));
    for (int b = 0; b < 6; b++) {
      pipeline_process(x, NULL, 0, 0, y, &st);
      for (int i = 0; i < 192; i++)
        failures += y[i] != 0;
    }
  }
  printf("Isolated stereo override, missing monitor and clean session "
         "failures=%d\n",
         failures - prior);
}
static void drive(void) {
  Limiter l;
  limiter_init(&l, es_gain(-6), 3, .1);
  unsigned seed = 42;
  int prior = failures;
  double peak = 0, highest = 0;
  float x[192], y[192];
  for (int b = 0; b < 10000; b++) {
    for (int i = 0; i < 96; i++) {
      seed = 1664525u * seed + 1013904223u;
      x[i * 2] = (float)((seed / 2147483648. - 1) * (b % 2 ? 1 : 100));
      x[i * 2 + 1] = -.5f * x[i * 2];
    }
    double before = l.command_gain_db;
    limiter_cue(&l, x, y, b % 61 ? 12 : 0);
    highest = fmax(highest, l.command_gain_db - before);
    failures +=
        l.command_gain_db > 3 || l.command_gain_db - before > .100000001;
    for (int i = 0; i < 96; i++) {
      failures += !isfinite(y[i * 2]) || fabs(y[i * 2]) > l.ceiling;
      failures += y[i * 2 + 1] != -.5f * y[i * 2];
      peak = fmax(peak, fabs(y[i * 2]));
    }
  }
  x[1] = NAN;
  limiter_cue(&l, x, y, 3);
  for (int i = 0; i < 192; i++)
    failures += y[i] != 0;
  printf("Cue limiter attacks=10000 max_dBFS=%.6f max_rise=%.6f failures=%d\n",
         es_db(peak), highest, failures - prior);
}
int main(void) {
  pattern(520, 3, 2, 1400);
  pattern(520, 4, 3, 900);
  pattern(500, 4, 3, 900);
  pattern(545, 3, 2, 1400);
  pattern(520, 0, 0, 0); /* a steady note is not a cadence */
  pattern(3100, 3, 2, 60);
  pattern(3100, 4, 3, 60);
  pattern(680, 1, 1, 420);
  cancellation();
  protection();
  drive();
  return failures != 0;
}

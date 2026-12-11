#include "safety.h"
#include <assert.h>
#include <stdio.h>
/* Direct historical-window oracle for the new rolling-count optimization. */
static void check_note_windows(const Safety *s) {
    for (int k = 0; k < 24; k++) {
        unsigned before = 0, middle = 0, now = 0;
        for (unsigned j = 102; j <= 122; j++)
            before += s->ridges[(s->track_pos + 127 - j) % 128][k];
        for (unsigned j = 50; j <= 70; j++)
            middle += s->ridges[(s->track_pos + 127 - j) % 128][k];
        for (unsigned j = 1; j <= 13; j++)
            now += s->ridges[(s->track_pos + 127 - j) % 128][k];
        assert(before == s->ridge_before[k] && middle == s->ridge_middle[k] &&
               now == s->ridge_now[k]);
    }
}
int main(void) {
    Safety s;
    safety_state_init(&s, 0);
    float in[192];
    double phase = 0;
    int hit = 0;
    double first_siren = 0, first_smoke = 0, first_co = 0;
    for (int b = 0; b < 1000; b++) {
        for (int i = 0; i < 96; i++) {
            double t = (b * 96 + i) / 16000.0, f = 1000 + 400 * sin(2 * ES_PI * 2.8 * t);
            phase += 2 * ES_PI * f / 16000;
            in[2 * i] = in[2 * i + 1] = (float)(.2 * sin(phase));
        }
        SafetyResult r = safety_state_process(&s, in);
        check_note_windows(&s);
        if (!hit && r.active && r.class_id == SAFETY_SIREN) {
            first_siren = (b + 1) * .006;
            assert(s.provisional);
        }
        hit |= r.active && r.class_id == SAFETY_SIREN;
    }
    assert(hit);
    for (int i = 0; i < 192; i++)
        in[i] = 0;
    for (int b = 0; b < 700; b++)
        safety_state_process(&s, in);
    assert(s.hold == 0);
    safety_state_init(&s, 0);
    hit = 0;
    for (int b = 0; b < 1000; b++) {
        for (int i = 0; i < 96; i++) {
            double t = (b * 96 + i) / 16000.0, u = fmod(t, 4);
            int on = u < .5 || (u >= 1 && u < 1.5) || (u >= 2 && u < 2.5);
            in[2 * i] = in[2 * i + 1] = (float)(on * .2 * sin(2 * ES_PI * 3100 * t));
        }
        SafetyResult r = safety_state_process(&s, in);
        check_note_windows(&s);
        if (!hit && r.active && r.class_id == SAFETY_SMOKE_T3) {
            first_smoke = (b + 1) * .006;
            assert(s.provisional);
        }
        hit |= r.active && r.class_id == SAFETY_SMOKE_T3;
    }
    assert(hit);
    safety_state_init(&s, 0);
    hit = 0;
    for (int b = 0; b < 500; b++) {
        for (int i = 0; i < 96; i++) {
            double t = (b * 96 + i) / 16000.0;
            int on = t < .7 && fmod(t, .2) < .1;
            in[2 * i] = in[2 * i + 1] = (float)(on * .2 * sin(2 * ES_PI * 3100 * t));
        }
        SafetyResult r = safety_state_process(&s, in);
        check_note_windows(&s);
        if (!hit && r.active && r.class_id == SAFETY_CO_T4)
            first_co = (b + 1) * .006;
        hit |= r.active && r.class_id == SAFETY_CO_T4;
    }
    assert(hit);
    /* Optional horn, plus a fixed-pitch nonalarm decoy. */
    safety_state_init(&s, 1);
    hit = 0;
    for (int b = 0; b < 100; b++) {
        for (int i = 0; i < 96; i++) {
            double t = (b * 96 + i) / 16000.0;
            in[2 * i] = in[2 * i + 1] =
                (float)(.2 * sin(2 * ES_PI * 440 * t) + .12 * sin(2 * ES_PI * 880 * t));
        }
        SafetyResult r = safety_state_process(&s, in);
        check_note_windows(&s);
        hit |= r.class_id == SAFETY_HORN;
    }
    assert(hit);
    safety_state_init(&s, 0);
    for (int b = 0; b < 1000; b++) {
        for (int i = 0; i < 96; i++) {
            double t = (b * 96 + i) / 16000.0;
            in[2 * i] = in[2 * i + 1] = (float)(.2 * sin(2 * ES_PI * 1000 * t));
        }
        assert(!safety_state_process(&s, in).active);
    }
    assert(first_siren <= 1.0 && first_smoke <= 1.6 && first_co <= .95);
    printf("safety fast clean first_siren_s=%.3f first_T3_s=%.3f first_T4_s=%.3f\n", first_siren,
           first_smoke, first_co);
    printf(
        "safety PASS clean_siren_T3_T4_horn=detected fixed_tone_decoy=rejected hold_expiry=pass\n");
    return 0;
}

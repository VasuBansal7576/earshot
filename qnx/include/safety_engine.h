#ifndef EARSHOT_SAFETY_ENGINE_H
#define EARSHOT_SAFETY_ENGINE_H
/* Class 0 none, 1 siren, 2 smoke, 3 CO, 4 horn. Raw stereo, 16 kHz.
 * Real engine owns its 2-second detection hold; runtime does not extend it. */
void safety_init(void);
int safety_process(const float in_stereo_interleaved[192]);
#endif

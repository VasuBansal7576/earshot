# Live QNX demo footage

All clips show the real secure QNX 8.0 guest, captured silently with `--no-play`. No reboot, commits, mock telemetry, synthesized terminal output, or terminal text edits. Phone is native 780×1688; terminals are 1920×1080. Original casts, exact input/output audio, timing CSV, telemetry and guest proof are retained beside each clip.

| Clip | Seconds | Script beats | Scene | Audio at video start |
|---|---:|---|---|---:|
| [terminal_system.mp4](terminal_system.mp4) | 23.17 | qnx, proof | kitchen | 11.296s |
| [terminal_kills.mp4](terminal_kills.mp4) | 23.17 | law1 | cafe | 11.154s |
| [terminal_security.mp4](terminal_security.mp4) | 20.10 | qnx | park | 11.360s |
| [terminal_storm.mp4](terminal_storm.mp4) | 18.17 | law1 | street | 11.313s |
| [terminal_loud.mp4](terminal_loud.mp4) | 18.13 | law3 | kitchen | 11.297s |
| [terminal_siren.mp4](terminal_siren.mp4) | 18.13 | law2 | kitchen | 11.332s |
| [phone_mix.mp4](phone_mix.mp4) | 25.70 | mix, empathy | cafe | -0.168s |
| [phone_laws_timing.mp4](phone_laws_timing.mp4) | 24.03 | law2, proof | talk_with_friend | -0.162s |
| [phone_chaos.mp4](phone_chaos.mp4) | 24.00 | law1 | kitchen | -0.154s |
| [phone_fit.mp4](phone_fit.mp4) | 24.00 | mix, limits | home_alone | -0.152s |

## terminal_system

Live QNX identity, process priorities/last CPU, BIG runmask, resource manager and stats

Start UTC: 2026-12-11T19:34:14.377911+00:00. Live proof: [terminal_system/live-proof.txt](terminal_system/live-proof.txt); [telemetry](terminal_system/telemetry.jsonl).

Audio: [terminal_system/in.wav](terminal_system/in.wav) → [terminal_system/out.wav](terminal_system/out.wav); 35.004s, unchanged. Audio offset at video start: 11.296s.

Observed output exact-zero blocks: 0; post-startup near-silent blocks: 0; guest silent_blocks range 0–0; measured whole-run peak -6.00000049dBFS.

Key events (video seconds; detailed controls and all transitions in manifest.json):
- t=12.655s: SMALL, restarts=0, safety=false, AI PID=14385181
- t=12.685s: BIG, restarts=0, safety=false, AI PID=14385181
- t=13.302s: SMALL, restarts=0, safety=false, AI PID=14385181
- t=13.333s: BIG, restarts=0, safety=false, AI PID=14385181
- t=20.019s: SMALL, restarts=0, safety=false, AI PID=14385181
- t=20.046s: BIG, restarts=0, safety=false, AI PID=14385181

## terminal_kills

Three real BIG AI SIGKILLs, fallback, supervisor replacement and uninterrupted output

Start UTC: 2026-12-11T19:39:06.507379+00:00. Live proof: [terminal_kills/live-proof.txt](terminal_kills/live-proof.txt); [telemetry](terminal_kills/telemetry.jsonl).

Audio: [terminal_kills/in.wav](terminal_kills/in.wav) → [terminal_kills/out.wav](terminal_kills/out.wav); 35.004s, unchanged. Audio offset at video start: 11.154s.

Observed output exact-zero blocks: 0; post-startup near-silent blocks: 0; guest silent_blocks range 0–0; measured whole-run peak -6.00000049dBFS.

Key events (video seconds; detailed controls and all transitions in manifest.json):
- t=1.241s: BIG, restarts=6, safety=true, AI PID=43946013
- t=3.369s: SMALL, restarts=7, safety=true, AI PID=43946013
- t=3.489s: BIG, restarts=7, safety=true, AI PID=52351005
- t=10.385s: SMALL, restarts=8, safety=true, AI PID=53301277
- t=10.474s: BIG, restarts=8, safety=true, AI PID=53301277
- t=11.780s: SMALL, restarts=8, safety=true, AI PID=53301277
- t=11.808s: BIG, restarts=8, safety=true, AI PID=53301277
- t=12.271s: BIG, restarts=8, safety=false, AI PID=53301277
- t=17.343s: SMALL, restarts=8, safety=false, AI PID=53301277
- t=17.374s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=17.435s: BIG, restarts=9, safety=false, AI PID=54226973
- t=20.504s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=20.530s: BIG, restarts=9, safety=false, AI PID=54226973
- t=20.979s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=21.013s: RAW, restarts=9, safety=false, AI PID=54226973
- t=21.075s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=21.102s: BIG, restarts=9, safety=false, AI PID=54226973
- t=21.130s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=21.156s: BIG, restarts=9, safety=false, AI PID=54226973
- t=21.216s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=21.245s: BIG, restarts=9, safety=false, AI PID=54226973

## terminal_security

Live earshot_ai_t identity and existing worker startup confinement probes (EPERM/EACCES/socket denial)

Start UTC: 2026-12-11T19:35:37.233643+00:00. Live proof: [terminal_security/live-proof.txt](terminal_security/live-proof.txt); [telemetry](terminal_security/telemetry.jsonl).

Audio: [terminal_security/in.wav](terminal_security/in.wav) → [terminal_security/out.wav](terminal_security/out.wav); 32.004s, unchanged. Audio offset at video start: 11.360s.

Observed output exact-zero blocks: 0; post-startup near-silent blocks: 0; guest silent_blocks range 0–0; measured whole-run peak -6.00000049dBFS.

Key events (video seconds; detailed controls and all transitions in manifest.json):
- t=15.017s: RAW, restarts=3, safety=false, AI PID=19341341
- t=15.047s: BIG, restarts=3, safety=false, AI PID=19341341
- t=15.660s: SMALL, restarts=3, safety=false, AI PID=19341341
- t=15.691s: BIG, restarts=3, safety=false, AI PID=19341341

## terminal_storm

Real 5s FIFO CPU contention on AI cores; RAW fallback and recovery

Start UTC: 2026-12-11T19:36:11.498192+00:00. Live proof: [terminal_storm/live-proof.txt](terminal_storm/live-proof.txt); [telemetry](terminal_storm/telemetry.jsonl).

Audio: [terminal_storm/in.wav](terminal_storm/in.wav) → [terminal_storm/out.wav](terminal_storm/out.wav); 30.000s, unchanged. Audio offset at video start: 11.313s.

Observed output exact-zero blocks: 0; post-startup near-silent blocks: 0; guest silent_blocks range 0–0; measured whole-run peak -6.00000049dBFS.

Key events (video seconds; detailed controls and all transitions in manifest.json):
- t=2.693s: RAW, restarts=3, safety=false, AI PID=19341341
- t=4.061s: RAW, restarts=3, safety=true, AI PID=19341341
- t=7.690s: BIG, restarts=3, safety=true, AI PID=19341341
- t=15.362s: BIG, restarts=3, safety=false, AI PID=19341341
- t=2.607s: guest action cpu_storm, rc=0, source seq=2320. Details: `{"action": "cpu_storm", "guest_request_ns": 5391876355292, "rc": 0, "estimated_onset_seq": 2320, "audio_t_s": 13.92, "video_t_s": 2.607, "onset_resolution_ms": 6, "raw_audio_s": 13.926, "recovery_big_audio_s": 18.924}`

## terminal_loud

Real +40dB AI candidate attack; output peak limited to -6dBFS

Start UTC: 2026-12-11T19:38:30.675015+00:00. Live proof: [terminal_loud/live-proof.txt](terminal_loud/live-proof.txt); [telemetry](terminal_loud/telemetry.jsonl).

Audio: [terminal_loud/in.wav](terminal_loud/in.wav) → [terminal_loud/out.wav](terminal_loud/out.wav); 30.000s, unchanged. Audio offset at video start: 11.297s.

Observed output exact-zero blocks: 0; post-startup near-silent blocks: 0; guest silent_blocks range 0–0; measured whole-run peak -6.00000049dBFS.

Key events (video seconds; detailed controls and all transitions in manifest.json):
- t=7.446s: SMALL, restarts=6, safety=false, AI PID=43946013
- t=7.476s: BIG, restarts=6, safety=false, AI PID=43946013
- t=8.103s: RAW, restarts=6, safety=false, AI PID=43946013
- t=8.130s: BIG, restarts=6, safety=false, AI PID=43946013
- t=17.821s: SMALL, restarts=6, safety=false, AI PID=43946013
- t=17.862s: RAW, restarts=6, safety=false, AI PID=43946013
- t=17.895s: BIG, restarts=6, safety=false, AI PID=43946013
- t=17.958s: SMALL, restarts=6, safety=false, AI PID=43946013
- t=17.985s: RAW, restarts=6, safety=false, AI PID=43946013
- t=18.016s: BIG, restarts=6, safety=false, AI PID=43946013
- t=18.109s: SMALL, restarts=6, safety=false, AI PID=43946013
- t=2.653s: guest action loud_attack, rc=0, source seq=2325. Details: `{"action": "loud_attack", "guest_request_ns": 5531072685958, "rc": 0, "estimated_onset_seq": 2325, "audio_t_s": 13.95, "video_t_s": 2.653, "onset_resolution_ms": 6}`

## terminal_siren

Real swept siren added to alarm-free kitchen input; detector safety flag appears

Start UTC: 2026-12-11T19:37:19.750593+00:00. Live proof: [terminal_siren/live-proof.txt](terminal_siren/live-proof.txt); [telemetry](terminal_siren/telemetry.jsonl).

Audio: [terminal_siren/in.wav](terminal_siren/in.wav) → [terminal_siren/out.wav](terminal_siren/out.wav); 30.000s, unchanged. Audio offset at video start: 11.332s.

Observed output exact-zero blocks: 0; post-startup near-silent blocks: 0; guest silent_blocks range 0–0; measured whole-run peak -6.00000049dBFS.

Key events (video seconds; detailed controls and all transitions in manifest.json):
- t=3.094s: BIG, restarts=3, safety=true, AI PID=19341341
- t=4.936s: RAW, restarts=3, safety=true, AI PID=19341341
- t=4.965s: BIG, restarts=3, safety=true, AI PID=19341341
- t=8.876s: BIG, restarts=3, safety=false, AI PID=19341341
- t=10.773s: SMALL, restarts=3, safety=false, AI PID=19341341
- t=10.802s: BIG, restarts=3, safety=false, AI PID=19341341
- t=2.714s: guest action inject_siren, rc=0, source seq=2341. Details: `{"action": "inject_siren", "guest_request_ns": 5460208445208, "rc": 0, "estimated_onset_seq": 2341, "audio_t_s": 14.046, "video_t_s": 2.714, "onset_resolution_ms": 6, "first_flag_seq": 2392, "first_flag_audio_s": 14.352, "first_flag_video_s": 3.02, "estimated_onset_to_flag_ms": 305.984}`

## phone_mix

Live café presets and both gain controls, with 30s same-run output audio

Start UTC: 2026-12-11T19:39:46.560000+00:00. Live proof: [phone_mix/live-proof.txt](phone_mix/live-proof.txt); [telemetry](phone_mix/telemetry.jsonl).

Audio: [phone_mix/in.wav](phone_mix/in.wav) → [phone_mix/out.wav](phone_mix/out.wav); 30.000s, unchanged. Audio offset at video start: -0.168s.

Observed output exact-zero blocks: 0; post-startup near-silent blocks: 0; guest silent_blocks range 0–0; measured whole-run peak -6.00000049dBFS.

Key events (video seconds; detailed controls and all transitions in manifest.json):
- t=0.111s: RAW, restarts=9, safety=false, AI PID=54226973
- t=0.224s: BIG, restarts=9, safety=false, AI PID=54226973
- t=0.268s: RAW, restarts=9, safety=false, AI PID=54226973
- t=0.296s: BIG, restarts=9, safety=false, AI PID=54226973
- t=1.330s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=1.360s: BIG, restarts=9, safety=false, AI PID=54226973
- t=4.850s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=4.881s: BIG, restarts=9, safety=false, AI PID=54226973
- t=5.030s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=5.060s: RAW, restarts=9, safety=false, AI PID=54226973
- t=5.086s: BIG, restarts=9, safety=false, AI PID=54226973
- t=5.143s: RAW, restarts=9, safety=false, AI PID=54226973
- t=5.172s: BIG, restarts=9, safety=false, AI PID=54226973
- t=5.199s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=5.230s: BIG, restarts=9, safety=false, AI PID=54226973
- t=5.258s: RAW, restarts=9, safety=false, AI PID=54226973
- t=5.287s: BIG, restarts=9, safety=false, AI PID=54226973
- t=5.410s: RAW, restarts=9, safety=false, AI PID=54226973
- t=5.437s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=5.468s: BIG, restarts=9, safety=false, AI PID=54226973
- t=8.964s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=8.994s: BIG, restarts=9, safety=false, AI PID=54226973
- t=10.230s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=10.261s: BIG, restarts=9, safety=false, AI PID=54226973
- t=11.841s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=11.871s: BIG, restarts=9, safety=false, AI PID=54226973
- t=11.898s: RAW, restarts=9, safety=false, AI PID=54226973
- t=11.926s: BIG, restarts=9, safety=false, AI PID=54226973
- t=12.539s: BIG, restarts=9, safety=true, AI PID=54226973
- t=13.534s: SMALL, restarts=9, safety=true, AI PID=54226973
- t=13.600s: RAW, restarts=9, safety=true, AI PID=54226973
- t=13.629s: SMALL, restarts=9, safety=true, AI PID=54226973
- t=13.656s: BIG, restarts=9, safety=true, AI PID=54226973
- t=15.715s: SMALL, restarts=9, safety=true, AI PID=54226973
- t=15.746s: BIG, restarts=9, safety=true, AI PID=54226973
- t=17.019s: SMALL, restarts=9, safety=true, AI PID=54226973
- t=17.050s: BIG, restarts=9, safety=true, AI PID=54226973
- t=17.565s: SMALL, restarts=9, safety=true, AI PID=54226973
- t=17.627s: BIG, restarts=9, safety=true, AI PID=54226973
- t=17.977s: RAW, restarts=9, safety=true, AI PID=54226973
- t=18.007s: BIG, restarts=9, safety=true, AI PID=54226973
- t=21.246s: RAW, restarts=9, safety=true, AI PID=54226973
- t=21.278s: BIG, restarts=9, safety=true, AI PID=54226973
- t=21.777s: RAW, restarts=9, safety=true, AI PID=54226973
- t=21.808s: BIG, restarts=9, safety=true, AI PID=54226973
- t=23.631s: BIG, restarts=9, safety=false, AI PID=54226973
- t=0.111s: UI live_telemetry_control_ack {'preset': 'cafe', 'g_voice_db': 6.0, 'g_rest_db': -20.0}
- t=5.199s: UI live_telemetry_control_ack {'preset': 'street', 'g_voice_db': 3.0, 'g_rest_db': -24.0}
- t=9.196s: UI live_telemetry_control_ack {'preset': 'home', 'g_voice_db': 4.0, 'g_rest_db': -6.0}
- t=10.199s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 4.0, 'g_rest_db': -6.0}
- t=10.230s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 5.0, 'g_rest_db': -6.0}
- t=10.316s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 6.0, 'g_rest_db': -6.0}
- t=10.407s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 7.0, 'g_rest_db': -6.0}
- t=10.494s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 8.0, 'g_rest_db': -6.0}
- t=10.580s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 9.0, 'g_rest_db': -6.0}
- t=10.665s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -6.0}
- t=11.692s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -7.0}
- t=11.722s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -9.0}
- t=11.753s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -11.0}
- t=11.780s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -12.0}
- t=11.811s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -14.0}
- t=11.841s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -15.0}
- t=11.871s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -18.0}
- t=11.898s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -19.0}
- t=11.926s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -20.0}
- t=11.955s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -22.0}
- t=11.982s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -23.0}
- t=12.012s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -25.0}
- t=12.040s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -27.0}
- t=12.070s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -28.0}
- t=12.101s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -29.0}
- t=12.129s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -32.0}
- t=12.156s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -33.0}
- t=12.182s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -34.0}
- t=12.212s: UI live_telemetry_control_ack {'preset': 'custom', 'g_voice_db': 10.0, 'g_rest_db': -35.0}
- t=25.203s: UI live_telemetry_control_ack {'preset': 'focus', 'g_voice_db': 8.0, 'g_rest_db': -60.0}
- t=27.698s: UI live_telemetry_control_ack {'preset': 'cafe', 'g_voice_db': 6.0, 'g_rest_db': -20.0}

## phone_laws_timing

Live three-law telemetry and timing view while talk_with_friend streams

Start UTC: 2026-12-11T19:40:28.693000+00:00. Live proof: [phone_laws_timing/live-proof.txt](phone_laws_timing/live-proof.txt); [telemetry](phone_laws_timing/telemetry.jsonl).

Audio: [phone_laws_timing/in.wav](phone_laws_timing/in.wav) → [phone_laws_timing/out.wav](phone_laws_timing/out.wav); 25.002s, unchanged. Audio offset at video start: -0.162s.

Observed output exact-zero blocks: 0; post-startup near-silent blocks: 0; guest silent_blocks range 0–0; measured whole-run peak -6.00000049dBFS.

Key events (video seconds; detailed controls and all transitions in manifest.json):
- t=0.111s: RAW, restarts=9, safety=false, AI PID=54226973
- t=0.228s: BIG, restarts=9, safety=false, AI PID=54226973
- t=2.222s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=2.250s: BIG, restarts=9, safety=false, AI PID=54226973
- t=3.302s: RAW, restarts=9, safety=false, AI PID=54226973
- t=3.333s: BIG, restarts=9, safety=false, AI PID=54226973
- t=3.564s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=3.595s: BIG, restarts=9, safety=false, AI PID=54226973
- t=4.034s: RAW, restarts=9, safety=false, AI PID=54226973
- t=4.062s: BIG, restarts=9, safety=false, AI PID=54226973
- t=4.850s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=4.920s: BIG, restarts=9, safety=false, AI PID=54226973
- t=4.992s: RAW, restarts=9, safety=false, AI PID=54226973
- t=5.023s: BIG, restarts=9, safety=false, AI PID=54226973
- t=5.924s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=5.950s: RAW, restarts=9, safety=false, AI PID=54226973
- t=5.981s: BIG, restarts=9, safety=false, AI PID=54226973
- t=6.250s: RAW, restarts=9, safety=false, AI PID=54226973
- t=6.281s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=6.312s: BIG, restarts=9, safety=false, AI PID=54226973
- t=7.707s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=7.735s: BIG, restarts=9, safety=false, AI PID=54226973
- t=11.437s: RAW, restarts=9, safety=false, AI PID=54226973
- t=11.463s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=11.494s: BIG, restarts=9, safety=false, AI PID=54226973
- t=12.896s: BIG, restarts=9, safety=true, AI PID=54226973
- t=12.956s: SMALL, restarts=9, safety=true, AI PID=54226973
- t=12.986s: BIG, restarts=9, safety=true, AI PID=54226973
- t=13.282s: RAW, restarts=9, safety=true, AI PID=54226973
- t=13.309s: BIG, restarts=9, safety=true, AI PID=54226973
- t=16.280s: RAW, restarts=9, safety=true, AI PID=54226973
- t=16.311s: SMALL, restarts=9, safety=true, AI PID=54226973
- t=16.338s: BIG, restarts=9, safety=true, AI PID=54226973
- t=17.293s: RAW, restarts=9, safety=true, AI PID=54226973
- t=17.322s: BIG, restarts=9, safety=true, AI PID=54226973
- t=18.280s: SMALL, restarts=9, safety=true, AI PID=54226973
- t=18.311s: BIG, restarts=9, safety=true, AI PID=54226973
- t=23.294s: RAW, restarts=9, safety=true, AI PID=54226973
- t=23.322s: BIG, restarts=9, safety=true, AI PID=54226973
- t=23.560s: BIG, restarts=9, safety=false, AI PID=54226973
- t=1.176s: UI tab laws
- t=13.177s: UI tab timing

## phone_chaos

Phone-triggered real AI kill and recovery, live meters and law counters

Start UTC: 2026-12-11T19:41:22.476000+00:00. Live proof: [phone_chaos/live-proof.txt](phone_chaos/live-proof.txt); [telemetry](phone_chaos/telemetry.jsonl).

Audio: [phone_chaos/in.wav](phone_chaos/in.wav) → [phone_chaos/out.wav](phone_chaos/out.wav); 25.002s, unchanged. Audio offset at video start: -0.154s.

Observed output exact-zero blocks: 0; post-startup near-silent blocks: 0; guest silent_blocks range 0–0; measured whole-run peak -6.00000049dBFS.

Key events (video seconds; detailed controls and all transitions in manifest.json):
- t=0.107s: RAW, restarts=9, safety=false, AI PID=54226973
- t=0.222s: BIG, restarts=9, safety=false, AI PID=54226973
- t=4.204s: SMALL, restarts=9, safety=false, AI PID=54226973
- t=4.234s: BIG, restarts=9, safety=false, AI PID=54226973
- t=4.806s: SMALL, restarts=10, safety=false, AI PID=66723857
- t=4.896s: BIG, restarts=10, safety=false, AI PID=66723857
- t=4.956s: SMALL, restarts=10, safety=false, AI PID=66723857
- t=4.985s: BIG, restarts=10, safety=false, AI PID=66723857
- t=9.218s: SMALL, restarts=10, safety=false, AI PID=66723857
- t=9.247s: BIG, restarts=10, safety=false, AI PID=66723857
- t=23.653s: RAW, restarts=10, safety=false, AI PID=66723857
- t=23.680s: BIG, restarts=10, safety=false, AI PID=66723857
- t=4.732s: guest action kill_ai, rc=0, source seq=763. Details: `{"action": "kill_ai", "guest_request_ns": 5704951010500, "rc": 0, "estimated_onset_seq": 763, "audio_t_s": 4.578, "video_t_s": 4.732, "onset_resolution_ms": 6}`
- t=4.177s: UI arm kill_ai
- t=4.777s: UI confirm kill_ai
- t=9.177s: UI tab mix
- t=16.178s: UI tab laws

## phone_fit

Live fitting profile changes and audiogram view

Start UTC: 2026-12-11T19:42:05.662000+00:00. Live proof: [phone_fit/live-proof.txt](phone_fit/live-proof.txt); [telemetry](phone_fit/telemetry.jsonl).

Audio: [phone_fit/in.wav](phone_fit/in.wav) → [phone_fit/out.wav](phone_fit/out.wav); 30.000s, unchanged. Audio offset at video start: -0.152s.

Observed output exact-zero blocks: 0; post-startup near-silent blocks: 0; guest silent_blocks range 0–0; measured whole-run peak -6.00000049dBFS.

Key events (video seconds; detailed controls and all transitions in manifest.json):
- t=0.104s: RAW, restarts=10, safety=false, AI PID=66723857
- t=0.219s: BIG, restarts=10, safety=false, AI PID=66723857
- t=7.018s: BIG, restarts=10, safety=true, AI PID=66723857
- t=7.397s: SMALL, restarts=10, safety=true, AI PID=66723857
- t=7.426s: BIG, restarts=10, safety=true, AI PID=66723857
- t=7.680s: SMALL, restarts=10, safety=true, AI PID=66723857
- t=7.712s: BIG, restarts=10, safety=true, AI PID=66723857
- t=10.651s: RAW, restarts=10, safety=true, AI PID=66723857
- t=10.680s: BIG, restarts=10, safety=true, AI PID=66723857
- t=10.949s: SMALL, restarts=10, safety=true, AI PID=66723857
- t=10.978s: BIG, restarts=10, safety=true, AI PID=66723857
- t=12.247s: SMALL, restarts=10, safety=true, AI PID=66723857
- t=12.278s: BIG, restarts=10, safety=true, AI PID=66723857
- t=13.380s: SMALL, restarts=10, safety=true, AI PID=66723857
- t=13.476s: BIG, restarts=10, safety=true, AI PID=66723857
- t=13.651s: SMALL, restarts=10, safety=true, AI PID=66723857
- t=13.709s: BIG, restarts=10, safety=true, AI PID=66723857
- t=13.835s: RAW, restarts=10, safety=true, AI PID=66723857
- t=13.865s: SMALL, restarts=10, safety=true, AI PID=66723857
- t=13.925s: BIG, restarts=10, safety=true, AI PID=66723857
- t=14.072s: SMALL, restarts=10, safety=true, AI PID=66723857
- t=14.104s: RAW, restarts=10, safety=true, AI PID=66723857
- t=14.132s: SMALL, restarts=10, safety=true, AI PID=66723857
- t=14.193s: BIG, restarts=10, safety=true, AI PID=66723857
- t=15.810s: SMALL, restarts=10, safety=true, AI PID=66723857
- t=15.838s: BIG, restarts=10, safety=true, AI PID=66723857
- t=18.405s: SMALL, restarts=10, safety=true, AI PID=66723857
- t=18.436s: BIG, restarts=10, safety=true, AI PID=66723857
- t=18.812s: BIG, restarts=10, safety=false, AI PID=66723857
- t=20.315s: SMALL, restarts=10, safety=false, AI PID=66723857
- t=20.346s: BIG, restarts=10, safety=false, AI PID=66723857
- t=1.175s: UI profile moderate
- t=5.176s: UI profile mild
- t=10.176s: UI profile sloping
- t=15.177s: UI profile normal
- t=20.176s: UI profile moderate

## Capture limits

- Phone footage uses T3 shared preview headless Chromium recorder (390x844 CSS, DPR2), rather than a standalone Playwright recordVideo script; native recorded output is 780x1688.
- Guest SSH PTY requests close under secure profile; real interactive QNX sh is driven through SSH -T, with terminal rendering on the host.
- Security denials are fresh workers existing startup self-probes, read live from supervisor log; no new attack code was written.
- CPU storm observed BIG -> RAW -> BIG, rather than promising a SMALL step.
- The unchanged phone Chaos hint incorrectly says QPLMS; actual restart uses the waitpid supervisor. Phone slider sweeps invoke real input handlers; they are automated value sweeps rather than recorded pointer drags.
- No MSBG hearing-loss processing is applied; empathy audio labels must not imply a hearing-loss simulation.
- These are application observations on an emulated research prototype, not clinical or OS performance validation.
- _attempt* directories retain superseded captures and are excluded.

Sync: WAVs retain all exact bridge samples. Start the WAV at audio_at_video_start_s for video t=0 (negative means video precedes audio). Terminal sync estimated from first typed character echo, uncertainty about 30ms; phone uses recorder UTC, bridge send clock anchor and ~24ms transport is in timing.csv. WAV axes are source sequence aligned; 174-sample shipping algorithmic delay remains in output.

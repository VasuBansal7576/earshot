# Verified secure development profile

**2026-12-11 23:41 IST: resolved; SSH and all standard services boot.**
Active QEMU PID is recorded in `infra/state/qemu.pid` (62726 at validation).
Both real AI workers transitioned successfully to `earshot_ai_t`, confirmed by
`pidin -F "%a %_"`. Actual per-worker probe output is in
`qnx/logs/security-probes.log`: socket and priority63/100 and uid0 restore denied
EPERM; output shm write-open and control-map mprotect(RW) denied EACCES.
Big worker and its ORT helper use runmask/inherit0x6; small uses0x8.

Fixes: include both ordinary and typed-plus attach variants; define the SSH
`privsep` derived type; load policy after filesystems and before networking;
retain a one-way SETTYPEID ability restricted to only earshot_ai_t while dropping
uid, then enter that role, which removes/locks that ability. The base system
and SSH privilege-separation role remain deliberately permissive for development.
This is AI confinement, not production OS hardening. Output-ring denial is DAC,
socket denial is the public-channel type boundary, priority63/100 denial uses
procnto -P31 plus absence of the priority ability. AI can still change priority
within the unprivileged range up to30; do not claim every priority increase fails.

The original checkpoint below records failures and recovery context.

# Secure profile checkpoint

2026-12-11 23:33 IST. Profile: `infra/vm/a64-secure`; standard profile remains
`infra/vm/a64`. Build: `qnx/secure/build.sh`; boot: `infra/boot_qnx.sh --secure`.
Do not run either image builder against a running profile's disk.

The separate profile contains procnto `-P31` (unprivileged max 30), startup cluster
`-c ai:0x6`, compiled `secpol.bin`, target secpolcompile, slm/slmctl, and a local
UNIX serial/monitor socket for recovery. Default services deliberately retain
broad development privileges. Only `earshot_ai_t` is intended to be confined.
AI opens its read-only input/control and writable private result maps before
transitioning type. Its wrapper probes output shm write-open, priority63/100,
sockets, uid0 restoration and read-only-control mprotect. These probes must all
be observed on a running guest before any enforcement claim.

**Historical blocker:** policy attachment matching for the standard image's resource
managers. Loading before disk startup prevented `/dev/hd0` from registering.
Loading in startup_postfs allows all disks/filesystems to mount. Networking then
aborted in `io-sock` at `secpol_resmgr_attach`; no SSH. SDK `secpolmonitor` and
`slog2info` were used from the UNIX console; no successful AI denial test yet.
`*:` is described in installed docs but rejected by this compiler. `all+` alone
also fails to permit ordinary ANY attaches (random/pipe). Latest experiment
combines ordinary, typed-only and typed-plus attachments for the unconfined role.

Console: `infra/state/qemu-console.sock`, boot output:
`infra/logs/qemu-console.log`; QEMU diagnostics: `infra/logs/qemu.log`; PID:
`infra/state/qemu.pid`. Small diagnostic sender is `/tmp/earshot-console-send.py`.
Optional `/proc/boot/attach_probe.so` interposes secpol_resmgr_attach to report
path/type/flags/errno. It is a local diagnostic build, not a runtime dependency.
The original standard guest's data and captured stub runs remain intact.

## Superseding restart evidence

The initial search missed QPLMS in the SDK target tree. The real deployment now uses
`usr/sbin/plms`, `usr/sbin/plmsctrl` and `usr/lib/libplms.so.1` from the local
AArch64 SDP installation. See the [worker configuration](workers.plms) and
[restart measurements](../docs/evidence/revision/plms.json). The custom
supervisor only observes worker changes in this profile. Stub and injected-delay
modes still use its waitpid path.

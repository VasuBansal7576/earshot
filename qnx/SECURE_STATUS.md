# What the worker policy enforces

[Worker logs](../docs/evidence/field/worker_checks.json) · [Denial codes](../docs/evidence/field/denials.json) · [QNX policy](secure/earshot.policy) · [Probe source](src/ai.c)

Both inference workers enter `earshot_ai_t` as UID and GID 65534. They open their input and control mappings read-only and their own result mappings read-write before this transition. The output owner alone publishes audio after the limiter.

| Operation attempted in the worker | Observed result |
| --- | --- |
| Open output or safety/control shared memory for writing | `EACCES` (13) |
| Add write permission to the control mapping | `EACCES` (13) |
| Open a network socket | `EPERM` (1) |
| Raise priority to 63 or 100 | `EPERM` (1) |
| Regain UID 0 | `EPERM` (1) |
| Open the mixer or horn control for writing | `EPERM` (1) |

The original test requires `EPERM` for every operation. QNX returned a different denial code for three memory operations. Test 13 retains that failure. The worker also has a separate startup check. It refuses to start on a successful forbidden operation, a failed type transition or an unexpected error.

The QNX 8.0 library reference specifies `EACCES` when [shm_open](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/s/shm_open.html) denies the requested permissions on a shared object. [mprotect](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/mprotect.html) also specifies `EACCES` when a process tries to add write access to a shared mapping opened read-only. The checks retain the kernel’s error numbers. An application wrapper that changed the reported number would conceal what the system enforced.

## Scope

File permissions protect the root-owned 0600 shared objects. The security policy restricts new connections to the public resource managers. Raising a worker to the protected priorities also requires a privilege that its role lacks. The `procnto -P31` threshold still allows unprivileged priority changes up to 30.

The policy targets the two model workers. The rest of this development image, including SSH and trusted system services, retains broad privileges. A compromised trusted process, malicious model loader before the transition or a compromised hypervisor is outside these tests. Use the loopback forwards and the dedicated key described in [BUILD](../BUILD.md).

## Reproduce

Build the [secure profile](secure/build.sh) on a stopped image only. The policy loads after the filesystems mount, before networking starts. Ordinary and typed resource-manager attachments and SSH privilege separation are necessary for this image to boot. Inspect the current roles with `pidin -F "%a %_"` inside QNX.

The [QPLMS configuration](workers.plms) starts both deployed inference workers. The supervisor observes their replacement. [Measured restarts](../docs/evidence/field/plms.json) include model initialization and the return to audio. The stub configuration still uses the supervisor's own restart path.

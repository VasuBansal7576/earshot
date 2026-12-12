# QNX Global Hackathon release check

Checked 12 December 2026 against the [official rules](https://qnx.devpost.com/rules) and [hackathon overview](https://qnx.devpost.com/). This is a release checklist for the project. Only the entrant can confirm their personal eligibility, registration, account details, rights and acceptance of the terms.

**Submit before 15 December 2026 at 2 p.m. Eastern time**, which is 16 December at 12.30 a.m. in India. The judging period runs from 15 to 29 January 2027. Keep the submitted version available without charge throughout judging. [Official rules, sections 1, 4 and 6](https://qnx.devpost.com/rules)

## Entry choices

- Choose **Robotics & Medical**. Earshot is a research instrument for testing hearing algorithms when a model stalls, a competing voice takes over or a warning appears. Its claims stop at recordings, objective measures and measured failures.
- The target is QNX 8.0 on an AArch64 QEMU virt machine. The [guest build](../qnx/Makefile.guest), [QPLMS configuration](../qnx/workers.plms), [resource manager](../qnx/src/ctl.c), [output process](../qnx/src/out.c) and [kernel timeline](../site/trace.html) demonstrate the platform work. The [rules](https://qnx.devpost.com/rules) expressly include QEMU.
- For the **Best Codelab/Tutorial** bonus, give the public URL of [the QNX lesson](CODELAB.md) in the separate form field. The current rules ask for a tutorial URL. Opening a pull request to an external repository is optional for this entry.
- The **Best Use of QNX-specific Technologies** case is strongest when people can hear a real worker death while seeing the resource manager, kernel trace and independently scheduled output. [Bonus criteria](https://qnx.devpost.com/rules)

## Before submission

| Check | Evidence or action |
| --- | --- |
| Public source | Put the intended revision in the public repository. Check the visible [MIT licence](../LICENSE), [setup instructions](../BUILD.md), [assets](../ASSETS.md) and [notices](../CREDITS.md) while signed out. The source archive is useful for review but the form requires a public repository URL. |
| Installation | Test `make audit` in a clean checkout and follow the [build route](../BUILD.md) with a licensed SDK. Verify model downloads separately. Never upload application disk images, SDK files, local credentials or unlicensed weights. |
| Video | Upload the English demonstration to **public YouTube**. Keep it below three minutes. Check that it plays logged out and shows the actual QNX build running. Review visual and audio rights, captions, credits and translations. [Submission rules](https://qnx.devpost.com/rules) |
| Description | Use the [English project description](DEVPOST.md). Explain which work runs in the guest, which runs in the browser or host, what was built during the submission window and how AI tools were used. |
| Accuracy | Reconcile the film, text and the [test ledger](evidence/field/RESULTS.md). Distinguish output scheduling, application quality, acoustic delay and listener experience. Keep negative cases visible. |
| Access | Test the public demo, repository, codelab and YouTube links in a fresh signed-out session. Save the submitted commit ID and a local copy of all links. Check the live form and complete the actual entry before the deadline. |

A draft, local Git commit or a previously deployed site does not confirm submission. Do not claim a public update until it can be verified.

## What the judges can verify

The [four equally weighted criteria](https://qnx.devpost.com/rules) guide the README and project description. Implementation is demonstrated by the executable guest, complete signal path and recovery trace. Design is demonstrated by a listening question people can answer, synchronized switches and a phone mixer. Potential impact is grounded in the actual task of following a conversation and the need to preserve the rest of the room. Innovation is demonstrated by a directional cue, a voice match that can decline and an independently enforced output policy.

For earlier organizer discussions, see [AI coding assistants](https://qnx.devpost.com/forum_topics/46141-are-ai-coding-assistants-allowed-when-building-a-submission), [licensing and prizes](https://qnx.devpost.com/forum_topics/45845-is-the-qnx-everywhere-non-commercial-license-compatible-with-receiving-a-hackathon-cash-prize) and [application measurements](https://qnx.devpost.com/forum_topics/45882-can-hackathon-entries-publish-latency-measurements-made-on-qnx-8-0). Follow the official rules and the licence you actually hold. The reports here characterize Earshot under specified test conditions and make no operating-system comparison.

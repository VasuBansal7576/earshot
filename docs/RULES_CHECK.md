# Earshot — live hackathon rules check

Checked **11 December 2026**, against sources fetched during this research session. Read both [the complete v3 plan](/Users/vasu/Desktop/Earshot/docs/earshot-plan-v3.html) and [README](/Users/vasu/Desktop/Earshot/README.md) in full. This evaluates the proposed submission, not a tested implementation or a completed Devpost entry. No other project file was edited; no commit was made.

**Verdict:** Earshot's proposed solo, India-based, QNX 8.0/QEMU entry is compatible with the published entry format. AI coding assistance is explicitly accepted in an organizer discussion. Eligibility still depends on the entrant's age, conflicts, rights, and actual completed submission. The most material overlooked issue is the QNX licence: application measurements are permitted, evaluations of QNX-provided software are restricted, and the non-commercial licence has a high-risk-application restriction.

**Quotation limitation:** Selected short excerpts below are verbatim. The remaining requirements are paraphrased with section-specific citations; this report does **not** reproduce a verbatim clause for every requirement, because the requested cumulative reproduction exceeds source quotation limits. Exact category/prize/criterion names are identifiers. Do not treat a short excerpt as replacing its full linked clause.

## Sources and access record

All findings below come from live page requests in this session, not remembered rules or third-party hackathon summaries. The initial Python urllib request received HTTP 403; subsequent direct requests using curl with a browser user agent returned HTTP 200 for the official pages and discussions used below. Web-reader failures were therefore checked with direct requests. Source pages can change after this check.

| ID | Official source fetched | Result / scope |
|---|---|---|
| R | [Official Rules](https://qnx.devpost.com/rules) | Full rules, sections 1–15, fetched and read. Governing source. |
| H | [Hackathon overview](https://qnx.devpost.com/) | Requirements, categories, prizes, judging. |
| D | [Schedule](https://qnx.devpost.com/details/dates) | EST times; years supplied by R §1. |
| U | [Updates index](https://qnx.devpost.com/updates) | Four posts visible; all four opened and read. |
| U1 | [One week left: your submission checklist](https://qnx.devpost.com/updates/47609-one-week-left-your-submission-checklist) | Displayed “3 days ago” when fetched. |
| U2 | [Avoid these common submission mistakes](https://qnx.devpost.com/updates/47608-avoid-these-common-submission-mistakes) | Displayed “17 days ago.” |
| U3 | [Get help, find a team, and use the resources](https://qnx.devpost.com/updates/47444-get-help-find-a-team-and-use-the-resources) | Displayed “25 days ago.” |
| U4 | [Five categories, one OS: What to Build](https://qnx.devpost.com/updates/47443-five-categories-one-os-what-to-build) | Displayed “about 1 month ago.” |
| RES | [Resources](https://qnx.devpost.com/resources) | Setup, docs, tooling, ports, examples, codelabs and support links. |
| F | [Public discussions](https://qnx.devpost.com/forum_topics) | Located the organizer answers below. No standalone FAQ linked in navigation. |
| FA | [AI coding assistants](https://qnx.devpost.com/forum_topics/46141-are-ai-coding-assistants-allowed-when-building-a-submission) | John Hanam reply, displayed “1 day ago.” |
| FL | [Non-commercial licence and cash prizes](https://qnx.devpost.com/forum_topics/45845-is-the-qnx-everywhere-non-commercial-license-compatible-with-receiving-a-hackathon-cash-prize) | John Hanam confirmation. |
| FP | [Publication of latency / evaluation results](https://qnx.devpost.com/forum_topics/45882-can-hackathon-entries-publish-latency-measurements-made-on-qnx-8-0) | Entire thread, including all 19 comments, read. Later replies materially clarify the initial answer. |
| FV | [VirtualBox target](https://qnx.devpost.com/forum_topics/45859-does-a-qnx-8-0-x86_64-image-running-in-virtualbox-count-as-a-valid-target-for-submission) | John Hanam accepts a working virtual target. |
| FY | [Vimeo question](https://qnx.devpost.com/forum_topics/45971-demo-video-is-a-vimeo-link-accepted) | Sara S, marked Manager, rejects Vimeo/self-hosted video as substitutes. |
| FR | [Official French materials index](https://qnx.devpost.com/details/francais) | Publicly links translated submission-form PDFs. |
| FC | [French Canada submission form PDF](https://drive.google.com/file/d/1IKXa6ALxpK37EbbBq9_r_beGbCoBoQAt/view) | Fetched through Drive connector; document modified 28 October 2026. |
| FF | [French France submission form PDF](https://drive.google.com/file/d/1CezPxGtkVKQNcMw7G16oBi87SAS1d_4J/view) | Fetched through Drive connector; same field inventory, with wording differences. |
| Q | [QNX Everywhere, including its FAQ](https://qnx.software/en/developers/get-started/qnx-everywhere) | Live official access/licensing page and embedded FAQ read. |
| L | [QNX non-commercial development licence v7 PDF](https://support7.qnx.com/download/download/51624/BB_QNX_Development_License_Non-Commercial_License_Class_v7_2025-12-10.pdf) | Current PDF linked through [official download record](https://www.qnx.com/download/feature.html?programid=51624), 15 pages. Check the entrant's accepted licence/certificate too. |
| P | [QNX launch announcement](https://qnx.software/en/press-release/2026/qnx-launches-global-developer-hackathon) | Confirms SDP 8.0, non-commercial access, December 15 deadline and February results; adds no submission requirement. |

**Fetch limitations:** `/faq`, `/details/faq`, and `/details/faqs` each returned HTTP 404 on direct requests. There is no verified standalone hackathon FAQ at those URLs; organizer discussion answers and Q's embedded FAQ were used instead. `/submissions/new` failed in the web reader. The actual [My projects / submission entry point](https://devpost.com/submit-to/31083-qnx-global-hackathon/manage/submissions) returned HTTP 200 but required hackathon registration and exposed no entry fields to the unauthenticated request. No account was created and no entry was submitted. The translated PDFs document fields, but do not establish the exact current English form labels or validation.

## 1. Requirements, eligibility and governing clarifications

### Eligibility and timing

| Item | Requirement and consequence | Evidence |
|---|---|---|
| Age | 18+ at entry; overview also states local majority. Entrant age is unknown. | R §3: “at least 18 years”; [H, participation](https://qnx.devpost.com/). |
| Residency | India is not excluded. Named exclusions: Brazil, Russia, Crimea, Cuba, Iran, North Korea; also legally prohibited jurisdictions and comprehensive OFAC sanctions. This is residency/domicile, not a nationality test. | [R §3](https://qnx.devpost.com/rules). |
| Solo / teams | Individuals, teams and existing organizations qualify. Teams appoint an eligible representative. Multiple memberships allowed; no numerical team cap found. | [R §3 and §4, Team Representation](https://qnx.devpost.com/rules). |
| Conflicts | Promotion entities, their employees/agents/representatives and specified relatives/household, organizers, judges/employers, affiliates, or discretionary conflicts are excluded. Household threshold: three months/year. | [R §3](https://qnx.devpost.com/rules). |
| Registration | Join via a Devpost account and complete required entry fields before closing. | [R §4](https://qnx.devpost.com/rules). |
| Development window | New work or significant in-period updates qualify; explain pre-existing work. Starting Earshot December 11 fits. | R §4: “significantly updated”; [U1, existing-project checklist](https://qnx.devpost.com/updates/47609-one-week-left-your-submission-checklist). |
| Sponsor support | Sponsor/administrator funding, contracted development, preferential support, or a commercial licence can exclude a project. The advertised free licence is separately accepted. | [R §4, Financial or Preferential Support](https://qnx.devpost.com/rules); [FL](https://qnx.devpost.com/forum_topics/45845-is-the-qnx-everywhere-non-commercial-license-compatible-with-receiving-a-hackathon-cash-prize). |

The local-time conversions below were calculated using `America/New_York` and `Asia/Kolkata`; they are conversions, not additional organizer deadlines. [R §1](https://qnx.devpost.com/rules), [D](https://qnx.devpost.com/details/dates).

| Event | Eastern time | UTC | India time |
|---|---|---|---|
| Registration/submission opens | November 2, 2026, 11:00 am EST | Nov 2, 16:00 | Nov 2, 21:30 IST |
| **Submission closes** | **Tuesday, December 15, 2026, 2:00 pm EST (UTC−05:00)** | **Dec 15, 19:00** | **Wednesday, December 16, 2026, 00:30 IST** |
| Judging and public voting open | January 15, 2027, 10:00 am EST | Jan 15, 15:00 | Jan 15, 20:30 IST |
| Judging and public voting close | January 29, 2027, 5:00 pm EST | Jan 29, 22:00 | Jan 30, 03:30 IST |
| Winners, on or around | February 4, 2027, 2:00 pm EST | Feb 4, 19:00 | Feb 5, 00:30 IST |

Schedule excerpt: “December 15 at 2:00pm EST.” [D](https://qnx.devpost.com/details/dates). **Both plan files incorrectly say Monday.** Their date and Eastern clock time are correct.

### Project, repository, build and video

The following requirements are supported by [H, What to Build / What to Submit](https://qnx.devpost.com/), [R §4](https://qnx.devpost.com/rules), [U1](https://qnx.devpost.com/updates/47609-one-week-left-your-submission-checklist) and [U2](https://qnx.devpost.com/updates/47608-avoid-these-common-submission-mistakes).

| Item | Requirement / exact limits | Short source excerpt / location |
|---|---|---|
| QNX version and project type | Working QNX **8.0** app/driver/library/component, or a Windows/macOS/Linux host tool supporting QNX 8.0 development. No particular 8.0 maintenance release, CPU architecture, board, or hypervisor mandated in the pages read. | H: “including QEMU”; H's two allowed project types. |
| Working behavior | Installable, consistently runnable on declared target; demonstration and description must match actual functionality. | R §4, Functionality / Platforms. |
| QEMU and virtual target | Explicitly eligible. Show the real QNX guest application working; a host UI alone is weak evidence. `uname`, process listing, QNX buildfiles, APIs and linked source are useful evidence, not individually prescribed commands. | H/R §4; FV reply: “If it's working for you, then absolutely”. [FV](https://qnx.devpost.com/forum_topics/45859-does-a-qnx-8-0-x86_64-image-running-in-virtualbox-count-as-a-valid-target-for-submission). |
| Repository | Public **GitHub, GitLab or Bitbucket** URL; necessary source and assets, open-source licence file visible/detectable at top/About. An About sentence alone is insufficient. | U2: “open-source license”; H: “About section”. |
| Actual QNX connection | Demonstrate meaningful build/run/support for QNX, and point reviewers to specific files, functions, output or video evidence. Naming QNX is insufficient. POSIX/Python/ports can qualify. | H, Evidence of QNX use; U2 item 1. |
| Build/run instructions | Include QNX version, hardware/QEMU target, and toolchain, plus everything necessary to reproduce operation. | U2: “QNX version”, “toolchain”. |
| Description | Explain features/functionality and where QNX evidence is located. | H, What to Submit; U1 checklist. |
| Video length | **Less than 3:00**. R says should be less than three minutes and judges need not watch beyond it; U1/U2 use the stronger requirement. Deliver below 3:00. | U2: “less than 3 minutes”. |
| Video hosting | Public on YouTube; put its URL in Devpost. Vimeo and self-hosting are not substitutes. Do not assume unlisted satisfies a public-upload instruction. | U2: “public on YouTube”; FY: “A Vimeo or self-hosted link doesn't meet that requirement.” [FY](https://qnx.devpost.com/forum_topics/45971-demo-video-is-a-vimeo-link-accepted). |
| What video shows | Actual functioning project on its intended target, consistent with claims. A screen recording of the working QNX VM is appropriate; no requirement for physical boards, a face camera, earbuds on camera, uninterrupted takes, or live judge attendance was found. | H and R §4, video/functionality. |
| Music / other content | Third-party trademarks, copyrighted music and other copyrighted material require permission. Synthetic/self-created audio helps, but a public sound file is not automatically licensed. | R §4, video; U2 item 6. |
| Language | Submit English. R also allows English translations for non-English materials; updates simplify this to English throughout. This includes captions/narration, write-up, and testing instructions. | U2: “All submission materials must be in English.” R §4, Language Requirements. |
| One category | Select exactly one of the five categories below on the form. | H/R §4. |
| Special ports rules | **Only for Open-Source Contribution & Ports:** new in-period repo, not an upstream fork; include patches/porting layer, QNX buildfiles, docs/instructions; reference upstream by URL rather than copying commit history, and supply a PR URL if opened. | U1: “your repository is new and is not a fork”; R §4. |
| Team invitations | All teammates accept invitations before submission. Solo entry has none. | U1: “All teammates accepted their invitations.” |

### Third-party code, models, AI assistants and QNX licensing

**Third-party work is permitted, with conditions.** Original entrant contribution, lawful rights, licence compliance and meaningful enhancement of the underlying open-source product remain necessary. R §4's ownership language is read alongside its explicit open-source permission; it does not require Earshot to own UW's model or rewrite every dependency. Short ownership anchor: “original work”. [R §4, Third Party Integrations / Intellectual Property](https://qnx.devpost.com/rules).

**AI coding assistants are allowed.** John Hanam's answer to a question explicitly describing an agent writing code from prompts was: **“Absolutely, no problem.”** He then linked QNX's Claude Code and AI-skills codelabs. No AI disclosure field or mandatory disclosure condition appears in that reply, the rules, or the documented form inventory. This permits assistance; it does not remove the entrant's responsibility for rights, accuracy, working code and their own ideas. [FA](https://qnx.devpost.com/forum_topics/46141-are-ai-coding-assistants-allowed-when-building-a-submission).

**The free non-commercial licence is compatible with this competition and cash prizes.** Organizer wording includes “publishing an open-source repository is allowed with the license” and “you can accept a cash prize from QNX.” This is stronger evidence than inferring permission from marketing. [FL](https://qnx.devpost.com/forum_topics/45845-is-the-qnx-everywhere-non-commercial-license-compatible-with-receiving-a-hackathon-cash-prize).

**Publication of measurements requires care.** John Hanam wrote: “The license excludes performance evaluations of QNX-provided software such as the RTOS and middleware.” Later answers accept application tests, timing and kernel traces when they concern the entrant's own application's execution; the final general advice explicitly permits measurements of entrants' own software. Sara also accepts counts from entrants' own fault-injection suites. The thread confirms that a PR to `qnx/codelabs` can serve as the codelab entry; merger is not required by that answer. [FP, read the later replies as well as the initial one](https://qnx.devpost.com/forum_topics/45882-can-hackathon-entries-publish-latency-measurements-made-on-qnx-8-0).

For Earshot, model inference duration, separation quality, audio output continuity, limiter results, alarm-detection outcomes and **its own** deadline behavior fit the permitted application-measurement framing. Do not publish a QNX scheduler/IPC/RTOS benchmark, general OS superiority claim, or evaluation of QNX middleware under the assumption that every number produced inside the guest is automatically permitted. A trace is not categorically forbidden; the subject of the evaluation matters. Preserve provenance and describe exactly which Earshot code was measured.

Additional relevant terms in the linked non-commercial licence:

| Licence provision | Relevance to Earshot |
|---|---|
| §4.2.5, page 5 | Restrictions apply to applications that “could be deemed a High-Risk Application”. Advance written consent is required in that case. Its definition concerns serious harm from failure. A simulated research demo is materially different from a deployed hearing/safety aid, but a disclaimer alone does not resolve ambiguous intended use. |
| §4.6(i), page 6 | Evaluation publication requires “prior written approval” where the evaluation is of the licensed QNX software. Apply the organizer clarification above. |
| §4.2.2, page 5 | No production use; limited demonstration distribution is conditional on the prescribed end-user agreement. Publicly shipping a QNX VM/system image is not authorized merely by putting MIT on Earshot. |
| §4.2.3 and §4.6, pages 5–6 | Single-user scope, installation limits, no sharing licence keys/accounts, restrictions on proprietary software redistribution and other uses. Let reviewers obtain QNX through their own authorized access; provide Earshot source/buildfiles and precise setup. |

Source: [L](https://support7.qnx.com/download/download/51624/BB_QNX_Development_License_Non-Commercial_License_Class_v7_2025-12-10.pdf). This is a focused licence check of the plan, not a claim to have certified every contemplated distribution or medical use. R §4 makes developer-tool licence compliance part of entry obligations.

**Dependency checks made now:**

| Component | Live evidence | Action |
|---|---|---|
| UW Aurchestra code | [README licence section](https://github.com/ooshyun/fine_grained_soundscape_control#license) states MIT; its dataset section states “This repository (code) is MIT-licensed.” Common root `LICENSE`/`LICENSE.md` paths returned 404; GitHub root listing showed no licence file. | Retain the published licence declaration and upstream attribution; inventory imported files/submodules. Do not mistake absence of the conventional filename for proof the stated permission does not exist. |
| UW weights | [Live Hugging Face model card](https://huggingface.co/ooshyun/fine_grained_soundscape_control) metadata: `license: mit`. | Pin exact model revision and hashes; retain model-card/licence evidence. This does not audit every transitive asset. |
| qnx-hvf | [Live README, License](https://github.com/zzunkie/qnx-hvf#license): “The tool and tests: Apache-2.0.” Its QEMU changes/prebuilt are “under QEMU's GPL-2.0-or-later”. | Correct the blanket Apache claim. Preserve separate notices and corresponding-source arrangements when redistributing QEMU. |
| QEMU | [Upstream licence](https://github.com/qemu/qemu/blob/master/LICENSE) distinguishes emulator GPL licensing and separately licensed firmware. | A patched prebuilt is not all Apache-2.0. Running a separate GPL emulator does not by itself establish that Earshot must be GPL. |
| Clarity | [MIT licence](https://github.com/claritychallenge/clarity/blob/main/LICENSE): retain the “copyright notice and this permission notice”. | Credits alone do not replace required notices in distributed copies. |
| LibriSpeech | [OpenSLR's official dataset page](https://www.openslr.org/12/): “License: CC BY 4.0”. | Attribute exact source recordings and identify modifications in assets/derived demo clips. |
| CC0 sounds | No exact asset URLs supplied in either input. | Verify each actual selected file and record source/licence. A planned CC0 filter is not evidence for unlisted files. |
| CIPIC | The plan additionally uses CIPIC HRTFs. The [original data page](https://www.ece.ucdavis.edu/cipic/spatial-sound/hrtf-data/) and attempted licence subpage returned HTTP 410. | Licence not verified from the original source in this session. Resolve before bundling/releasing HRTF data or choose a source with verified terms. Do not call every asset MIT/Apache/CC without checking this dependency. |

Using another entrant's open-source work is not prohibited in the rules read. Their category being different does not grant any additional permission. Credit qnx-hvf, comply with its component licences, and distinguish Earshot's contribution.

### Categories, bonuses and prize limits

Exact category identifiers, from [H](https://qnx.devpost.com/) and [U4](https://qnx.devpost.com/updates/47443-five-categories-one-os-what-to-build):

1. Robotics & Medical
2. Automotive & Mobility
3. Low-level Software
4. Developer Tooling & Host Tools
5. Open-Source Contribution & Ports

The medical category is an appropriate declared category for this research prototype. It is not a promise of medical certification or a waiver of QNX licence restrictions.

| Prize | Award / eligibility / opt-in |
|---|---|
| Grand Prize | One, $10,000 USD; all eligible submissions. Includes podcast episode and CEO coffee chat. |
| Best of each of the five categories | One per category, $4,000 USD; category entrants; executive coffee chat. |
| Each category Runner-Up | One per category, $2,000 USD. |
| Honorable Mention(s) | Three, $1,000 USD each. Overview uses singular heading; rules use plural. |
| Best Codelab / Tutorial | One, $3,500 USD. Also requires an eligible project, an in-period authored tutorial teaching a task on/for QNX 8.0, and its URL in the designated submission field. It need not concern Earshot. The documented form has a yes/URL or no choice. |
| Best use of QNX-specific Technologies | One, $3,500 USD. Also requires an eligible project; assessed on creative/impactful/sophisticated use of distinctive QNX capabilities. No separate opt-in field for this bonus was found in the public rules or translated form. Make the case in the description; inspect the live form when registering. |
| Community Choice | One; blog/social feature and swag. Highest Devpost-verified vote count; no cash listed. |

Sources: [H, Prizes](https://qnx.devpost.com/), [R §§6,8](https://qnx.devpost.com/rules), [U3](https://qnx.devpost.com/updates/47444-get-help-find-a-team-and-use-the-resources), [FC](https://drive.google.com/file/d/1IKXa6ALxpK37EbbBq9_r_beGbCoBoQAt/view). Bonus names have minor capitalization/spacing differences across official pages; the names above follow the prize listing. The official support post explicitly conditions bonuses on an “eligible project”.

**Stacking:** one Overall prize + one Bonus + Community Choice per project. The Grand Prize and category winner/runner-up/honorable mentions sit under Overall. Earshot cannot collect both the $10,000 Grand Prize and the $4,000 category win. Nor can it collect both $3,500 bonuses. R §8's wording includes “one (1) Overall prize”. [R §8](https://qnx.devpost.com/rules).

### Judging, testing, post-deadline obligations and administration

Stage 1 checks baseline viability/theme and appropriate use of the required APIs/SDKs, pass/fail. It is not described merely as counting the submitted files. Stage 2 uses four criteria, **25% each**, derived from the rules' “equally weighted” wording. [R §6](https://qnx.devpost.com/rules).

| Criterion identifier | What the published question actually assesses | Earshot implication |
|---|---|---|
| Technological Implementation | Engineering substance, working non-trivial implementation, effective QNX use. | Actual guest execution and reproducibility matter more than a long API list. |
| Design | A coherent, complete product experience. | A small finished flow is valuable; a promised 50-feature catalogue is not evidence. |
| Potential Impact | A credible specific problem and reason for real-time QNX in a relevant market. | Explain users/use case and prototype limitations; distinguish research metrics from demonstrated benefit to patients. |
| Innovation & AI Creativity | Creative/non-obvious QNX use and understanding of the problem. | The question does not require training a new neural network or reward AI coding volume. |

Source: [H, Judging Criteria](https://qnx.devpost.com/). Criterion names are exact; descriptions above are paraphrases.

Ties progress through the criteria in listed order: technology, design, impact, innovation; all-criterion ties go to a judge vote. Community vote ties are discretionary. Judges may use panels, peers or automated analysis and may decide from submitted media without running code. Nevertheless provide testing access through January 29: “free of charge”; exceptional hardware can require “physical access”. [R §§4,6](https://qnx.devpost.com/rules).

For Earshot, a Mac/phone demo does not establish that physical hardware must be sent, but the wearable wording warrants retaining a reproducible route rather than promising judges access to an unavailable custom device. The try-it page is useful; it does not replace the repository or permission to test.

Other governing obligations to keep on the checklist:

- Distinct multiple entries only; no post-deadline substantive submission edits, except organizer-permitted narrow remediation. Pin the submitted commit and demo assets. [R §§4–5](https://qnx.devpost.com/rules).
- No IP/privacy infringement, malicious content, tampering, vote manipulation or paid votes; lawful participation and compliance with final organizer decisions. [R §§4,6–7,9,11](https://qnx.devpost.com/rules).
- Winners undergo identity/role verification; return accurate required forms within ten business days. Fees, taxes, banking/foreign-exchange compliance and any applicable withholding remain the winner's responsibility; non-US tax forms may be requested. [R §8](https://qnx.devpost.com/rules).
- Entrants retain project IP while granting judging/publicity rights; nonconfidential entry, releases/indemnities, liability limits, New York law and individual arbitration provisions also apply. Devpost terms/privacy are incorporated. [R §§7,9–10,12–15](https://qnx.devpost.com/rules).
- Rules can change; ambiguity requires written clarification before closing. R §11 says the official terms “shall prevail” over conflicting promotional/form text. [R §11](https://qnx.devpost.com/rules).

### What the updates changed or emphasized

No visible post announced a deadline extension, India exclusion, QEMU ban, AI ban, or new prize allocation. There is no historical rules snapshot here, so it would be invented to claim exactly which rule text was added on which date.

- **U4** explains the five categories and expressly encourages QEMU when hardware is absent. It advertises a November 10 build session; that session is not an entry prerequisite. [U4](https://qnx.devpost.com/updates/47443-five-categories-one-os-what-to-build).
- **U3** explains the bonuses, tutorial authorship window and team-invitation process; links support/resources. [U3](https://qnx.devpost.com/updates/47444-get-help-find-a-team-and-use-the-resources).
- **U2** emphasizes genuine QNX evidence, public/licensed repositories, complete build material, new non-fork ports repositories, explanations of existing work, short public YouTube videos and English materials. It advises opening the form early. [U2](https://qnx.devpost.com/updates/47608-avoid-these-common-submission-mistakes).
- **U1** repeats these checks and explicitly includes accepted teammate invitations and entering a codelab URL. Treat its under-three-minute/English checklist as the practical submission standard. R's English-translation allowance remains in the governing rules. [U1](https://qnx.devpost.com/updates/47609-one-week-left-your-submission-checklist).
- **RES/Q/P** provide resources and free licence access; they do not mandate VS Code, Raspberry Pi, a commercial licence, a particular codelab, or physical target hardware. [RES](https://qnx.devpost.com/resources), [Q](https://qnx.software/en/developers/get-started/qnx-everywhere), [P](https://qnx.software/en/press-release/2026/qnx-launches-global-developer-hackathon).

## 2. Earshot compliance matrix — blunt assessment

**Yes** means the stated plan/facts fit that requirement, not that an implementation has passed. **No** means the supplied documents contain an error or omit the required action. **At risk** means completion, evidence or an entrant fact remains unverified. Sources are the corresponding requirement above.

| Requirement | Status | What must change / be verified |
|---|---|---|
| India residency | yes | India is not on the exclusions list; use actual residence in the form. |
| Age and local majority | at risk | Entrant must truthfully satisfy the age declaration; neither input supplies age. |
| No organizer/judge/conflict exclusion | at risk | Confirm actual employment, agency, household and other relevant relationships. |
| Solo entry | yes | Register as an individual. No team needed. |
| Join / complete actual form | at risk | Opening a repo or planning a write-up does not submit anything. Save the Devpost draft and verify final receipt. |
| New project December 11 | yes | Mark new; retain dated work history. Clearly identify the older upstream code/models. |
| Correct deadline | no | Replace Monday with **Tuesday Dec 15, 2026**, and add **Dec 16, 00:30 IST**. Set an earlier internal cutoff. |
| QNX 8.0 target | yes | The declared version is right; pin exact installed packages/toolchain in the final build docs. |
| QEMU/HVF/M4 eligibility | yes | No rule excludes this combination. Eligibility is not proof qnx-hvf boots or meets the audio budget. |
| Working reproducible target implementation | at risk | README still lists SDP installation/boot and first timing check as unfinished. Finish and test the declared build/run route. |
| Real QNX connection | at risk | The architecture is strong planned evidence. Deliver actual source/buildfiles/output and link them in Devpost; do not stop at shell screenshots. |
| Public allowed-host repository | at risk | Public GitHub is planned, not verified. Check logged out and submit the exact repo URL. |
| Open-source licence detected in About/top | at risk | Commit the actual MIT licence file for original Earshot code and verify GitHub detection. Preserve dependency licences separately. |
| All necessary code/assets/instructions | at risk | Weights are download-only in the plan. Pin revisions, hashes and retrieval; verify access. Literal rules say necessary assets belong in the repo: do not assume links alone settle every asset case. Document licensed external prerequisites and seek clarification for any unavoidable gap. |
| BUILD version/target/toolchain | at risk | Plan specifies them, but BUILD is still a deliverable. Test commands from a clean checkout with authorized QNX installation. |
| One category | yes | Robotics & Medical fits; select it on the actual form. |
| AI coding | yes | Explicit organizer acceptance found. Review/test the generated code; optional transparent disclosure is sensible but not a discovered mandatory field. |
| Originality on top of UW/qnx-hvf | at risk | Demonstrate actual mixer, failure handling, fitting, controls and measurements; credit upstream immediately. Different categories do not substitute for licence rights. |
| qnx-hvf / QEMU licence description | no | Tool/tests are Apache; patches/prebuilt QEMU are GPL. Correct the blanket Apache claim and preserve applicable source/notices if distributing binaries. |
| Model/tool/data attribution | at risk | ASSETS/CREDITS intentions are insufficient until exact files, revisions, licences and notices are recorded. Include LibriSpeech attribution in derived media distribution too. |
| CIPIC rights | at risk | Verify a reliable licence source for the exact data or replace it. Original URLs fetched here were gone. |
| QNX free licence and prize | yes | Organizer explicitly approves this use. Keep the licence valid; do not share credentials or publish the proprietary SDP as MIT. |
| Public application metrics | at risk | Reword evidence around Earshot's own code/results. Do not present priority tests as a QNX scheduler benchmark or import qnx-hvf OS timing results as blanket authorization. |
| High-risk application restriction | at risk | Keep a controlled research demo with no reliance on alarms/hearing protection. If intended scope could meet the high-risk definition, obtain written QNX clarification/consent before that use. No message was sent by this research task. |
| Under-three-minute public YouTube demo | at risk | Storyboard fits in principle. Finish/render/upload publicly and inspect exact duration and link while logged out. |
| Video shows actual target execution | at risk | Include guest operation while mixing/faults run, not just host precomputed audio or a mock UI. Explain captured-audio muxing and align it with the real run. |
| English materials | at risk | Plan is English, but does not explicitly require English captions/narration and all final testing docs. Add that constraint. |
| Music/trademark/recording permission | at risk | Synthetic music helps. Avoid unlicensed logos, copied media and identifiable recordings without appropriate rights. Plain technical attribution is not a licence to reproduce logos. |
| QNX bonus opt-in | at risk | No separate QNX-bonus checkbox was documented. Make the evidence case; inspect current live form rather than inventing an opt-in requirement. |
| Codelab bonus, if attempted | at risk | A PR is acceptable, but provide its URL in the designated field before closing. No official requirement for merge/acceptance found. |
| Prize stacking | yes | Plan's one-main/one-bonus/community statement is right. Explicitly treat Grand and category win as alternatives. |
| Access until judging ends | no | Add an explicit commitment to keep repository, assets, demo/testing access and instructions available through **Jan 29, 2027, 17:00 EST**. |
| Freeze submitted version | no | Add a submission commit/tag, reproducible asset revisions and retained video. Do not present later improvements as the submitted build. |
| Winner verification / forms | at risk | Be ready to verify identity and own contribution, return accurate forms promptly, and handle applicable receipt obligations. |

## 3. Disqualification risks, markdown risks and wrong claims

### Potential disqualification or non-acceptance

1. **Submitting a plan instead of a working entry.** The two documents promise extensive behavior but do not show the finished guest implementation or submission. The project must actually behave as submitted. The README's checked licence box does not prove installation/boot or inference.
2. **Publishing or distributing material without rights.** An MIT root licence does not relicense QEMU, QNX, CC BY audio or CIPIC. In particular, `make setup` should build the local QNX image from the reviewer's licensed installation; it must not silently distribute an unrestricted proprietary image or licence key. The plan does not presently say it will publish an image, so this is a conditional risk, not an accusation.
3. **Treating all evaluation output as unrestricted.** Earshot's own application tests are allowed under the organizer replies. A QNX-provided software evaluation/comparison is different. The claim that the kernel trace proves QNX universally guarantees the advertised deadlines overstates both evidence and the clarified publication scope.
4. **A high-risk intended use under the non-commercial licence.** The title and safety promises concern protection from danger and ear injury. That could invite scrutiny beyond a simulated demo. The licence does not grant blanket medical/safety deployment permission. A limited research prototype is not automatically disqualified; intended use needs to be accurate.
5. **Missing submission mechanics:** private repo, undetected/no licence file, missing build instructions/assets, no meaningful QNX evidence, non-public/non-YouTube video, missing English/translation, unsigned entry declarations, or missing the cutoff. None is cured by an attractive demo page.
6. **Misrepresentation:** showing precomputed/muxed output as though it were proven live behavior, printing expected `PASS 18/18` without real results, hiding failed checks, or claiming tested functionality that was cut. The plan's own transparency intentions are good; enforce them.

### Things likely to hurt judging

- **Absolute safety promises exceed the planned evidence.** “Never deaf to danger” conflicts with a target of 99% detection; “never too loud” is not established by a digital peak ceiling without acoustic calibration. These are audit observations from the plan, not new organizer thresholds. Use precise measured claims and avoid claiming clinical safety.
- **The scope threatens a complete experience.** The plan labels many features edge/stretch, yet its single gate includes their outcomes: HASPI, fitting, two-model fallback, CO/smoke events, million-block torture and boot startup. Cutting them while advertising all 18 passes would create a factual mismatch. Separate completed evidence from roadmap.
- **The clinical story is stronger than the proposed validation.** HASPI on synthetic scenes can support a research evaluation; it does not show clinical efficacy or safe personalized hearing aid fitting. The uncalibrated hearing check should remain clearly exploratory if shipped.
- **QNX feature name-count is not a criterion.** Demonstrate what a resource manager, policy, priority setting or restart mechanism contributes to the actual product. A count of APIs alone does not prove strong technology or coherent design.
- **The AI-on-Mac fallback changes the story.** A genuine QNX safety/audio component can still be eligible. If inference moves to the host, change all diagrams, process claims, video captions and measured-path descriptions. Do not continue claiming the model runs in QNX.
- **$0, solo work and physical hardware are not published weighted advantages.** They can enrich the story but do not replace the four scored criteria. No explicit VM scoring penalty was found; real-world credibility still depends on the evidence provided.
- **Borrowed-model novelty is not automatic.** The originality case should rest on Earshot's implemented contribution. Competitor comparisons and claims of being the only hearing entry were not independently audited here and should not appear as verified rule/judging facts.

### Corrections to claims in the two input documents

| Plan / README statement | Audit correction |
|---|---|
| Monday, December 15, 2026 | **Tuesday.** India cutoff falls just after midnight on Wednesday December 16. |
| Stage 1 is pass/fail on required parts | Pass/fail is correct; its express test is baseline viability/theme and applying the required technology. Required materials remain mandatory independently. |
| Technological Implementation breaks ties | Correct first step, incomplete procedure: proceed through the next criteria, then judge vote. |
| Four equal criteria / innovation 25% | Correct mathematical interpretation. The fourth criterion's actual question concerns creative QNX use and problem understanding; AI is not separately mandatory. |
| Video under three minutes, public YouTube | Correct practical standard. The translated forms' Vimeo wording is stale/conflicting and should not be followed. |
| Public GitHub repo | Valid chosen host, but GitLab and Bitbucket are also officially allowed. |
| Licence shown in About | Correct visibility requirement; include a real licence file, not just About text. |
| qnx-hvf / prebuilt QEMU treated as Apache | Incomplete/wrong for QEMU patches and prebuilt; those are GPL as the upstream README now explicitly says. |
| Every tool/asset is MIT, Apache, CC BY or CC0 | Overbroad: QNX is proprietary, QEMU has GPL components, CIPIC is unverified here, exact selected sound licences still need checking. Free of charge is not the same as open source. |
| A codelab PR is needed for the bonus | A PR is an accepted route; writing a qualifying tutorial and submitting its URL is the rule. An upstream PR is not the only possible hosting route. |
| One main + one bonus + Community Choice | Correct. It excludes simultaneous Grand and category Overall wins, and simultaneous wins of both bonuses. |
| `PASS 18/18`, million-block run, face/earbud camera shots, try-it page | Project-defined evidence/deliverables, not organizer hard requirements. Do not sacrifice the actual required submission to finish self-imposed extras. |
| AI may help judge entries | Permitted by rules; this says nothing about a guaranteed AI reviewer or a machine-readable heading requirement. AI development permission comes from the separate organizer reply. |

## 4. Submission form: what was actually found

**The current interactive English form was not accessible unauthenticated.** The exact English labels, present required flags, widget constraints, hidden conditional questions and final validation are therefore **not verified**. The official French page does provide two translated field lists, both fetched live. The following is the complete 26-item semantic inventory in their order, with my English translations. It is not a fabricated transcription of the English UI.

The Canada document's first labels include “Nom de la soumission” and “Accroche (140 caractères)”. Asterisk below preserves that document's marking; absence of an asterisk does not override a mandatory rule such as the YouTube demo. [FC](https://drive.google.com/file/d/1IKXa6ALxpK37EbbBq9_r_beGbCoBoQAt/view), [FF](https://drive.google.com/file/d/1CezPxGtkVKQNcMw7G16oBi87SAS1d_4J/view), linked by [FR](https://qnx.devpost.com/details/francais).

1. Submission name *
2. Tagline — 140 characters *
3. Technologies used
4. Teammates
5. Project description *
6. Project testing link
7. Image gallery
8. Demo-video link — the PDFs mention YouTube/Vimeo; **use public YouTube under current rules**
9. Terms acceptance checkbox *
10. Entrant type: individual / team / organization *
11. Entrant residence country *
12. Organization name, if applicable
13. New project or existing before November 2, 2026: new / existing *
14. For existing projects, prior work and in-period changes
15. Category — one of the five listed above *
16. Public GitHub/GitLab/Bitbucket repository URL *
17. Build/run instructions: QNX version, target, toolchain *
18. Explanation of meeting the technology requirement *
19. Upstream project URL — ports category
20. Pull-request URL if opened — ports category
21. Enter Best Codelab/Tutorial? yes + URL / no
22. Likelihood of using QNX again: five choices from very unlikely to very likely
23. Learning/skills gained: five choices from none to substantially
24. Entrant/team legal-majority confirmation *
25. Entrant/team eligible-jurisdiction confirmation *
26. Entrant/team promotion-entity employment/representation/agency exclusion confirmation *

Field 18's guidance asks entrants to identify products and roles and point to verifiable files/functions/output/demo evidence. Prepare an Earshot-specific answer with paths and timestamps; do not paste a list of every QNX API as a substitute.

No standalone QNX-technology-bonus opt-in or AI-use question appears in either translated list. No demo-file upload route is documented there. These are findings about the available documents, not a promise that the current English form cannot have changed.

## 5. Final 10-line summary

1. India and solo entry fit the rules; entrant age and conflicts still need verification.
2. Deadline is Tuesday Dec 15, 2026, 14:00 EST = Wednesday Dec 16, 00:30 IST; both plan files say the wrong weekday.
3. QNX 8.0 in QEMU is explicitly accepted; M4/HVF is not an eligibility blocker.
4. An organizer explicitly accepts AI coding assistants, and confirms cash prizes under the free non-commercial licence.
5. Publish a working public GitHub/GitLab/Bitbucket repo, a detected open-source licence, reproducible build/run docs and concrete QNX evidence.
6. Use an English, public YouTube demo shorter than 3:00; Vimeo wording in the translated form conflicts with the current rules and manager answer.
7. Measurements of Earshot's own application are allowed; QNX-provided software evaluations and high-risk intended use need separate licence attention.
8. Correct qnx-hvf's licence description: tools/tests Apache, QEMU patches/prebuilt GPL; verify CIPIC and all exact asset rights.
9. Pick one category; maximum one Overall prize, one bonus and Community Choice; enter the codelab URL explicitly if competing for that bonus.
10. Keep testing access through judging, freeze the submission version, and finish the actual form; 26 documented fields were found in official translations, not the gated English UI.

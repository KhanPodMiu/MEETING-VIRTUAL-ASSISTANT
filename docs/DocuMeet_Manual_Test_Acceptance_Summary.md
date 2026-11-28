# DocuMeet Manual Test Acceptance Summary

## Metadata

| Field | Value |
| --- | --- |
| Tester | Nguyễn Cao An Bình |
| Test date | 28 November 2026 |
| Test time | Individual timestamps are recorded in the run log; a complete session start/end time was not recorded |
| Timezone | Asia/Saigon (UTC+07:00) |
| Report prepared | 29 November 2026 |
| Tested commit | `88af4f47a8226d23965d7205f6d5246c9fa52336` |
| Tested checkout | `MEETING-VIRTUAL-ASSISTANT-E2E` |
| OS | Windows, build 26300.9974 (reported DisplayVersion: 26H2) |
| App or web | Both: Windows desktop app and browser web UI |
| Desktop runtime | Electron 45.5.0 |
| Web runtime | Microsoft Edge; exact browser version not recorded |
| Supporting runtime | Python 3.13.17; Node.js 24.14.0 |
| Current status | Tested cases summarized; full product acceptance remains pending |

## Overall result

The main meeting flow works on desktop and web. **Eight defects remain recorded**, especially in minutes accuracy, review navigation and DOCX upload. Results below apply to the observed cases, not every possible input.

## What was tested

| User flow | Desktop app | Web |
| --- | --- | --- |
| Start the app/site with guided setup | Started | Started |
| Enter meeting details and upload Markdown context | Works | Works |
| Generate agenda from planned points and context | Works | Partial |
| Edit/reorder agenda; warn on extra time; confirm | Works | Not tested |
| Record, stop and save the transcript | Works | Works |
| Inspect Captured items and live agenda progress | Observed | Observed |
| Generate, review and confirm minutes | Issues | Issues |
| Keep confirmed minutes after restart / page refresh | Works | Works |
| Edit archived minutes and reopen after restart | Works | Not tested |
| Create/rename workspace; file, unfile and drag minutes | Works | Not tested |
| Keep workspace assignment after restart; workspace deletion keeps minutes | Works | Not tested |
| Continue from a previous meeting without points/files | Works | Not tested |
| Open the same confirmed document across app and web | Works | Works |
| Reject blank topic and durations 0, 481 and 1.5 | Works | Not tested |
| Accept 1 minute; display Vietnamese names and agenda text | Works | Not tested |
| Accept 480 minutes and process DOCX context | Partial / issue | Not tested |
| Check saved minutes against database and cloud storage | Works | Not tested |

**Reading the results:** Works applies to the cases observed. Observed means the screen was checked but content correctness is not fully established. Partial means a limit or comparison remains.

Desktop persistence used full restarts; web used a hard refresh. Confirmed documents matched across runtimes, but review panels differed. At 480 minutes, draft creation worked; DOCX blocked agenda generation. Web topic grouping and recognition errors still need review. Audio used speaker-to-microphone playback.

## Defects

Eight recorded findings; occurrence varies. D05-D07 belong to the same web run. Full reproduction steps and screenshots remain in the detailed audit linked below.

### D01 - Spoken responsibilities disappear (Desktop)

Generate S02 minutes: three assignments present in the transcript are missing from the minutes. They should be retained. Observed once; a later run retained the two roles present in its transcript.

Evidence: E007-E008.

### D02 - Review reassurance is misleading (Desktop)

Inspect the same draft: the panel reports no missing owners, while action items have blank owners. The check should reflect the document being confirmed.

Evidence: E007.

### D03 - An agreed decision is omitted (Desktop)

Generate baseline S02 minutes: the agreement to use David's proposal is in Transcript/Captured, but Decisions says none were made. The agreement should appear.

Evidence: E019-E021.

### D04 - Back/Forward can block confirmation (Desktop)

Return from Captured to Review: the draft disappears and confirmation is blocked. **Audio, transcript and draft were retained; Ctrl+Shift+R restored access.** Seen once; the tester repeated the navigation multiple times later without reproducing it. The trigger remains unconfirmed; no fix is claimed.

Evidence: E022-E027, E087-E088.

### D05 - Task deadlines are wrong (Web)

Generate S06 minutes: several deadlines contradict the preserved commitments. For example, Henry's "tomorrow" should be 29 November, but the document says 1 December.

Evidence: E057-E059.

### D06 - A false conflict blocks saving (Web)

Review S06: one "by tomorrow" statement produces two conflicting date options using the same quote. A single statement should not be presented as two spoken deadlines.

Evidence: E056, E058.

### D07 - The selected correction is not saved in the document (Web)

Choose 29 November in that conflict: confirmation becomes available, but the document keeps 1 December, including after saving, refresh and desktop viewing. The chosen correction should reach the minutes.

Evidence: E060-E069.

### D08 - DOCX upload prevents agenda creation (Desktop)

Upload DOCX and generate: conversion fails with "Unsupported format" and no agenda. The supported file should be read. Two file examples are preserved; the tester reports more. The conversion failure was diagnosed; no fix was applied.

Evidence: E083-E086.

## UX improvements

- **UX01:** Replace "pending update" labels with useful status.
- **UX02:** Preserve review context and offer recovery without another recording.
- **UX03:** Add a warning dialog before confirming an agenda over budget.
- **UX04:** Let users rename minutes from the sidebar.

UX03 is an enhancement: the existing inline warning and over-budget confirmation are allowed by the current requirement. UX02 addresses the experience of D04, not a separate failure.

## What is still pending

Full README/documentation review; remaining web features; valid TXT/PDF uploads and bad/oversized files; pause/resume, network recovery and microphone permissions; silence, Vietnamese audio, long-input and document-instruction tests; export, demo video and cleanup.

An 80-page PDF fixture was prepared and read successfully by the local converter. No manual app upload/agenda result was supplied, so that test is still pending.

## Handoff

Prioritize minutes accuracy/correction and DOCX access; investigate D04 without requiring another recording. Recheck fixes on the affected runtimes. No runtime source or dependencies were changed during this audit.

Supporting records in the existing audit checkout:

- [Detailed audit and reproduction steps](../../MEETING-VIRTUAL-ASSISTANT-E2E/docs/audit/PRE_RELEASE_AUDIT.md)
- [Evidence index](../../MEETING-VIRTUAL-ASSISTANT-E2E/reports/pre_release_audit/EVIDENCE.md)
- [Coverage matrix](../../MEETING-VIRTUAL-ASSISTANT-E2E/reports/pre_release_audit/COVERAGE.md)
- [Run log and individual timestamps](../../MEETING-VIRTUAL-ASSISTANT-E2E/reports/pre_release_audit/RUN_LOG.md)

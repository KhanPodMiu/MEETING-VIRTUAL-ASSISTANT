# API contract

**Version 1.0.0.** This file is the reference for the HTTP and WebSocket API between the desktop
app and the backend. A change to a route, a schema or an event updates this file in the same commit.

- Base URL: `http://127.0.0.1:<port>/api/v1`. The desktop app starts the backend on a free port and
  passes the URL to the renderer (`window.documeet.backendUrl`); Docker publishes port 8000.
- JSON everywhere except the document upload (`multipart/form-data`).
- Times are ISO 8601 strings with an offset (`2026-12-08T09:00:00+07:00`); dates are `YYYY-MM-DD`.
- CORS allows `app://documeet` (the packaged renderer) and `http://localhost:5173` (`npm run dev`).
  Set `MIA_CORS_ORIGINS` (comma-separated) to change it.
- The OpenAPI page of a running backend is at `/docs`.

## Errors

Every failure has the same body:

```json
{ "error": { "code": "MEETING_NOT_FOUND", "message": "No meeting with id m-1", "details": {} } }
```

The app branches on `code`, never on `message`.

| Status | Code | When |
|---|---|---|
| 400 | `VALIDATION_ERROR` | A value the backend refuses: empty question, bad workspace name/icon/colour, unknown setting |
| 404 | `MEETING_NOT_FOUND` | No such meeting (also for `previous_meeting_id`) |
| 404 | `WORKSPACE_NOT_FOUND` | No such workspace |
| 404 | `SEGMENT_NOT_FOUND` | `?after=` names a segment that does not exist |
| 404 | `CONFLICT_NOT_FOUND` | No such conflict |
| 409 | `INVALID_MEETING_STATE` | The action is not allowed in the meeting's current status (see [Lifecycle](#meeting-lifecycle)) |
| 409 | `TRANSCRIPT_NOT_FOUND` | Extractions or minutes asked for before there is a transcript |
| 409 | `MINUTES_NOT_READY` | Minutes read, edited or confirmed before they were generated |
| 409 | `UNRESOLVED_CONFLICTS` | Minutes confirmed while a conflict is still open |
| 409 | `CONFLICT_ALREADY_RESOLVED` | The conflict was resolved already |
| 413 | `FILE_TOO_LARGE` | A document over 10 MB |
| 415 | `UNSUPPORTED_FILE_TYPE` | Not `.md`, `.txt`, `.pdf` or `.docx`, or the file could not be read |
| 422 | `VALIDATION_ERROR` | The request body or query does not match its schema; `details.errors` lists the fields |
| 422 | `INVALID_TYPE` | `?type=` holds an unknown extraction type |
| 422 | `INVALID_CHOICE` | `chosen_value` is not one of the conflict's options |
| 422 | `LLM_BAD_OUTPUT` | Every model answered, but never with JSON that fits the expected schema |
| 502 | `ARCHIVE_FAILED` | The meeting folder could not be archived; the minutes stay unconfirmed |
| 503 | `LLM_UNAVAILABLE` | Every model provider failed (missing key, rate limit, outage) |

## Meeting lifecycle

`draft` → `ready` (agenda confirmed) → `live` ⇄ `paused` → `processing` (transcript saved) → `review` (minutes
generated) → `archived` (minutes confirmed). Generating the agenda again moves `ready` back to `draft`; a live
run that ends without a transcript moves the meeting back to `ready`. The diagram is in
[architecture.md](architecture.md#meeting-lifecycle).

| Action | Allowed in |
|---|---|
| Upload a document | any status |
| Generate the agenda / confirm the agenda | `draft`, `ready` |
| Open the live socket | `ready` (and no other meeting recording) |
| Ask a question | `live`, `paused` |
| Read extractions | `live`, `paused`, `processing`, `review`, `archived` |
| Resolve a conflict | `live`, `paused`, `processing`, `review` |
| Generate the minutes | `processing`, `review` |
| Edit the minutes | `review`, `archived` |
| Confirm the minutes | `review` |
| Put the meeting in a workspace | `archived` |

If the backend stops while a meeting is `live` or `paused`, it moves the meeting to `processing`
(when audio or a transcript was saved) or back to `ready` at the next start.

## Schemas

Fields marked `?` can be `null`.

**Meeting**: `id`, `topic`, `language` (`vi` \| `en`), `duration_minutes`, `status`
(`draft` \| `ready` \| `live` \| `paused` \| `processing` \| `review` \| `archived`), `planned_points: string[]`,
`previous_meeting_id?`, `created_at`, `started_at?`, `ended_at?`, `workspace_id?`

**Document**: `id` (`doc_001`…), `meeting_id`, `filename`, `mime_type`, `size_bytes`, `uploaded_at`

**AgendaItem**: `id` (`agd_001` generated, `agd_m001` added by hand), `meeting_id`, `title`, `description?`,
`source` (`planned_point` \| `document` \| `carry_over` \| `manual`), `importance?`, `urgency?`, `relevance?`,
`priority_score?`, `estimated_minutes?`, `order`, `state` (`not_discussed` \| `in_progress` \| `discussed` \| `concluded`),
`started_at?`, `ended_at?`, `needs_confirmation`

**Segment**: `id` (`seg_001`…), `meeting_id`, `start_seconds?`, `end_seconds?` (seconds since the start, pauses
excluded), `speaker?`, `text`, `language?`, `confidence?`, `is_low_confidence`

**Evidence**: `segment_ids: string[]`, `quote` (a verbatim part of those segments)

**Extraction**: `id`, `meeting_id`, `type` (`decision` \| `action_item` \| `deadline` \| `unresolved_issue`), `content`,
`assignee?`, `deadline?` (`YYYY-MM-DD`), `agenda_item_id?`, `evidence: Evidence`, `missing_fields: string[]`,
`is_low_confidence`, `needs_confirmation`, `task_id?`

**Conflict**: `id`, `meeting_id`, `task_id?`, `extraction_id`, `field` (`assignee` \| `deadline`),
`options: { value, evidence: Evidence }[]`, `resolved`, `chosen_value?`

**Minutes**: `meeting_id`, `status` (`draft` \| `confirmed`), `summary`, `decisions: string[]`,
`action_items: { task, assignee?, due?, quote }[]`, `unresolved_issues: string[]`, `markdown`, `updated_at`

**Answer**: `intent` (`time_progress` \| `meeting_information` \| `idea_suggestion`), `answer`,
`sources: string[]` (segment ids), `is_ai_suggestion`

**Workspace**: `id`, `name` (1–60 chars), `icon`, `color` (1–32 lowercase letters, digits or dashes), `created_at`

**SettingKey**: `name`, `is_set`, `source?` (`settings` = saved in the app \| `env` = environment / `.env`), `hint?`
(the last characters, e.g. `…1234`). A key's value is never returned.

## REST endpoints

### Health

| Method | Path | Response |
|---|---|---|
| GET | `/health` | `{ "status": "ok" }` |

### Meetings

| Method | Path | Body | Response |
|---|---|---|---|
| GET | `/meetings?status=&limit=50` | | `{ items: Meeting[] }`, newest first; `limit` 1–200 |
| POST | `/meetings` | `{ topic, language, duration_minutes (1–480), planned_points?: string[], previous_meeting_id? }` | 201 `Meeting` (`draft`) |
| GET | `/meetings/{id}` | | `Meeting` |
| PUT | `/meetings/{id}/workspace` | `{ workspace_id? }` (`null` takes it out) | `Meeting` |
| POST | `/meetings/{id}/documents` | multipart field `file` | 201 `Document` |
| GET | `/meetings/{id}/transcript?after=seg_003` | | `{ segments: Segment[] }`, only those after `after` when given |
| POST | `/meetings/{id}/ask` | `{ question }` | `Answer` |

`previous_meeting_id` points to an earlier meeting; its summary, open issues and unfinished action items are
given to the agenda generator, which can propose them again as `carry_over` items.

Time questions ("how much time is left?") are answered from the agenda without the LLM. Other answers cite
transcript segments; an `idea_suggestion` is the model's own idea and must be shown as such.

### Agenda

| Method | Path | Body | Response |
|---|---|---|---|
| GET | `/meetings/{id}/agenda` | | `{ items: AgendaItem[] }` |
| POST | `/meetings/{id}/agenda/generate` | | `{ items: AgendaItem[], dropped: { title, reason, estimated_minutes? }[], total_estimated_minutes, duration_minutes }` |
| PUT | `/meetings/{id}/agenda` | `{ items: { id?, title, estimated_minutes (1–480), order }[] }` | `{ items: AgendaItem[] }` |

`generate` proposes items from the planned points, the uploaded documents and the previous meeting, and moves
the meeting back to `draft`. Items that do not fit the duration are listed in `dropped`
(`reason: "exceeds_remaining_time"`). Nothing is final until `PUT`.

`PUT` is the user's confirmation. The body is the **full** list in the order wanted: an item with an `id` keeps
it, an item without one is a manual item, an item left out is removed. The meeting becomes `ready`.

### Extractions and conflicts

| Method | Path | Body | Response |
|---|---|---|---|
| GET | `/meetings/{id}/extractions?type=decision,action_item` | | `{ items: Extraction[] }` |
| GET | `/meetings/{id}/conflicts` | | `{ items: Conflict[] }` |
| POST | `/meetings/{id}/conflicts/{conflict_id}/resolve` | `{ chosen_value }` | `Conflict` (resolved) |

During the meeting, extractions come from the live analysis. After it (`processing` and later), the first read
also covers the sentences the live passes had not reached, so it can call the LLM and take a while.

A conflict appears when two different values are said for an action item's `assignee` or `deadline`. Resolving
it writes the chosen value into the extraction.

### Minutes

| Method | Path | Body | Response |
|---|---|---|---|
| POST | `/meetings/{id}/minutes/generate` | | `Minutes` (`draft`); the meeting becomes `review` |
| GET | `/meetings/{id}/minutes` | | `Minutes` |
| PUT | `/meetings/{id}/minutes` | `{ markdown }` | `Minutes` |
| POST | `/meetings/{id}/minutes/confirm` | | `Meeting` (`archived`) |

`confirm` copies the meeting folder to `<MIA_DATA_DIR>/archive/<meeting_id>/`, marks the minutes `confirmed`
and removes the meeting's working files (recording, transcript text, Markdown); its records stay.

### Workspaces

| Method | Path | Body | Response |
|---|---|---|---|
| GET | `/workspaces` | | `{ items: Workspace[] }` |
| POST | `/workspaces` | `{ name, icon?: "folder", color?: "violet" }` | 201 `Workspace` |
| PATCH | `/workspaces/{id}` | `{ name?, icon?, color? }` | `Workspace` |
| DELETE | `/workspaces/{id}` | | `{ items: Workspace[] }` (the rest); its meetings stay, without a workspace |

### Settings

| Method | Path | Body | Response |
|---|---|---|---|
| GET | `/settings` | | `{ keys: SettingKey[] }` |
| PUT | `/settings` | `{ values: { "GROQ_API_KEY": "gsk_…" \| null } }` | `{ keys: SettingKey[] }` |

Keys: `ELEVENLABS_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`. A string saves the key in
`<MIA_DATA_DIR>/settings.json` (it wins over the environment); `null` removes the saved one.

## WebSocket: live meeting

`ws://127.0.0.1:<port>/ws/meetings/{id}/live`

Opening the socket starts the recording. The meeting must be `ready` and no other meeting may be recording;
otherwise the server sends one `error` event (`seq` 0) and closes with code 1008.

### App → server

```json
{ "type": "pause" }   { "type": "resume" }   { "type": "stop" }
```

Closing the socket before `done` abandons the run: the meeting goes back to `ready` and nothing is saved; the
next run starts a new transcript.

### Server → app

Every message is an envelope; `seq` counts from 1 for each run.

```json
{ "type": "segment", "meeting_id": "m-1", "seq": 7, "at": "2026-12-08T09:03:12+07:00", "data": { … } }
```

| `type` | `data` |
|---|---|
| `ready` | `{ message }`: the microphone and the speech-to-text session are on; the meeting is `live` |
| `level` | `{ level: 0–100, dbfs }`: microphone level, a few times a second |
| `partial` | `{ text }`: the sentence being spoken, replaced by the next `partial` or `segment` |
| `segment` | `Segment`: a committed sentence |
| `paused` / `resumed` | `{ message }`: the meeting is `paused` / `live` |
| `stopping` | `{ message }`: the microphone is off; the last sentence is being finished |
| `agenda.item_state` | `{ agenda_item_id, from, to, evidence: Evidence }` |
| `extraction.created` / `extraction.updated` | `Extraction` |
| `conflict.created` | `Conflict` |
| `done` | `{ transcript, segments: Segment[] }`: the transcript is saved; the meeting is `processing` |
| `error` | `{ code, message }`: the run failed; the meeting goes back to `ready` |

Every third committed sentence starts an analysis (agenda tracking, then extraction) unless one is still
running. A failed analysis is logged and retried with the next one; it never stops the recording.

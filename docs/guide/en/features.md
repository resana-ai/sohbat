# Sohbat · Features

[Introduction](index.md) · **Features** · [AI agents](agents.md) · [Interfaces](interfaces.md) · [Deployment](deployment.md) · [فارسی](../fa/features.md)

Prepare a support interview with a published kit and a text round. Inspect instructions and the human alternative before inviting anyone. After the interview, compare the evidence with the published rubric.

<p align="center"><img src="../figures/features.svg" alt="First task, feature index and AI assistant" width="496"></p>

| Guide | Before you start |
| --- | --- |
| [Rehearse a two-minute answer](features.md#topic-star-rehearsal) | A learner opens Practice → Two-minute STAR rehearsal and chooses an interview role. |
| [Start a practice interview](features.md#topic-practice-interview) | A learner with practice quota opens Practice and signs in to start. |
| [Work on one answer](features.md#topic-feedback-retry) | After practice, open a completed session in the practice history and wait for feedback. |
| [Schedule practice days](features.md#topic-practice-plan) | A signed-in learner opens Practice → Practice plan. |
| [Create an interview kit](features.md#topic-structured-kit) | An authorized hiring team member opens Interview kits → New kit. |
| [Build an interview question bank](features.md#topic-question-bank) | Open Hiring → Question bank in the organization that owns the interview. Decide which competency a good answer should demonstrate. |
| [Set up an interview round](features.md#topic-interview-round) | A recruiter with a published kit opens Interviews → New interview. |
| [Invite applicants](features.md#topic-interview-invitations) | A recruiter opens a configured interview round and selects Invite. |
| [Handle a request for a person](features.md#topic-human-alternative) | An authorized team member opens Requests and checks the alternative-path and human-review queues. |
| [Take notes in a live interview](features.md#topic-live-consent) | An interviewer with a kit opens Live interviews and selects a scheduled session. |
| [Review evidence and correct a transcript](features.md#topic-report-review) | Authorized reviewers open the candidate report in an interview round. |
| [Read aggregate progression rates](features.md#topic-fairness-review) | An authorized employer opens Fairness and selects an interview round with recorded decisions. |
| [Check your connection and microphone before joining](features.md#topic-room-preparation) | On the device you will use for the interview, open the Sohbat room home page. Leave the private invitation in your inbox for now. You can run either check without signing in. |

![Sohbat](../../images/workspace.png)

Sohbat links a question kit to rounds and interview records. Confirm recording consent and offer a human alternative when needed.

<a id="topic-star-rehearsal"></a>

## Rehearse a two-minute answer

<p align="center"><img src="../figures/guide-star-rehearsal.svg" alt="Rehearse a two-minute answer" width="496"></p>

A learner opens Practice → Two-minute STAR rehearsal and chooses an interview role.

### Steps

1. Use Situation, Task, Action and Result to write four notes about one real example.
2. Start the timer, rehearse aloud and pause or reset as needed.

### Worked example

In a two-minute rehearsal, Nima explains how he cleared an order backlog. He writes one line about the delay, his target, how he split the queue and the result.

Pause after the first minute. If the story is still about the delay, shorten the introduction so there is time to say that the backlog dropped from 40 orders to 6.

### Check the result

Save notes downloads the outline. Open Full role practice to start a separate interview. The rehearsal itself does not record an interview.

> **Field note**
>
> If two minutes pass before you reach the result, shorten the background to one sentence and rehearse the same example again.

[Interactive chapter](../../explore.html?lang=en#guide/star-rehearsal) · [All features](features.md)

<a id="topic-practice-interview"></a>

## Start a practice interview

<p align="center"><img src="../figures/guide-practice-interview.svg" alt="Start a practice interview" width="496"></p>

A learner with practice quota opens Practice and signs in to start.

### Steps

1. Filter templates by role, type and duration or paste a public job ad to generate questions.
2. Preview the questions and remove irrelevant ones before choosing language and mode.

### Worked example

On a crowded train, Nasim chooses a 15-minute customer support practice in Persian and answers by text.

Check that the first question is in Persian and accepts a typed reply. Keep the practice separate from any employer invitation.

### Check the result

Text is always available. Voice depends on browser support. If a model is unavailable, the question preview can identify a rules-based fallback.

> **Field note**
>
> If voice mode isn’t available, switch to text and keep the same role and language for this practice.

### Related API operations and tools

- [`GET /v1/practice/templates`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=get+%2Fv1%2Fpractice%2Ftemplates)
- [`POST /v1/practice/sessions`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=post+%2Fv1%2Fpractice%2Fsessions)
- [`POST /v1/sessions/{session_id}/text-turns`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=post+%2Fv1%2Fsessions%2F%7Bsession_id%7D%2Ftext-turns)
- [`sohbat.list_practice_templates`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=read+sohbat.list_practice_templates)
- [`sohbat.start_practice`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=write+sohbat.start_practice)

[Interactive chapter](../../explore.html?lang=en#guide/practice-interview) · [All features](features.md)

<a id="topic-feedback-retry"></a>

## Work on one answer

<p align="center"><img src="../figures/guide-feedback-retry.svg" alt="Work on one answer" width="496"></p>

After practice, open a completed session in the practice history and wait for feedback.

### Steps

1. Read the quoted evidence for each question.
2. Compare the four STAR sections, identify a missing detail and use Retry to practise that question again.

### Worked example

The review highlights Yalda’s statement “We improved support.” She retries the same question and describes the triage checklist she wrote.

Compare both replies. The new answer should explain Yalda’s own action and how it changed the first response time.

### Check the result

Retry uses a fraction of a practice session. Rules-based feedback is labelled. Use your own facts to add context where the answer was too short.

> **Field note**
>
> If feedback calls your answer vague, reread the quoted words. In your retry, name one action you took and what changed.

### Related API operations and tools

- [`GET /v1/practice/sessions/{session_id}/feedback`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=get+%2Fv1%2Fpractice%2Fsessions%2F%7Bsession_id%7D%2Ffeedback)
- [`POST /v1/practice/sessions/{session_id}/retry`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=post+%2Fv1%2Fpractice%2Fsessions%2F%7Bsession_id%7D%2Fretry)
- [`sohbat.get_practice_feedback`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=read+sohbat.get_practice_feedback)
- [`sohbat.retry_practice_question`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=write+sohbat.retry_practice_question)

[Interactive chapter](../../explore.html?lang=en#guide/feedback-retry) · [All features](features.md)

<a id="topic-practice-plan"></a>

## Schedule practice days

<p align="center"><img src="../figures/guide-practice-plan.svg" alt="Schedule practice days" width="496"></p>

A signed-in learner opens Practice → Practice plan.

### Steps

1. Set the interview date, minutes available per day and free weekdays.
2. Select a reminder time and a supported channel, then create the plan.

### Worked example

Reza has an interview next Thursday. He sets aside 20 minutes on his free days and chooses an 18:30 reminder.

Check which sessions fall before Thursday. If Wednesday becomes a workday, update the available days and inspect the remaining plan.

### Check the result

The schedule prioritizes weaker competencies. Reminders respect quiet hours and pause after three unanswered days. Move the date if the interview changes.

> **Field note**
>
> If reminders stop after a few days, check the plan for a pause and choose a time outside quiet hours.

### Related API operations and tools

- [`POST /v1/practice/plans`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=post+%2Fv1%2Fpractice%2Fplans)
- [`GET /v1/practice/plans/{plan_id}`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=get+%2Fv1%2Fpractice%2Fplans%2F%7Bplan_id%7D)
- [`sohbat.create_practice_plan`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=write+sohbat.create_practice_plan)
- [`sohbat.update_practice_plan`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=write+sohbat.update_practice_plan)

[Interactive chapter](../../explore.html?lang=en#guide/practice-plan) · [All features](features.md)

<a id="topic-structured-kit"></a>

## Create an interview kit

<p align="center"><img src="../figures/guide-structured-kit.svg" alt="Create an interview kit" width="496"></p>

An authorized hiring team member opens Interview kits → New kit.

### Steps

1. Start from a template, an ad or an empty kit.
2. Add competencies and rubric levels, then assign each question to a competency.
3. Set time limits and approved follow-ups before saving.

### Worked example

For a support role, Sima adds a question about an angry caller and defines what a strong de-escalation answer includes. She previews the revised kit.

Resolve any wording warnings and check that the preview gives time to explain both the action and its outcome before publishing this version.

### Check the result

Review any generated draft. Remove blocked questions about sensitive personal characteristics before publishing. Reopening creates a new version and leaves active rounds unchanged. To publish with the assistant, review get_kit and provide its version as expected_version. If someone edits the draft, reopen it and review the changes before approving. Use search_kit_versions to find a published scorecard.

> **Field note**
>
> If a published question hasn’t changed, check the version attached to the interview round. A revised kit applies to a new round.

### Related API operations and tools

- [`POST /v1/kits/{kit_id}/lint`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=post+%2Fv1%2Fkits%2F%7Bkit_id%7D%2Flint)
- [`POST /v1/kits/{kit_id}/preview-sessions`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=post+%2Fv1%2Fkits%2F%7Bkit_id%7D%2Fpreview-sessions)
- [`POST /v1/kits/{kit_id}/publish`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=post+%2Fv1%2Fkits%2F%7Bkit_id%7D%2Fpublish)
- [`sohbat.check_kit`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=read+sohbat.check_kit)
- [`sohbat.preview_kit`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=write+sohbat.preview_kit)

[Interactive chapter](../../explore.html?lang=en#guide/structured-kit) · [All features](features.md)

<a id="topic-question-bank"></a>

## Build an interview question bank

<p align="center"><img src="../figures/guide-question-bank.svg" alt="Build an interview question bank" width="496"></p>

Open Hiring → Question bank in the organization that owns the interview. Decide which competency a good answer should demonstrate.

### Steps

1. Name the competency and enter the required Persian question.
2. Add an English version if needed.
3. Choose behavioral, technical or situational.
4. Enter up to four follow-up prompts, one per line, with at most 400 characters each.

### Worked example

For incident handling, ask a support lead to describe a recent outage. Add two follow-ups asking what they checked first and how they told customers about the recovery.

Find one question card with the intended competency and two separate follow-ups. A question in the bank does not by itself start a round or invite a candidate.

### Check the result

Choose Add to bank. Locate the new question by its competency, read its wording in the interview language and inspect the status badge. Review any warning before using the question in an interview.

> **Field note**
>
> Write follow-ups that ask for observable actions. Read the card in each interview language before preparing the kit.

### Related API operations and tools

- [`GET /v1/question-bank`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=get+%2Fv1%2Fquestion-bank)
- [`POST /v1/question-bank`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=post+%2Fv1%2Fquestion-bank)
- [`sohbat.list_question_bank`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=read+sohbat.list_question_bank)
- [`sohbat.add_bank_question`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=write+sohbat.add_bank_question)

[Interactive chapter](../../explore.html?lang=en#guide/question-bank) · [All features](features.md)

<a id="topic-interview-round"></a>

## Set up an interview round

<p align="center"><img src="../figures/guide-interview-round.svg" alt="Set up an interview round" width="496"></p>

A recruiter with a published kit opens Interviews → New interview.

### Steps

1. Select the kit, enter the company and deadline, and add an email or phone for candidates who request a human alternative.
2. Choose allowed modes and review any additional notice.

### Worked example

A recruiting team opens a second round for customer success. Elaheh selects the revised kit and enters the recruiting desk’s contact for a human interview.

Read back the round details. If it points to the earlier kit or lacks the alternative contact, correct it before inviting anyone.

### Check the result

The round uses one locked kit version and question order. Extra text follows the standard AI disclosure. Candidates can still ask for a person.

> **Field note**
>
> If candidates can’t find the human alternative, check the contact number or email in the round settings before inviting more people.

### Related API operations and tools

- [`GET /v1/kits/{kit_id}/versions`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=get+%2Fv1%2Fkits%2F%7Bkit_id%7D%2Fversions)
- [`GET /v1/interviews/{interview_id}`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=get+%2Fv1%2Finterviews%2F%7Binterview_id%7D)
- [`sohbat.list_kit_versions`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=read+sohbat.list_kit_versions)
- [`sohbat.get_interview`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=read+sohbat.get_interview)

[Interactive chapter](../../explore.html?lang=en#guide/interview-round) · [All features](features.md)

<a id="topic-interview-invitations"></a>

## Invite applicants

<p align="center"><img src="../figures/guide-interview-invitations.svg" alt="Invite applicants" width="496"></p>

A recruiter opens a configured interview round and selects Invite.

### Steps

1. Enter the candidate’s name, phone or email and optional external reference.
2. Choose the delivery channel.
3. For a group, prepare a CSV using the columns shown on the screen and review it before sending.

### Worked example

A team has 560 candidates for the same round. Kian prepares a CSV with 500 candidates and a second one with 60, both with the required column headings.

Review the accepted and rejected rows from each import. Correct only rejected rows after checking the invitation list for duplicates.

### Check the result

A CSV accepts up to 500 rows. For rounds with a public link, rotating the link disables the old address while existing sessions continue.

> **Field note**
>
> If a large CSV won’t load, split it into files of at most 500 rows and include the required headers in each file.

### Related API operations and tools

- [`POST /v1/interviews/{interview_id}/invitation-imports`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=post+%2Fv1%2Finterviews%2F%7Binterview_id%7D%2Finvitation-imports)
- [`GET /v1/invitations/{invitation_id}`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=get+%2Fv1%2Finvitations%2F%7Binvitation_id%7D)
- [`sohbat.invite_candidates_from_list`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=outward+sohbat.invite_candidates_from_list)
- [`sohbat.list_invitations`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=read+sohbat.list_invitations)

[Interactive chapter](../../explore.html?lang=en#guide/interview-invitations) · [All features](features.md)

<a id="topic-human-alternative"></a>

## Handle a request for a person

<p align="center"><img src="../figures/guide-human-alternative.svg" alt="Handle a request for a person" width="496"></p>

An authorized team member opens Requests and checks the alternative-path and human-review queues.

### Steps

1. Open the pending request.
2. Review the contact arrangement and record whether a human alternative was offered.
3. Check outstanding human-review deadlines separately.

### Worked example

Mahdi requests a conversation with a recruiter instead of the automated interview. Parisa finds the matching request and records the proposed arrangement.

Check that the reply belongs to Mahdi’s invitation. Verify how the deadline changed before asking him to take another step.

### Check the result

Candidates can request a person without explaining why. The invitation deadline pauses while an alternative request awaits a response.

> **Field note**
>
> If an invitation deadline looks paused, check the alternative-path queue and record the response on the matching request.

### Related API operations and tools

- [`POST /v1/room/{token}/alternative-request`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=post+%2Fv1%2Froom%2F%7Btoken%7D%2Falternative-request)
- [`GET /v1/alternative-requests`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=get+%2Fv1%2Falternative-requests)
- [`POST /v1/alternative-requests/{request_id}/resolve`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=post+%2Fv1%2Falternative-requests%2F%7Brequest_id%7D%2Fresolve)
- [`sohbat.list_alternative_requests`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=read+sohbat.list_alternative_requests)
- [`sohbat.resolve_alternative_request`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=outward+sohbat.resolve_alternative_request)

[Interactive chapter](../../explore.html?lang=en#guide/human-alternative) · [All features](features.md)

<a id="topic-live-consent"></a>

## Take notes in a live interview

<p align="center"><img src="../figures/guide-live-consent.svg" alt="Take notes in a live interview" width="496"></p>

An interviewer with a kit opens Live interviews and selects a scheduled session.

### Steps

1. Confirm each participant’s consent before starting transcription.
2. Without full consent, use manual notes only.
3. Track competency coverage and add a quick note when evidence appears.

### Worked example

A candidate and interviewer agreed to transcription. An additional panelist joins later, so Darya checks the updated participant consents.

If the new participant has not agreed, keep to manual notes. Check recording permission separately before saving any audio.

### Check the result

No scores are suggested during the interview. Stop the session before reviewing the draft scorecard. Verify each score before submitting it.

> **Field note**
>
> If transcription is unavailable because one participant hasn’t agreed, keep taking manual notes. Check consent again if participants change.

### Related API operations and tools

- [`GET /v1/live-sessions/{live_id}`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=get+%2Fv1%2Flive-sessions%2F%7Blive_id%7D)
- [`POST /v1/live-sessions/{live_id}/consent`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=post+%2Fv1%2Flive-sessions%2F%7Blive_id%7D%2Fconsent)
- [`sohbat.get_live_interview`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=read+sohbat.get_live_interview)

[Interactive chapter](../../explore.html?lang=en#guide/live-consent) · [All features](features.md)

<a id="topic-report-review"></a>

## Review evidence and correct a transcript

<p align="center"><img src="../figures/guide-report-review.svg" alt="Review evidence and correct a transcript" width="496"></p>

Authorized reviewers open the candidate report in an interview round.

### Steps

1. Read the transcript and cited evidence.
2. Where transcription is wrong, enter a correction and reason.
3. Review the affected competencies again, then record the human decision.

### Worked example

The transcript says the candidate handled 15 cases, but the reviewer confirms the answer was 50. She records the correction and why it matters.

Reopen the workload competency and compare the quotation with the corrected text before signing off on the human review.

### Check the result

Corrections retain a history. Compare candidates by competency and check for different kit versions. Comparison does not produce an overall ranking.

> **Field note**
>
> If a score still relies on a mistranscribed word, record the correction and reason, then revisit each competency that quotes it.

### Related API operations and tools

- [`GET /v1/sessions/{session_id}/transcript`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=get+%2Fv1%2Fsessions%2F%7Bsession_id%7D%2Ftranscript)
- [`POST /v1/sessions/{session_id}/transcript-corrections`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=post+%2Fv1%2Fsessions%2F%7Bsession_id%7D%2Ftranscript-corrections)
- [`GET /v1/sessions/{session_id}/report`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=get+%2Fv1%2Fsessions%2F%7Bsession_id%7D%2Freport)
- [`sohbat.correct_transcript`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=critical+sohbat.correct_transcript)
- [`sohbat.get_interview_report`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=read+sohbat.get_interview_report)

[Interactive chapter](../../explore.html?lang=en#guide/report-review) · [All features](features.md)

<a id="topic-fairness-review"></a>

## Read aggregate progression rates

<p align="center"><img src="../figures/guide-fairness-review.svg" alt="Read aggregate progression rates" width="496"></p>

An authorized employer opens Fairness and selects an interview round with recorded decisions.

### Steps

1. Show the report and compare progression by interview mode, language and network profile.
2. Inspect group size before interpreting differences.

### Worked example

The spring round lists 40 invitations in one group, but only 18 decisions. Sina checks the fairness view for the same round.

The group stays hidden below 20 decisions. Wait for enough completed decisions before comparing progression rates.

### Check the result

At least 20 people with decisions are needed. Small groups can be suppressed for privacy. Use differences to review the process without inferring any individual’s outcome.

> **Field note**
>
> If the report stays empty despite many invitations, count completed decisions in the selected round. Invitations alone don’t satisfy the minimum.

### Related API operations and tools

- [`GET /v1/org/fairness`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=get+%2Fv1%2Forg%2Ffairness)
- [`sohbat.get_fairness_report`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=tools&item=read+sohbat.get_fairness_report)

[Interactive chapter](../../explore.html?lang=en#guide/fairness-review) · [All features](features.md)

<a id="topic-room-preparation"></a>

## Check your connection and microphone before joining

<p align="center"><img src="../figures/guide-room-preparation.svg" alt="Check your connection and microphone before joining" width="496"></p>

On the device you will use for the interview, open the Sohbat room home page. Leave the private invitation in your inbox for now. You can run either check without signing in.

### Steps

1. Choose Check connection and wait for the three requests to finish.
2. If the result is slow, switch networks and choose Check again.
3. For audio, choose Test the microphone and speak for three seconds.
4. Watch the meter or choose Stop listening at any time.

![Check your connection and microphone before joining](../../images/preparation.png)

### Worked example

At home, Leila measures 140, 720 and 185 ms. The page shows 185 ms, the middle value once the three times are sorted. She tries again from the room where she plans to speak.

One slow request can disappear in the median. If the result varies between attempts, try a different connection or plan to answer in text. The reading only describes the connection at the time of the check.

### Check the result

Look for the round-trip time and a moving meter. If the meter stays flat, check the input device and mute switch. You can still type if you decline microphone access. When you are ready, open the invitation to see which other reply modes are available.

> **Field note**
>
> The microphone check uses a local level meter. The camera stays off and no audio file is saved or uploaded. Neither check starts the interview timer.

### Related API operations and tools

- [`GET /v1/public/room-preparation`](../../../apps/web/public/reference/index.html?lang=en&product=sohbat&section=api&item=get+%2Fv1%2Fpublic%2Froom-preparation)

[Interactive chapter](../../explore.html?lang=en#guide/room-preparation) · [All features](features.md)

[Introduction](index.md) · **Features** · [AI agents](agents.md) · [Interfaces](interfaces.md) · [Deployment](deployment.md)

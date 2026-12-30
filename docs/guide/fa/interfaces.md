# صحبت · رابط‌ها

[معرفی](index.md) · [امکانات](features.md) · [دستیار و عامل‌ها](agents.md) · **رابط‌ها** · [راه‌اندازی](deployment.md) · [English](../en/interfaces.md)

در هسته، دورها را کنار نوع جلسهٔ وقت و آزمون‌های توان ببینید. پیش از استفاده از لینک رزرو، نسخهٔ مجموعه‌سؤال را بررسی کنید.

<p align="center"><img src="../figures/connections.svg" alt="اتصال و تبادل رویداد" width="496"></p>

برای هر درخواست از نشانی سرویس همان محیط و توکن مختص مخاطب آن استفاده کنید. الگوی مسیر را با شناسهٔ پروندهٔ مجاز پر کنید. روش، پارامترها و پاسخ را در مرجع تعاملی بخوانید.

[مرجع تعاملی](../../../apps/web/public/reference/index.html) · [اتصال‌ها](../../explore.html?lang=fa#connections) · [فیلتر ابزارها](../../explore.html?lang=fa#tools)

## دامنه‌های دسترسی

خط تیره یعنی این ویژگی در شرح عمومی آن دامنه ثبت نشده است. مجوز مؤثر را در نشست جاری بررسی کنید.

| دامنه | کاربرد | دستیار | فقط کارکنان |
| --- | --- | --- | --- |
| `sohbat.practice:write` | تمرین مصاحبه، برنامه و پیشرفت | بله | — |
| `sohbat.kits:read` | دیدن Kitهای مصاحبه و بانک سؤال | بله | — |
| `sohbat.kits:write` | ساخت و ویرایش Kitهای مصاحبه | بله | — |
| `sohbat.interviews:read` | دیدن دورهای مصاحبه | بله | — |
| `sohbat.interviews:write` | ساخت دور مصاحبه و دعوت کاندیدها | بله | — |
| `sohbat.reports:read` | دیدن گزارش و رونوشت مصاحبه‌ها | بله | — |
| `sohbat.reviews:write` | بازبینی گزارش، ثبت تصمیم و اصلاح رونوشت | — | — |
| `sohbat.live:write` | برگزاری جلسه‌ی زنده با دستیار و ثبت scorecard | — | — |
| `sohbat.bookings:write` | زمان‌بندی و لغو اتاق مصاحبه از وقت | — | — |
| `sohbat.org:admin` | تنظیمات سازمان، مصرف و پایش انصاف | — | — |
| `sohbat.ops` | عملیات پشتیبانی رسانا (فقط کارکنان) | — | بله |

## ابزارهای MCP

<p align="center"><img src="../figures/tools.svg" alt="گردش کار و ابزارها" width="496"></p>

ردیف‌ها کلاس هر ابزار را نشان می‌دهند. برای هر تغییر ابتدا سیاست همان ابزار و مراحل تأیید را بخوانید.

| ابزار | نوع | نیاز به فعال‌سازی در مرجع |
| --- | --- | --- |
| `sohbat.correct_transcript` | `critical` | خیر |
| `sohbat.delete_bank_question` | `critical` | خیر |
| `sohbat.delete_my_interview` | `critical` | خیر |
| `sohbat.delete_practice_plan` | `critical` | خیر |
| `sohbat.delete_practice_session` | `critical` | خیر |
| `sohbat.export_interview_results` | `critical` | خیر |
| `sohbat.export_my_data` | `critical` | خیر |
| `sohbat.review_interview` | `critical` | خیر |
| `sohbat.start_live_interview` | `critical` | خیر |
| `sohbat.stop_live_interview` | `critical` | خیر |
| `sohbat.submit_scorecard` | `critical` | خیر |
| `sohbat.update_company_settings` | `critical` | خیر |
| `sohbat.ask_for_human_review` | `outward` | خیر |
| `sohbat.cancel_live_interview` | `outward` | خیر |
| `sohbat.close_interview` | `outward` | خیر |
| `sohbat.extend_invitation` | `outward` | خیر |
| `sohbat.invite_candidates_from_list` | `outward` | خیر |
| `sohbat.invite_to_ai_interview` | `outward` | خیر |
| `sohbat.publish_kit` | `outward` | خیر |
| `sohbat.remind_candidate` | `outward` | خیر |
| `sohbat.renew_public_link` | `outward` | خیر |
| `sohbat.resolve_alternative_request` | `outward` | خیر |
| `sohbat.revoke_invitation` | `outward` | خیر |
| `sohbat.send_consent_link` | `outward` | خیر |
| `sohbat.update_interview` | `outward` | خیر |
| `sohbat.check_kit` | `read` | خیر |
| `sohbat.compare_candidates` | `read` | خیر |
| `sohbat.get_company_settings` | `read` | خیر |
| `sohbat.get_fairness_report` | `read` | خیر |
| `sohbat.get_interview` | `read` | خیر |
| `sohbat.get_interview_report` | `read` | خیر |
| `sohbat.get_interview_transcript` | `read` | خیر |
| `sohbat.get_interview_usage` | `read` | خیر |
| `sohbat.get_invitation` | `read` | خیر |
| `sohbat.get_kit` | `read` | خیر |
| `sohbat.get_kit_version` | `read` | خیر |
| `sohbat.get_live_coverage` | `read` | خیر |
| `sohbat.get_live_interview` | `read` | خیر |
| `sohbat.get_live_transcript` | `read` | خیر |
| `sohbat.get_my_interview` | `read` | خیر |
| `sohbat.get_my_settings` | `read` | خیر |
| `sohbat.get_practice_feedback` | `read` | خیر |
| `sohbat.get_practice_plan` | `read` | خیر |
| `sohbat.get_practice_progress` | `read` | خیر |
| `sohbat.get_practice_session` | `read` | خیر |
| `sohbat.get_scorecard` | `read` | خیر |
| `sohbat.list_alternative_requests` | `read` | خیر |
| `sohbat.list_interview_reviews` | `read` | خیر |
| `sohbat.list_interview_sessions` | `read` | خیر |
| `sohbat.list_interviews` | `read` | خیر |
| `sohbat.list_invitations` | `read` | خیر |
| `sohbat.list_kit_templates` | `read` | خیر |
| `sohbat.list_kit_versions` | `read` | خیر |
| `sohbat.list_kits` | `read` | خیر |
| `sohbat.list_live_interviews` | `read` | خیر |
| `sohbat.list_my_interviews` | `read` | خیر |
| `sohbat.list_practice_plans` | `read` | خیر |
| `sohbat.list_practice_sessions` | `read` | خیر |
| `sohbat.list_practice_templates` | `read` | خیر |
| `sohbat.list_question_bank` | `read` | خیر |
| `sohbat.list_review_requests` | `read` | خیر |
| `sohbat.search_kit_versions` | `read` | خیر |
| `sohbat.search_records` | `read` | خیر |
| `sohbat.add_bank_question` | `write` | خیر |
| `sohbat.archive_kit` | `write` | خیر |
| `sohbat.create_interview` | `write` | خیر |
| `sohbat.create_interview_kit` | `write` | خیر |
| `sohbat.create_practice_plan` | `write` | خیر |
| `sohbat.draft_kit_questions` | `write` | خیر |
| `sohbat.duplicate_kit` | `write` | خیر |
| `sohbat.keep_practice_audio` | `write` | خیر |
| `sohbat.preview_kit` | `write` | خیر |
| `sohbat.rate_practice_feedback` | `write` | خیر |
| `sohbat.reopen_kit` | `write` | خیر |
| `sohbat.retry_practice_question` | `write` | خیر |
| `sohbat.schedule_live_interview` | `write` | خیر |
| `sohbat.start_practice` | `write` | خیر |
| `sohbat.update_bank_question` | `write` | خیر |
| `sohbat.update_kit` | `write` | خیر |
| `sohbat.update_live_interview` | `write` | خیر |
| `sohbat.update_my_settings` | `write` | خیر |
| `sohbat.update_practice_plan` | `write` | خیر |

## رویدادها

| مسیر | نام‌های ثبت‌شده |
| --- | --- |
| انتشار | `sohbat.practice.completed`, `sohbat.session.completed`, `sohbat.report.ready`, `sohbat.invitation.status_changed` |
| مصرف | `core.dsr.requested`, `core.consent.revoked`, `core.user.deleted`, `core.member.removed`, `core.org.closed`, `core.product.uninstalled`, `core.entitlement.changed`, `core.message.failed`, `vaght.booking.created`, `vaght.booking.rescheduled`, `vaght.booking.cancelled` |
| وب‌هوک | — |

پیش از تکرار تحویل، شناسهٔ رویداد و وضعیت مقصد را با هم ببینید. مشخصات یک رویداد به معنای وجود اتصال فعال در محیط شما نیست.

## عملیات HTTP

| روش | مسیر | عنوان در قرارداد |
| --- | --- | --- |
| `GET` | `/v1/alternative-requests` | List Alt |
| `POST` | `/v1/alternative-requests/{request_id}/resolve` | Resolve |
| `GET` | `/v1/consents/{consent_token}` | Consent Page |
| `POST` | `/v1/consents/{consent_token}` | Submit Consent |
| `POST` | `/v1/consents/{consent_token}/otp` | Send Consent Code |
| `GET` | `/v1/human-review-requests` | List Human Review Requests |
| `POST` | `/v1/integrations/vaght/rooms` | Reserve |
| `DELETE` | `/v1/integrations/vaght/rooms/{room_id}` | Cancel |
| `GET` | `/v1/interviews` | List Interviews |
| `POST` | `/v1/interviews` | Create Interview |
| `GET` | `/v1/interviews/{interview_id}` | Get Interview |
| `PATCH` | `/v1/interviews/{interview_id}` | Patch Interview |
| `POST` | `/v1/interviews/{interview_id}/close` | Close |
| `POST` | `/v1/interviews/{interview_id}/comparisons` | Compare |
| `POST` | `/v1/interviews/{interview_id}/exports` | Export |
| `POST` | `/v1/interviews/{interview_id}/invitation-imports` | Import Invitations |
| `GET` | `/v1/interviews/{interview_id}/invitations` | List Invitations |
| `POST` | `/v1/interviews/{interview_id}/invitations` | Invite |
| `POST` | `/v1/interviews/{interview_id}/public-link/rotate` | Rotate |
| `GET` | `/v1/interviews/{interview_id}/sessions` | List Sessions |
| `GET` | `/v1/invitations/{invitation_id}` | Get Invitation |
| `POST` | `/v1/invitations/{invitation_id}/extend` | Extend |
| `POST` | `/v1/invitations/{invitation_id}/remind` | Remind |
| `POST` | `/v1/invitations/{invitation_id}/revoke` | Revoke |
| `GET` | `/v1/kit-templates` | Kit Templates |
| `GET` | `/v1/kit-versions` | Find Versions |
| `GET` | `/v1/kit-versions/{version_id}` | Get Version |
| `GET` | `/v1/kits` | List Kits |
| `POST` | `/v1/kits` | Create Kit |
| `GET` | `/v1/kits/{kit_id}` | Get Kit |
| `PATCH` | `/v1/kits/{kit_id}` | Patch Kit |
| `POST` | `/v1/kits/{kit_id}/archive` | Archive |
| `POST` | `/v1/kits/{kit_id}/draft-questions` | Draft Questions |
| `POST` | `/v1/kits/{kit_id}/duplicate` | Duplicate |
| `POST` | `/v1/kits/{kit_id}/lint` | Lint Kit |
| `POST` | `/v1/kits/{kit_id}/preview-sessions` | Preview |
| `POST` | `/v1/kits/{kit_id}/publish` | Publish Kit |
| `POST` | `/v1/kits/{kit_id}/reopen` | Reopen Kit |
| `GET` | `/v1/kits/{kit_id}/versions` | Versions |
| `GET` | `/v1/live-rooms/{live_id}` | Live Room |
| `POST` | `/v1/live-rooms/{live_id}/consent` | Live Room Consent |
| `GET` | `/v1/live-sessions` | List Live |
| `POST` | `/v1/live-sessions` | Create |
| `DELETE` | `/v1/live-sessions/{live_id}` | Cancel |
| `GET` | `/v1/live-sessions/{live_id}` | Get Live |
| `PATCH` | `/v1/live-sessions/{live_id}` | Patch Live |
| `POST` | `/v1/live-sessions/{live_id}/consent` | Interviewer Consent |
| `POST` | `/v1/live-sessions/{live_id}/consent-links` | Consent Links |
| `GET` | `/v1/live-sessions/{live_id}/coverage` | Coverage |
| `POST` | `/v1/live-sessions/{live_id}/recording` | Attach Recording |
| `GET` | `/v1/live-sessions/{live_id}/scorecard` | Get Scorecard |
| `POST` | `/v1/live-sessions/{live_id}/scorecard` | Post Scorecard |
| `POST` | `/v1/live-sessions/{live_id}/segments` | Add Segments |
| `POST` | `/v1/live-sessions/{live_id}/start` | Start |
| `POST` | `/v1/live-sessions/{live_id}/stop` | Stop |
| `GET` | `/v1/live-sessions/{live_id}/transcript` | Live Transcript |
| `GET` | `/v1/me` | Get Me |
| `GET` | `/v1/me/export` | Export Me |
| `GET` | `/v1/me/interviews` | My Interviews |
| `GET` | `/v1/me/interviews/{session_id}` | My Interview |
| `POST` | `/v1/me/interviews/{session_id}/deletion-requests` | Request Deletion |
| `GET` | `/v1/me/settings` | Get Settings Route |
| `PATCH` | `/v1/me/settings` | Patch Settings |
| `GET` | `/v1/ops/eval-runs` | Ops Eval Runs |
| `GET` | `/v1/ops/practice-templates` | Ops Templates |
| `PATCH` | `/v1/ops/practice-templates/{template_id}` | Ops Patch Template |
| `POST` | `/v1/ops/sessions/{session_id}/void` | Ops Void |
| `GET` | `/v1/org/fairness` | Fairness Monitor |
| `GET` | `/v1/org/settings` | Get Org Settings |
| `PUT` | `/v1/org/settings` | Put Org Settings |
| `GET` | `/v1/org/usage` | Usage |
| `POST` | `/v1/practice/job-imports` | Job Import |
| `GET` | `/v1/practice/job-imports/{import_id}` | Get Job Import |
| `GET` | `/v1/practice/plans` | List Plans |
| `POST` | `/v1/practice/plans` | Create Plan |
| `DELETE` | `/v1/practice/plans/{plan_id}` | Delete Plan |
| `GET` | `/v1/practice/plans/{plan_id}` | Get Plan |
| `PATCH` | `/v1/practice/plans/{plan_id}` | Patch Plan |
| `GET` | `/v1/practice/progress` | Progress |
| `GET` | `/v1/practice/sessions` | List Sessions |
| `POST` | `/v1/practice/sessions` | Start |
| `DELETE` | `/v1/practice/sessions/{session_id}` | Delete Session |
| `GET` | `/v1/practice/sessions/{session_id}` | Get Session |
| `GET` | `/v1/practice/sessions/{session_id}/feedback` | Get Feedback |
| `POST` | `/v1/practice/sessions/{session_id}/feedback-rating` | Rate |
| `POST` | `/v1/practice/sessions/{session_id}/keep-audio` | Keep Audio |
| `POST` | `/v1/practice/sessions/{session_id}/retry` | Retry |
| `GET` | `/v1/practice/templates` | List Templates |
| `GET` | `/v1/practice/templates/{template_id}` | Get Template |
| `GET` | `/v1/public/room-preparation` | Prepare For Interview |
| `GET` | `/v1/question-bank` | List Bank |
| `POST` | `/v1/question-bank` | Create Bank |
| `DELETE` | `/v1/question-bank/{item_id}` | Delete Bank |
| `PATCH` | `/v1/question-bank/{item_id}` | Patch Bank |
| `GET` | `/v1/room/{token}` | Get Room |
| `POST` | `/v1/room/{token}/accommodations` | Accommodations |
| `POST` | `/v1/room/{token}/alternative-request` | Alternative |
| `POST` | `/v1/room/{token}/claim` | Claim |
| `POST` | `/v1/room/{token}/consents` | Consents |
| `POST` | `/v1/room/{token}/join` | Join |
| `POST` | `/v1/room/{token}/network-check` | Network Check |
| `POST` | `/v1/room/{token}/withdraw` | Withdraw |
| `GET` | `/v1/sessions/by-ref` | By Ref |
| `POST` | `/v1/sessions/{session_id}/async-answers` | Async Answer |
| `POST` | `/v1/sessions/{session_id}/code-runs` | Run Code |
| `GET` | `/v1/sessions/{session_id}/code-runs/{run_id}` | Read Code Run |
| `PUT` | `/v1/sessions/{session_id}/draft` | Save Draft |
| `POST` | `/v1/sessions/{session_id}/end` | End |
| `GET` | `/v1/sessions/{session_id}/events` | Events |
| `POST` | `/v1/sessions/{session_id}/heartbeat` | Heartbeat |
| `POST` | `/v1/sessions/{session_id}/human-review-requests` | Human Review |
| `GET` | `/v1/sessions/{session_id}/media-url` | Media Url |
| `PUT` | `/v1/sessions/{session_id}/recording` | Upload Recording |
| `GET` | `/v1/sessions/{session_id}/report` | Get Report |
| `GET` | `/v1/sessions/{session_id}/reviews` | List Reviews |
| `POST` | `/v1/sessions/{session_id}/reviews` | Create Review |
| `GET` | `/v1/sessions/{session_id}/state` | State |
| `POST` | `/v1/sessions/{session_id}/text-turns` | Text Turn |
| `GET` | `/v1/sessions/{session_id}/transcript` | Get Transcript |
| `POST` | `/v1/sessions/{session_id}/transcript-corrections` | Correct |
| `HEAD` | `/v1/uploads/{upload_id}` | Head Upload |
| `PATCH` | `/v1/uploads/{upload_id}` | Patch Upload |

[معرفی](index.md) · [امکانات](features.md) · [دستیار و عامل‌ها](agents.md) · **رابط‌ها** · [راه‌اندازی](deployment.md)

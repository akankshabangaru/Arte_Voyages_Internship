# Design note: storing enquiries, profiles and reviews in PostgreSQL

Status: design only. Nothing here is built. It should be agreed with the team (and with whoever looks after client data at Kenexoft) before any database is set up.

## Why

Today everything is saved in local files on the computer running the demos:

- Inquiry Extractor corrections: `data/uc2_inquiries/corrections/corrections.jsonl`
- occasion planner reviews: `data/common_occasion/reviews.jsonl`

That is fine for a demo, but not for a team: files are not shared, there is no access control and nothing is deleted on time. If the tools are used with real enquiries, a database is the next step.

## What would be stored

| Table | What it holds | Notes |
|---|---|---|
| `enquiry` | id, received_at, language, text | The only table with client text. Kept for a fixed time, then deleted (see below). |
| `profile` | id, enquiry_id, schema_version ("1.0"), mode (rules, rules + tagger ...), profile_json, created_at | The Inquiry Extractor output, checked against `docs/uc2_profile_schema_1.0.json` before saving. |
| `correction` | id, profile_id, corrected_json, corrected_by, created_at | What a staff member changed in the review screen. |
| `occasion_plan` | id, enquiry_id, plan_json, created_at | The planner's draft, including the price guide and its inputs. |
| `occasion_review` | id, plan_id, decisions_json, reviewer_note, reviewed_by, created_at | Approve / reject per suggestion. |
| `rate_request` | id, inputs_json, rate, low, high, model_version, created_at | Optional: hotel rate calls, without client names. |

JSON columns (`jsonb`) keep the profile exactly as the API returns it, so the schema can change with a new `schema_version` without a table change.

## Rules for client data

- No client names, emails or phone numbers are needed by any of the three use cases. The enquiry text should have them removed before saving, or the text should not be saved at all (profile only).
- Enquiry text is deleted after an agreed time (for example 90 days); profiles and reviews keep no text.
- Only the travel team's accounts can read the `enquiry` table. The API connects with a user that can insert and read, but not delete or change the table layout.
- Nothing from the database is used as training data unless the team agrees, and never for the held-out sets.

## How the code would change

- One small module (for example `src/common/store.py`) with `save_profile`, `save_correction`, `save_review`, used by the demos and the API instead of the JSONL files. The file version stays for tests and local use.
- Connection settings from environment variables, never in git.
- A `docker-compose.yml` could run the API next to a PostgreSQL container for local testing.

## Open questions for the team

1. May real enquiry text be stored at all, and for how long?
2. Who may read corrections and reviews?
3. Should staff names be stored with corrections and reviews, or only a role?

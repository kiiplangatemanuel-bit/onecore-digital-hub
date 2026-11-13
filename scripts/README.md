# Repository scripts

Place only repeatable, non-destructive development and CI utilities here.

Scripts must:
- Be safe to run more than once where practical.
- Never contain production credentials.
- Require explicit confirmation for destructive actions.
- Avoid direct production database mutations.
- Return a non-zero exit code when validation fails.

The existing root package scripts remain authoritative for lint, tests and build.

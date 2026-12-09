# Security policy

## Supported versions

The `main` branch is the supported version.

## Reporting a vulnerability

Do not open a public issue for a vulnerability. Use GitHub private vulnerability reporting for this
repository (the "Report a vulnerability" button in the Security tab). Include the affected path,
the steps to reproduce and the impact.

## Handling of data

Tokens, initData, message text and user names must not reach logs, error reports or external services.
Sentry scrubbing and the log context are tested in `tests/test_monitoring_sentry.py` and
`tests/test_logging_context_errors.py`.

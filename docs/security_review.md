# Security review

## Confirmed findings addressed in Phase 11

- Request middleware previously placed the URL path in its request-completion log, which exposed profile identifiers embedded in API paths. It now logs only a server-normalized request UUID, method, status and duration. Arbitrary `X-Request-ID` values are replaced with a generated UUID.
- The unexpected-error handler previously logged exception tracebacks, which could include request-derived values. It now records the request UUID and exception class only; client responses remain generic.
- Profile access accepts only a nonempty token and compares its SHA-256 digest with the stored digest using constant-time comparison. Regression coverage checks empty credentials, cross-profile boundaries, deletion, and absence of credentials from custom request logs.
- Batch prediction now authorizes every profile before checking model availability or performing inference, avoiding an unauthorized model-state side channel and partial writes.
- External recommendation links are limited to valid HTTPS URLs without embedded user information, and links opened in a new tab use `noopener noreferrer`.
- Create-profile errors now use an alert role so assistive technology receives failed mutation feedback.

## Remaining risks and scope

GitHub Actions uses disposable PostgreSQL services and synthetic profiles. CI secret scanning and dependency audit report only what their configured tools detect; they do not prove absence of secrets or vulnerabilities. Infrastructure access logs outside the application and deployment-specific log retention were not independently inspected. No public deployment or production database was accessed.

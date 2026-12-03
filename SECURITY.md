# Security

## Reporting a vulnerability

Please report vulnerabilities privately, not in a public issue, so they can be
fixed before they're known: on GitHub, the repository's Security tab, "Report a
vulnerability" ([report one](https://github.com/siftech/sifti/security/advisories/new)).
The report stays private until a fix is released.

Say what you found, how to reproduce it, and which version. We'll acknowledge
your report, keep you posted as we fix it, and credit you when the fix is
released, unless you'd rather not be named.

## Supported versions

Fixes go into the latest release. sifti is below 1.0, so upgrade to the latest
version for security fixes.

## Running sifti's server

`sifti.server` is safe by default: debug mode is off, error responses carry an
id but no traceback (tracebacks go to the log), and attachment records are
signed. In production, set `SIFTI_SECRET_KEY` (otherwise each start makes a
random key, with a warning, which breaks sessions across restarts and
workers), and keep debug off.

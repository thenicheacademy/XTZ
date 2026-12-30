# Security policy

## Supported versions

Security fixes are applied to the latest release on the default branch.

## Reporting a vulnerability

Please report security issues privately through GitHub Security Advisories on this repository. Do not open a public issue for an undisclosed vulnerability.

Include:

- A description of the issue and its impact
- Steps to reproduce
- The version or commit you tested
- Any suggested fix, if you have one

You should receive an acknowledgement after the report is reviewed. Please give maintainers time to investigate before any public disclosure.

## Scope notes

XTZ is designed to be self-hosted by a single owner. Keep the admin token private, restrict widget domains before going live, and do not expose the data directory.

Website import is limited to a host the owner enters. The crawler blocks private and internal addresses, follows robots.txt, and applies a page cap. Those checks reduce risk; they are not a substitute for running the app on a trusted network.

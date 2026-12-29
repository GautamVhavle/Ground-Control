# Security Policy

## Supported versions

Security fixes are provided for the latest released version of Ground Control.
Version **1.2.x** is the current release line.

## Reporting a vulnerability

**Please do not open a public issue for security problems.**

Report it privately through GitHub's vulnerability reporting:

1. Open the [Security Advisories page](https://github.com/GautamVhavle/Ground-Control/security/advisories)
   and choose **Report a vulnerability**.
2. Include:
   - the Ground Control version and Windows version;
   - a description of the problem and its impact;
   - reproduction steps or a proof of concept;
   - any relevant logs - **redact transcripts, audio, API keys and other personal data**.

You can expect an initial acknowledgement within **3 business days** and an assessment within
**7 business days**. Please allow time for a fix and coordinated disclosure before publishing
details.

## Scope

In scope:

- the Ground Control desktop shell (`apps/desktop/src-tauri`), frontend (`apps/desktop/src`) and
  landing page (`landing-page/`);
- the Python backend, sidecar and worker processes (`backend/`);
- the local HTTP/WebSocket API, IPC protocols and update verification;
- packaging, installer and release scripts in this repository.

Out of scope:

- vulnerabilities in third-party models, libraries or LLM providers (report those upstream);
- attacks that require an already-compromised machine or a modified local build;
- self-denial of service on your own device.

## Privacy by design

Ground Control has **no telemetry, no analytics and no uploads**. Speech recognition, speech
synthesis, history and settings stay on the local machine, except for LLM requests to an
endpoint **you** configure. Never paste real API keys, voice recordings or transcripts into a
public issue.

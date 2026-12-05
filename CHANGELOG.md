# Changelog

## 1.1.1 — Apps naming

- Display name: Apps; Agent Skills identifier and directory: `apps`; invocation: `$apps`.
- Renamed standalone archive to `apps-1.1.1.zip`, keeping the Codex plugin identity `apps`.
- Safely migrate previous `apps-mobile-development` standalone installations to `apps`, with backups outside the skills directory and rollback coverage.

## 1.1.0 — QA remediation

The ten findings in the 5 December 2026 Apps QA review are addressed in separate A01–A10 commits:

- A01: resolve canonical source commit/tree pairs before publication; provide an explicit online provenance check.
- A02: reconcile stale nested Git module mappings and validate proposed source trees before publication.
- A03: distinguish committed tree verification from a complete, initialized working checkout.
- A04: expand verification triggers and add read-only recursive checkout and destination LFS hash read-back.
- A05: require all six skill guides and exercise a packaged skill consumer.
- A06: detect Kotlin source sets, common dependency syntax and manifest warnings without executing project code.
- A07: add the conditional signed-build account deletion acceptance gate.
- A08: scope MIT reuse terms to original toolkit content and record the Widgetbook bundled font exception.
- A09: detect source catalog drift and clarify the moving inventory link.
- A10: preserve a subsequent Git writer's lock after index publication.

No source pin upgrades, native app changes, production backend changes or store submissions are part of this release. Automated source, packaging and synthetic checks are not physical-device or production-app certification.

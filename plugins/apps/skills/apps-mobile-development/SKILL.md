---
name: apps-mobile-development
description: Build, extend, debug, test, and prepare full-stack mobile apps for release. Use for Flutter/Dart, native Android/Kotlin/Compose, iOS/SwiftUI/UIKit, Kotlin Multiplatform, React Native/Expo, mobile web companions, API contracts, Supabase or existing backends, local-first sync, inclusive UI, performance, observability, and signed-build verification. Route each task to the project's actual stack and available tools.
---

# Apps mobile development

Start with the requested user journey and deliver the smallest complete change through its real entry point. Extend the current app when the user supplies one. Use the available repository, device, database and observability tools only within the task's scope. In a chat session with no executable or connected project, provide a concrete implementation or review from the files available and identify which verification requires a connected environment.

## Find the entry point

1. Read project instructions, worktree status, dependency manifests, lockfiles, run scripts, deployment targets and existing tests. For a multi-app repository, identify the mobile client, its backend and any staff-facing frontend that consumes the same records.
2. Run the bundled read-only scanner when a checkout is available. Run `python3 <skill-dir>/scripts/inspect_mobile.py <project-dir>` using the actual skill and project paths. It locates candidate files using bounded structural heuristics. Review `scan.manifest_warnings`, unreadable files and limits; use Python 3.11+ for structured TOML parsing. Verify results against the app's manifests and normal build entry points. Test signals indicate source presence, not a runnable or passing target.
3. For a new app, identify its users, highest-value journey, supported devices, distribution channel, connectivity, language and acceptance criteria. Pick a stack from team capability, native API requirements, existing infrastructure and maintenance cost. Resolve reversible decisions independently. Surface choices that change cost, privacy, paid services or an established architecture.
4. Trace one action from the screen through state, local persistence, request, backend authorization and durable result, back to what the user sees. Write down who can perform it, what happens twice, and how the user recovers. Choose relevant reference files below.

## Implement by task

| Work | Read | Deliver |
|---|---|---|
| Flows, navigation, responsive layouts, animation, accessibility, localization, design system or staff-facing companion | [Interface and interaction](references/mobile-ui.md) | A working screen and representative states for review on relevant sizes and input modes |
| New client or existing Flutter, Compose, SwiftUI, UIKit, Kotlin Multiplatform, React Native or Expo feature | [Platform implementation](references/platforms.md) | Code integrated through the normal client entry point with lifecycle and native-bridge boundaries |
| Auth, roles, files, persistence, database migrations, Edge Functions, REST/GraphQL, queues or third-party APIs | [Backend and data](references/backend.md) | A tested API contract connecting the client and authorized records, including compatibility and failure paths |
| Offline behavior, session changes, telemetry, performance, surveys, delivery tracking and recovery | [Operations and recovery](references/operations.md) | Observable transitions, bounded retries, cleanup, privacy-aware diagnostics and representative failure tests |
| Build, packaging, regression, performance benchmarks, store review, signing, rollout or rollback | [Testing and release](references/release.md) | Reproducible checks and evidence identified by platform, build and environment |
| Selecting a library, CLI, source reference or upstream skill from the Apps collection | [Upstream selection](references/upstreams.md) | A justified choice for the existing stack, with the source and limitations checked |

## Work through a complete feature

- Start at the public API or screen boundary. Agree on response fields, loading and empty states, permissions, retries and error handling before connecting a UI to live data. Use deterministic fixtures in local development.
- Implement a thin vertical slice first. Use the project's existing client, dependency injection, data layer, navigation, design tokens and test runner. Add native bridges only when the capability requires them.
- Add backend services, a dashboard, device permissions, analytics or a new runtime only when the requested workflow needs them. For admin functions, implement server authorization, auditable mutations and separate operator capabilities. Check both mobile and staff read models after a change to shared data.
- Use native accessibility semantics, dynamic type, keyboard-safe layouts, stable identifiers and localized copy. Test right-to-left or long translations when relevant. Respect reduced motion and supply a readable state for every meaningful animation.
- Implement reconnect, backgrounding, session expiry and process restart according to the feature's actual requirements. If a remote write has an ambiguous outcome, identify it by a stable operation key and reconcile before retrying an external side effect.
- For a bug, reproduce it through the reported entry point, capture the observable failure, change the smallest responsible layer and repeat the same check. For performance, compare before and after on the same device, build mode, dataset and interaction.

## Demonstrate the result

Run the repository's own formatter, type checks, targeted tests and build where available. Exercise the journey on the requested devices or simulators and check any durable backend outcome independently. For a store release, record the exact binary or store build, platform, environment, exclusions and rollback route. For apps supporting account creation, apply the account deletion acceptance gate in the release guide, including backend evidence and the external Google Play deletion resource where applicable. Track code, simulator, physical-device, store-delivered and production-service evidence separately. Make clear which claims the available evidence supports.

Report what changed, where it runs, what was tested, what failed, and the next blocked verification if any. Keep signing credentials, raw user content and production tokens out of examples, recordings and commits.

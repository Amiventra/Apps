# Operate a mobile feature with unreliable connectivity

## Choose what the device may do offline

Map each action to one of three behaviors: read a cached result, save a local draft for later submission, or require an online decision. Record cache age and expiry rules for each sensitive data class. Label the last sync time where freshness changes a user's decision. Choose local persistence and encryption to match the data sensitivity and the platform's backup and key-storage behavior.

Keep one durable owner for each type of queued operation. If the app already uses Room and WorkManager, inspect their retry and recovery paths before introducing another sync engine. Use PowerSync when the product needs selective local replicas and the team can operate its sync rules. Its SDK queues local writes and calls an application upload handler. Implement authorization, validation and idempotency in that handler's backend. Align PowerSync download rules with tenant and role scope, and verify Supabase row-level security independently on uploads. [PowerSync client architecture](https://docs.powersync.com/architecture/client-architecture) · [RLS and Sync Streams](https://docs.powersync.com/integrations/supabase/rls-and-sync-streams)

## Deliver and recover queued work

1. Store the account and tenant, operation ID, payload version, dependencies and retry status alongside each mutation. Atomically save the intent with the visible pending state. If local storage is full, keep the user's input when feasible and show that it has not been saved.
2. Recheck the account and authorization when resuming. Pause on expired credentials until the same account reauthenticates. Bound transient retries with backoff and jitter, honoring server retry guidance. Represent permanent validation failures and version conflicts as actionable states. Have independent operations proceed when a failed item has no dependency on them.
3. Apply an authoritative acknowledgement with a stable operation ID and persist the outcome before removing the queued item. Handle process death between server commit and local acknowledgement by resending the same ID. Reconcile duplicate, late and reordered stream events against the persisted server revision.
4. On sign-out, explicitly handle queued work according to the product's retention policy and tell the user about any pending draft affected. Detach subscriptions and workers, revoke or release session credentials as appropriate, and isolate or clear local rows and attachments. A callback arriving after account switching must check identity again. An offline device can enforce its last known policy or an expiry window; actions requiring a current server authorization must wait.
5. Treat background scheduling as opportunistic. Show queue status when the user returns. Test process restart, reboot, battery restrictions, network loss and recovery on the actual supported devices. [Android persistent background work](https://developer.android.com/develop/background-work/background-tasks/persistent)

## Diagnose what users experience

Choose signals tied to a named journey: time to first usable screen, slow frames during scrolling, age of the oldest queued item, time to server acknowledgement, or the rate of rejected uploads. Measure on the target handset with a representative dataset. Record build, OS, device, network conditions and sample size. Keep local render time separate from network or server delay. Compare the same journey before and after a change. [Flutter DevTools performance](https://docs.flutter.dev/tools/devtools/performance)

For a slow work-order submission, trace the tap, local save, upload attempt, backend handler and database operation. Where supported, propagate a random correlation ID across these boundaries. Correlate a slow request with backend logs and the query plan. Sentry and platform profilers expose different features by platform and SDK version. Check the pinned version before promising continuous profiles or native stack coverage. [OpenTelemetry traces](https://opentelemetry.io/docs/concepts/signals/traces/) · [Sentry Flutter changes](https://docs.sentry.io/platforms/dart/guides/flutter/migration/v9-to-v10/)

Use a small event allowlist with a documented purpose, destination and retention policy. Prefer action names and coarse outcomes over user-entered values. Exclude credentials, authorization headers, message bodies and sensitive attachments from diagnostic payloads. Inspect actual emitted test events before rollout. For a feedback prompt, ask one concrete question after the relevant task and give the user a dismiss action. Configure session replay separately: select eligible screens, apply required choices and masking, then inspect a synthetic recording including touch inputs and custom-painted views. [PostHog mobile replay](https://posthog.com/docs/session-replay/mobile)

## Exercise failure paths with synthetic data

| Scenario | Evidence to collect |
| --- | --- |
| Two teams, two signed-in users | First account can read its own work orders. Second account cannot retrieve the first team's records through the API, sync download, attachment URL issuance or the first user's local cache. |
| Disconnect before upload, restart and reconnect | Draft and pending state survive restart. Reconnection creates one server record and the UI eventually shows the acknowledged revision. |
| Drop the response after server commit | Replaying the same operation returns the recorded result. Database and outbox contain one intended result each. |
| Revoke membership or switch account while queued | An upload under the wrong identity is prevented. Pending work and cached objects follow the documented identity policy. |
| Upgrade with old queued payloads | The new app migrates or understands old operations. Interrupted migration recovers and old supported app versions still read compatible server responses. |
| Failed downstream dispatch | A synthetic provider failure leaves a retriable or reviewable outbox entry. Correlated evidence identifies the failure without revealing user input. |

Keep production telemetry sampling, outbound notifications and store distribution under the release process already authorized for the project. For each result, identify the environment and build, artifacts examined, synthetic cases passed and any untested device or provider behavior.

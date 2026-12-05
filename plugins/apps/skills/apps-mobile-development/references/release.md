# Test and deliver a mobile release

## Make a test matrix from the change

Identify the affected user roles, app flavor, backend environment, permissions, native modules, OS range and distribution channel. Write each critical journey as a short sequence with an observable final state. Include the last distributed build and its data when testing upgrades. Use synthetic accounts and records appropriate to the environment.

| Question | Suitable evidence |
|---|---|
| Does application state evolve correctly? | Deterministic unit tests for actions, wrong ordering, cancellation and failed effects. |
| Does the control display and announce the correct state? | Widget or component tests and representative accessibility checks. |
| Does a full journey reach the canonical backend result? | UI-driven test plus independent API or database observation using a test account. |
| Does the app remain responsive? | Physical-device trace for the affected journey with the same device, data, build mode and settings before and after. |
| Does a store-specific entitlement, permission or notification work? | Matching signed build and distribution path on the actual device, with a dated result per platform. |

Run the smallest relevant tests during development, then the project's required build and release checks. Capture tool versions, exit status and evidence. Report timeouts, flaky repeats and skips explicitly. A test that passes on retry warrants checking the first failure.

## Exercise the installed client

Use the native frameworks already present in the destination project or a shared driver when it lowers maintenance. Give interactive elements stable accessibility identifiers separate from translated labels. Wait for observable UI or backend conditions with a bounded timeout. Change the device size, locale, text scale and network condition explicitly for tests that depend on them.

- Maestro YAML flows suit Android and iOS simulator regression journeys and supported Android hardware. Confirm the pinned version's target matrix before selecting a physical iPhone.
- Appium UiAutomator2 and XCUITest can target Android and iPhone hardware. For a store-build Flutter test, expose identifiers through Flutter semantics and use native drivers. On iPhone, provision the WebDriverAgent helper. Record the installed app's build and distribution source.
- Verify permission denial then settings changes, interrupted requests, app backgrounding, cold and warm links, logout and cross-account isolation when relevant. For critical events such as payments, independently reconcile the intended account, record count and outcome after a retry or reversal.

## Instrument by question

Define one symptom and a baseline. Measure startup, frame timing, backend latency, crashes or user confusion separately. Use native tools to explain an observed slowdown. Establish sampling and data retention appropriate to the app before enabling production telemetry. Link events across the app and backend with an opaque request ID.

Sentry SDKs can report crashes and instrument selected operations. Select a feature supported by the installed SDK and platform. Check symbolication with a controlled error in a test environment. Correlate client request timing with server traces or database query plans to identify the cause of backend latency. For PostHog surveys or feedback, test one narrow question. For session replay, check the captured test payload, masked inputs and custom-rendered content; exclude private screens. Record the overhead and confirm that opting out stops collection. Wiredash is an option for user-initiated Flutter feedback.

## Inspect the package and prepare distribution

1. Freeze the candidate commit, application ID, versions, signing identity category, store track and backend target. Build with the repository's supported tools. Run a clean install and upgrade over the applicable earlier version. Keep a digest of the locally inspected package and record store build identifiers separately when a store processes the upload.
2. Inspect permissions actually present in the built Android bundle and the iOS app's purpose strings, entitlements and embedded privacy manifests. Match observed data use, SDK configuration and user-facing disclosures. A static finding needs to be evaluated in the app's context.
3. Run Greenlight's local preflight with the artifact flag supported by the installed version. For example, use `greenlight preflight . --aab path/to/app-release.aab --exit-code` or `greenlight preflight . --ipa path/to/App.ipa --exit-code` from the app project. Keep the findings with the build. Use the Appstore compliance playbook and current official store policies to prepare review notes and check declarations.
4. Inspect the current fastlane lanes and their destinations before invoking them. Use fastlane for repeatable signing workflows, screenshots and distribution. Its precheck action reviews Apple listing metadata. Store credentials in the project's secret provider, exclude them from logs and take distribution actions within the user's requested scope.
5. For a release decision, record the tested build, hardware, distribution channel, scenarios, results, exclusions, outstanding blockers and rollback owner or action. Mark simulated, physical, packaged and store-delivered evidence accurately. If hardware or signing is unavailable, deliver the checks that ran and identify the specific remaining verification.

## Release record

| Field | Value to capture |
|---|---|
| Candidate | Commit, app/package ID, version and build, package digest if available, backend environment and distribution channel |
| Journey | Role, starting data, steps, expected UI and durable backend outcome |
| Observation | Date, OS/device/build, pass/fail/blocked, observed result and evidence location |
| Disposition | Owner, scope of decision, outstanding risks, rollback or mitigation and retest condition |

References: [Appium](https://github.com/appium/appium), [Maestro](https://github.com/mobile-dev-inc/Maestro), [Greenlight](https://github.com/RevylAI/greenlight), [fastlane](https://github.com/fastlane/fastlane), [App Store Compliance](https://github.com/mjmirza/app-store-compliance), [Apple review guidelines](https://developer.apple.com/app-store/review/guidelines/), [Google Play Developer Policy Center](https://play.google.com/about/developer-content-policy/), [Sentry Flutter](https://github.com/getsentry/sentry-dart), [PostHog mobile replay](https://posthog.com/docs/session-replay/mobile), [Wiredash](https://github.com/wiredashio/wiredash-sdk).

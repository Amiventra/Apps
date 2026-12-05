# Choose and implement a mobile client

## Identify the active architecture

Read the manifest, package lock, build configuration, CI and at least one complete feature. Distinguish the distributed app from examples, test fixtures and libraries. A Flutter project normally contains Android and iOS directories. Check which code owns the root screen before proposing native edits. Treat the project's pinned toolchain and documented commands as the starting point.

| Existing evidence | Implementation path | Proof to collect |
|---|---|---|
| Flutter application in pubspec.yaml and a Dart application entry | Use its routing, state, persistence and networking packages. Respect platform adapters. | Widget test, supported target build, profile trace for performance changes. |
| Android application Gradle module and Compose activity | Use existing Kotlin state holder and lifecycle-aware collection. | Relevant Gradle variant, UI test, device benchmark when performance matters. |
| Xcode app target with SwiftUI or UIKit entry | Preserve deployment target, navigation, concurrency and dependency conventions. | Scheme builds and tests, VoiceOver and physical-device evidence when applicable. |
| Kotlin Multiplatform targets and shared source sets | Put portable logic in common code. Choose sharing of UI per feature. | Build each target actually affected, including the iOS host. |
| React Native or Expo app entry and native project/config | Use the current native or managed workflow, existing navigator and installed modules. | JavaScript tests and real target builds for permissions, linking or native module changes. |

For a new app, decide who maintains it, which devices must receive it, and which OS features are central. Flutter is a candidate for one shared custom UI. Compose Multiplatform fits teams sharing Kotlin. Native clients suit products whose experiences depend heavily on platform services and conventions. React Native is viable for a JavaScript/TypeScript team. Preserve the existing choice when it can meet the acceptance criteria. Record the reason for any new dependency and how to remove it.

## Deliver one vertical slice

Define the screen, view state, application action, repository boundary and backend response together. Write a small fixture for success and one relevant failure. Expose a stable accessibility identifier for the primary control. Implement persistence only for data that must survive navigation or restart. If optimistic UI is appropriate, specify rollback, idempotency and refresh reconciliation. Build, test and exercise this slice before multiplying it across screens.

### Flutter

Use widget constraints and theme tokens at the shared UI boundary. Let the state owner expose immutable view data and explicit actions. Dispose subscriptions and controllers at the owning lifecycle boundary. For plugins such as camera, push and biometrics, test native configuration, denied permissions and app resumption on both targets. Use the Flutter team's skills for layout, localization, previews or test scaffolding as needed.

Start with the project's analyzer and test commands. For standard Dart/Flutter projects these include `flutter analyze` and `flutter test`. Run relevant integration tests on an available supported target. For jank, use a profile build on a representative device and distinguish slow UI work from slow rasterization.

### Android and Kotlin

Model loading and recoverable errors in the view state. Persist transient route or form state according to the app's existing lifecycle model. Collect data from the existing source of truth. Use persistent background work and a single durable upload owner for operations that must survive reboot or a stopped process. Keep hardware capabilities separate from business logic. Test permission denial, process death and upgrade with pre-existing local data.

Use the repository's Gradle wrapper and actual module and variant names. Inspect `./gradlew tasks` if unclear. Use Now in Android as a reference for Macrobenchmark and Baseline Profiles. Benchmark your own start-to-first-useful-screen and scrolling journeys with equivalent data and compilation settings on the same device before and after changes.

### iOS and Swift

Keep view updates on their intended actor. Inject dependencies into state transitions, handle cancellation and discard obsolete responses after account or route changes. Check Dynamic Type, navigation restoration, deep links, background/foreground and app extensions when relevant. Use TCA when existing architecture or complex coordinated effects justify its dependency; exercise reducer state and effects in TestStore and UI behavior in XCUITest.

Inspect Xcode schemes and deployment targets. Build and test the applicable workspace or project and destination. Separate simulator compatibility from physical-hardware behavior. Use Instruments to localize main-thread work, excessive view updates or scrolling hitches.

### Shared Kotlin and React Native

Keep OS-specific permissions, native views and background lifecycle behind typed interfaces. For Compose Multiplatform, test list and gesture interactions where a native UIKit view is embedded. Preserve native services that require separate platform implementation. For React Native, distinguish an Expo Go test from the actual native build when a feature requires a native module. Exercise deep linking and notifications on the actual distribution configuration.

References: [Flutter agent plugins](https://github.com/flutter/agent-plugins), [Android skills](https://github.com/android/skills), [Now in Android](https://github.com/android/nowinandroid), [SwiftUI Agent Skill](https://github.com/twostraws/SwiftUI-Agent-Skill), [TCA](https://github.com/pointfreeco/swift-composable-architecture), [Compose Multiplatform](https://github.com/JetBrains/compose-multiplatform), [React Native environment setup](https://reactnative.dev/docs/set-up-your-environment), [Flutter performance diagnostics](https://docs.flutter.dev/tools/devtools/performance).

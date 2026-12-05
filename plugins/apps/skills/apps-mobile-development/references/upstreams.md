# Choose upstreams for the job

Use the [latest Apps source inventory on main](https://github.com/Amiventra/Apps/blob/main/sources.lock.json) to find the current recorded revision, principal license and canonical URL. This moving link is not guaranteed to match an older installed skill; for a version-matched inventory, consult the lockfile at the Git commit from which the skill was installed. Locate the material in `upstreams/<owner>/<repo>` in the Apps checkout. A standalone skill install contains this guide and the inspection script. Fetch the corresponding reference only when it helps the task. Inspect upstream code as third-party material. Review a dependency's compatible published version and license before adding it to a product.

| Need | Start with | Decision |
|---|---|---|
| A design system or feedback state | nextlevelbuilder/ui-ux-pro-max-skill, duobaseio/forui, widgetbook/widgetbook | Specify the actual framework. Use a Flutter component library only on Flutter. Test long text, uncommon states and accessibility independently of visual review. |
| Responsive Flutter or a mobile backend client | flutter/agent-plugins, supabase/supabase-flutter | Use the existing Dart SDK constraints and routing. Inspect artifacts for both target platforms. |
| Android performance or adaptive layouts | android/skills, android/nowinandroid | Adapt the benchmark and Baseline Profile journey to your app, release configuration and reference handset. |
| Native Apple screens and state | twostraws/SwiftUI-Agent-Skill, pointfreeco/swift-composable-architecture, supabase/supabase-swift | Use TCA when testable coordination across effects justifies it. TestStore and UI automation exercise different boundaries. |
| Shared Kotlin UI | JetBrains/compose-multiplatform, supabase/supabase-kt | Decide which views stay platform-native. Check native SDK interoperability and version compatibility. |
| Shared motion assets | rive-app/rive-runtime and its Flutter, Android and Apple runtimes | Integrate the platform wrapper. Test an actual animation on a representative phone and supply reduced-motion behavior. |
| Supabase data and API | supabase/supabase, supabase/cli, supabase/agent-skills | Run versioned migrations locally, test authorization with real roles and validate contract compatibility. Expose only intended data. |
| Offline read models | powersync-ja/powersync-service and its Dart, Swift or Kotlin SDK | Scope download streams per identity. Select one owner for uploads. Separate local pending state from the authoritative committed result. |
| Feedback, analytics or crashes | PostHog/posthog and its mobile SDKs, wiredashio/wiredash-sdk, getsentry/sentry-dart, getsentry/sentry-cocoa, getsentry/sentry-java | Choose according to the question and data sensitivity. Check platform/version feature support. Server and client licenses can differ. |
| Device journeys | appium/appium, its platform drivers, mobile-dev-inc/Maestro | Use the driver's documented hardware and build modes. For release Flutter apps prefer OS-visible semantics and a compatible platform driver. |
| Packaging and review | fastlane/fastlane, RevylAI/greenlight, mjmirza/app-store-compliance | Automate distribution, scan real artifacts and review current platform policy. Each step yields different evidence. The playbook carries its own terms. |

If the target uses another stack, preserve its client and backend and translate the contracts, UI states and verification steps to the available tools. The inventory is a set of options, not a dependency list for the application.

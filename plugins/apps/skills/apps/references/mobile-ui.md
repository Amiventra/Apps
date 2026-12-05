# Build an adaptive mobile interface

## Define one journey

Start with the person, their intended action and the observable outcome. Map each screen to its source of data, controls, navigation destination and recovery action. Follow existing product language and platform conventions. For a new app, ask what the user needs to accomplish on the first screen before selecting its components.

Sketch the complete first-use and repeat-use journeys. Give each screen one primary action when feasible. Preserve the platform's back gesture, focus handling and dismissal behavior. For branching flows, document what happens to unfinished inputs when someone goes back, changes accounts or returns after process death.

## Make feedback describe the underlying data

For every asynchronous action, identify which event permits each visible state. Disable duplicate submissions while an operation is in progress. Retain recoverable input. When an API may already have acted, reconcile its operation identifier before retrying. Label cached information with its last successful sync.

| Example state | Evidence to display it | Presentation and action |
|---|---|---|
| Locally saved | Durable local write completed | Show a pending label and allow reopening after restart. |
| Received | Server acknowledged the operation ID | Show receipt of the request and the expected next step. |
| Under review | Backend assigned a review state | Explain who acts next. Refresh the same record. |
| Complete | Canonical record confirms the business outcome | Show the result with a durable, accessible detail view. |
| Failed | Error category and retry disposition are known | Explain what happened and preserve input for safe recovery. |

Drive icons, colors, haptics and motion from this same state. Use text or an accessible label for every status. A successful network request may acknowledge a submission before the final business operation completes.

## Implement the screen

1. Identify reusable design tokens for type, spacing, surfaces, corner radii and contrast. Build the smallest useful set of components. Let platform controls handle text input, selection, menus and accessibility when they meet the design.
2. Adapt to the available width, insets, keyboard and text scale. Keep the focused control and primary action reachable. On wider screens, use a list and detail pane when both help the task. Preserve selection when switching layouts.
3. Use localized resources for strings, plurals, dates, currency and numbers. Test real long translations, empty values, a second script or right-to-left text when supported, and multiline errors. Keep content order meaningful for screen readers.
4. Give controls accessible names, roles, target sizes and state. Announce significant asynchronous changes once. Check reading order, focus restoration, large type, high contrast, keyboard input and reduced motion on the supported platforms.
5. Use motion to explain a change in position, state or hierarchy. Prefer platform transitions for routine navigation. Choose a shared Rive asset for distinctive interactive motion used on multiple clients. Support static end states, pause offscreen work and measure the actual device frame timings.

For Flutter, use the existing component system first. Forui supplies a customizable widget set and theme-driven haptics; verify SDK constraints before adding it. Register representative Widgetbook cases for states that are hard to reproduce on demand. For Kotlin or Swift, use native previews and semantics. A cross-platform design brief should specify the target framework and expected platform-specific behavior.

## Verify the interaction

Render initial, loading, empty, populated, denied, offline and retry states that apply. Test smallest supported viewport, largest supported text, keyboard visible, day/night theme and at least one long localized label. Recheck gesture navigation and accessibility announcements on a device. For a usability claim, give a representative person a task and record where they hesitate or interpret the state incorrectly. A screenshot documents appearance; a completed journey documents behavior.

References: [UI UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill), [Forui](https://github.com/duobaseio/forui), [Widgetbook](https://github.com/widgetbook/widgetbook), [Rive runtime](https://github.com/rive-app/rive-runtime), [Flutter accessibility](https://docs.flutter.dev/ui/accessibility-and-internationalization/accessibility), [Apple accessibility](https://developer.apple.com/accessibility/), [Android accessibility](https://developer.android.com/guide/topics/ui/accessibility).

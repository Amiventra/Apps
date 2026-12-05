# Apps

Apps combines source from the mobile development stack with an installable skill for ChatGPT and Codex. Use it to build a mobile feature through its real UI, API and database, diagnose a performance regression, or verify a release. The plugin is self-contained so you can install it without downloading the source collection.

## Use the skill

The skill is displayed as **Apps**. Its case-sensitive Agent Skills identifier is `apps` (invoke with `$apps` in Codex).

In Codex with plugin support:

```bash
codex plugin marketplace add Amiventra/Apps --ref main --sparse .agents/plugins --sparse plugins/apps
codex plugin add apps@amiventra-apps
```

Start a task inside the target application repository. For example:

> Use $apps to implement an offline field-service check-in with one photo. Keep the existing mobile framework and backend, make retries safe, add permission and accessibility states, and verify which results survive a restart.

> Use $apps to diagnose scrolling delays on the activity screen. Measure the existing build, find the slow layer, make the smallest effective change and repeat the same measurement.

> Use $apps to prepare the Android and iPhone release. Check the actual signed packages and distinguish simulator results, physical-device results, store-delivered results and pending checks.

## Versioned packages and upgrades

The [Verify the Apps toolkit workflow](https://github.com/Amiventra/Apps/actions/workflows/verify.yml) publishes a distribution artifact for each successful build. Select a successful run on main and download the artifact named `apps-distribution-<commit>`. It contains a standalone skill ZIP, a Codex plugin ZIP, and a release manifest with their SHA-256 hashes, byte sizes, version and source commit. Actions artifacts expire; you can always rebuild from the intended commit using a sparse checkout.

For ChatGPT, upload the standalone skill ZIP using the skill management interface, if available to your account. Update the existing skill rather than creating a second one. Availability depends on workspace settings. [ChatGPT skills](https://help.openai.com/en/articles/20001066-skills-in-chatgpt) · [Plugin packaging](https://developers.openai.com/plugins/build/plugins)

For a lightweight local build:

```bash
git clone --depth 1 --filter=blob:none --sparse https://github.com/Amiventra/Apps.git Apps-skill
cd Apps-skill
git sparse-checkout set .agents/plugins plugins/apps tools
python3 tools/check.py --plugin-only
python3 tools/package_skill.py --out dist
```

The package builder reads committed Git objects rather than including untracked content or caches. Its ZIP contents and metadata are deterministic for a given source commit and compatible Python/zlib implementation. No upstream source collection is included.

To install or upgrade a standalone Codex skill, use Python 3.11+:

```bash
VERSION=$(python3 -c 'import json; print(json.load(open("dist/release-manifest.json"))["version"])')
HASH=$(python3 -c 'import json; print(json.load(open("dist/release-manifest.json"))["archives"]["skill"]["sha256"])')
python3 tools/install_skill.py "dist/apps-${VERSION}.zip" --sha256 "$HASH" --replace
```

The installer checks the expected hash, ZIP paths and skill structure before replacing an existing directory. An identical installation is unchanged. A different installation is backed up outside the discoverable skills directory at `apps-skill-backups/` under its parent. The command reports the backup path; keep it until the new skill works. Without `--replace` a differing installation is refused. If upgrading from v1.1.0 or older, the installer also moves the previous `apps-mobile-development` directory outside the skills directory into a backup and reports its path as `legacy_backup`, so both names are not active at once. Pass `--dest /path/to/skills` to target another Codex home. After a successful update, restart Codex or open a fresh session and test `$apps`. In the unlikely event of an interrupted upgrade, inspect the backup and installation lock before retrying. Checksums verify the downloaded bytes against the manifest, not independent publisher identity; obtain the manifest and archive from the intended trusted commit/run.

Do not install both the marketplace plugin and a standalone copy in the same Codex environment unless you have explicitly resolved duplicate skill names.

The [skill](plugins/apps/skills/apps/SKILL.md) routes tasks to guidance for Flutter, native Android and iOS, Kotlin Multiplatform, existing React Native/Expo apps, API and database work, offline synchronization, and release verification. Its read-only inspector inventories an existing checkout without executing project code.

```bash
python3 plugins/apps/skills/apps/scripts/inspect_mobile.py /path/to/your/app
```

## Get the combined sources

The [source inventory](sources.lock.json) records each canonical repository, full commit, exact tree, license summary, and inclusion mode. The [source catalog](SOURCES.md) provides links to the originals and local source paths. Use a new directory for a full checkout:

```bash
GIT_LFS_SKIP_SMUDGE=1 git -c 'url.https://github.com/.insteadOf=git@github.com:' clone --depth 1 --recurse-submodules --shallow-submodules https://github.com/Amiventra/Apps.git
cd Apps
python3 tools/check.py --require-snapshots --check-worktree
python3 -m unittest discover -s tests -v
```

The offline metadata check validates the committed representation, not the canonical origin or checkout completeness. Add `--verify-upstream` to fetch and independently bind each locked commit to its canonical tree. The full-checkout command above also checks files on disk, tracked changes, and initialized nested submodule revisions. A sparse skill-only installation can use `--plugin-only`.

Each snapshot is a normal tracked directory at `upstreams/<owner>/<repo>`. Its Git tree matches the pinned original, including upstream notices, executable bits and symlinks. A small number of repositories retain their original checkout as pinned submodules. Recursive cloning also checks out the pinned native dependencies of the Rive wrappers. Upstream Git LFS objects, toolchains, package dependencies and external services follow each project's own setup. The combined collection is a source reference. Choose the packages your application needs and use that framework's build instructions.

## Optional Git LFS test assets

Some Rive examples use Git LFS. The snapshots preserve the original pointer files. The import verifies and mirrors the reviewed Rive assets to Apps, and the consumer check reads them back from Apps and verifies each SHA-256. The full checkout command skips large-file downloads. Use Git LFS for fixtures when you need them. To obtain a pinned test fixture with Git LFS installed, run the following in a directory outside Apps. Use the corresponding repository and revision from the source inventory when working on another fixture.

```bash
GIT_LFS_SKIP_SMUDGE=1 git clone https://github.com/rive-app/rive-flutter.git rive-flutter-assets
git -C rive-flutter-assets lfs install --local
GIT_LFS_SKIP_SMUDGE=1 git -C rive-flutter-assets checkout --detach 8fd5845bcd10593792e7cc2b814f490bf2f166c9
git -C rive-flutter-assets lfs pull origin
```

## Verify the toolkit

The lightweight verification workflow covers all commits to main and pull requests. Source and installation changes also trigger a read-only recursive consumer checkout, canonical pin verification and destination LFS read-back. The import workflow validates each candidate before pushing and checks a fresh complete checkout at its published commit. Pending snapshots are permitted in pre-import metadata checks; `--require-snapshots` rejects them in the final import check.

```bash
python3 tools/check.py --plugin-only
python3 tools/check.py --require-snapshots --verify-upstream --check-worktree
python3 tools/render_sources.py --check
```

Use the first command for a skill-only sparse checkout. The second needs a full initialized checkout and GitHub connectivity. See [CHANGELOG.md](CHANGELOG.md) for QA changes.

## Maintain the collection

The import workflow reads the approved source lock on the default branch. It fetches pinned commits into disposable repositories, imports eligible source as Git objects, verifies exact trees, and fast-forwards the branch. Source code and builds from an imported repository do not run during import. A new source can first enter as a pinned gitlink. If GitHub rejects an upstream snapshot for secret protection or missing LFS payloads, the workflow keeps its existing gitlink and records the reason in the catalog. Other errors stop publication. When repinning an existing snapshot, stage the new pinned gitlink and its module entry with the corresponding lock change; use a clean disposable checkout to run the import. Keep previously published commits and record the reason for a changed import mode.

```bash
python3 tools/check.py
python3 -m unittest discover -s tests -v
```

Amiventra-authored toolkit files are MIT-licensed (see [LICENSE](LICENSE) and [license scope](LICENSES.md)). The standalone skill includes its own copy of the MIT license. Third-party projects retain their own copyright and licenses. See the notices inside each snapshot or pinned upstream. A license on one source does not cover the rest of the collection.

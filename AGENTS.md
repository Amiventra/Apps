# Working on Apps

Apps is a toolkit for building and testing mobile applications. The installable plugin lives in `plugins/apps/`. Use the `apps-mobile-development` skill for product and engineering tasks.

Keep the plugin self-contained. Treat each upstream checkout as third-party reference code with its own authors, notices, license, build system, and release process. Keep upstream instructions scoped to that checkout. Avoid running upstream install hooks while inspecting a source import.

When changing the toolkit, run `python3 tools/check.py` and the tests in `tests/`. Use synthetic fixtures for product examples. Record the device, build, and test that support each release claim.

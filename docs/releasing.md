# Releasing

Releases use a **Release** button, a draft you check over, and immutable
releases; publishing is a final approval step on the workflow run.

1. Set `__version__` in `mecleaner/__init__.py`: `X.Y` or `X.Y.Z`, with `b1`,
   `b2`... for a beta (or `rc1`). In `CHANGELOG.md` give the version a
   `## X.Y - YYYY-MM-DD` section: it becomes the release notes. If a platform
   hasn't been tested on hardware, say so at the top. Commit and push to
   `master`.
2. On GitHub, open **Actions → Release → Run workflow**, enter the version and
   run it. It refuses to run if it isn't on `master`, the version isn't the one
   in the code, the tag already exists, or the changelog has no dated section.
3. It runs the same jobs as every push (`tests.yml`). Only if all of them pass
   does it tag the commit `vX.Y` and make a **draft** release with
   `me_cleaner.pyz`, `SHA256SUMS` and the notes, after attesting its build
   provenance. (Pushing the tag yourself does the same. If you made the draft by
   hand first, CI attaches the files to it.)
4. Edit the draft's title and notes if you like, and try the download. It must
   be the same file that you get from the tagged commit with:

       python3 tools/build_single.py me_cleaner.pyz

   Betas are marked as pre-releases (never "Latest"), both on the draft and
   again when publishing.
5. Approve the waiting **Publish release** job on the workflow run (**Review
   deployments**). It checks that the draft still holds the files, then
   publishes it. Don't publish the draft by hand: the job would then fail its
   check, though the release itself would be fine.
6. Set `__version__` to the next development version (e.g. `1.3b2.dev0`) and
   add an `## Unreleased` section to the changelog, so that the reports made
   with `master` aren't confused with those of the release.

Releases are immutable: once published, files can't be added or replaced and the
tag can't be reused, so a mistake means a new version.

If a job fails for a temporary problem, use **Re-run failed jobs**. If the draft
is wrong and the code has to change, reject the *Publish release* job, delete the
draft and its tag, fix it and start again from step 2.

If a published release turns out to be dangerous, say so at the top of its notes,
which can still be edited, and release a fixed version.

## One-time setup

In **Settings → Environments**, create an environment named `release`:

- **Required reviewers:** yourself (and anyone else who may publish).
- **Prevent self-review:** off, since you start the releases yourself.
- **Deployment branches and tags:** "Selected branches and tags", with a branch
  rule `master` (the Release button runs from `master`) and a tag rule `v*` (for
  tags pushed by hand).

Without required reviewers, the publish job runs without waiting, and GitHub
creates an unprotected environment on the first run if none exists.

In **Settings → General → Releases**, turn on **Enable release immutability**.

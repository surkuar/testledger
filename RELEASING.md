# Releasing TestLedger

A release publishes the engine to [PyPI](https://pypi.org/project/testledger/) and then updates the GitHub Action on the [Marketplace](https://github.com/marketplace/actions/testledger-test-estate-balance-sheet), which lives in [surkuar/testledger-action](https://github.com/surkuar/testledger-action).

Releases are cut from `main`: there is no release or develop branch. A version is a tag, `vX.Y.Z`, and pushing that tag is what publishes to PyPI.

## Before you start

**Is a release needed?** Look at `## [Unreleased]` in [CHANGELOG.md](CHANGELOG.md). If it only lists CI or docs changes, there is usually nothing to ship. One exception: the PyPI project page shows the README as it was at the last release, so README changes reach PyPI only with a new version.

**Which version?** TestLedger is pre-1.0:

| Bump | When |
|---|---|
| Patch, `0.2.0` → `0.2.1` | Bug fixes and docs only; results, config and output are unchanged |
| Minor, `0.2.0` → `0.3.0` | New features, or any change that moves the numbers or changes config or output |

## 1. Open a release PR

```bash
git switch main && git pull
git switch -c release/X.Y.Z
```

Edit:

- `pyproject.toml`: `version = "X.Y.Z"`
- `src/testledger/__init__.py`: `__version__ = "X.Y.Z"`
- `CHANGELOG.md`: rename `## [Unreleased]` to `## [X.Y.Z] — YYYY-MM-DD`, then add a new, empty `## [Unreleased]` above it. If the numbers move, say so at the top of the section, as 0.2.0 does, so nobody compares old and new results directly.
- `README.md` and `docs/design.md`: change any `@v<previous>` to `@vX.Y.Z`.

```bash
git commit -am "Release X.Y.Z"
git push -u origin release/X.Y.Z
gh pr create --title "Release X.Y.Z" --fill
```

## 2. Merge it

Merge once `CI OK` passes. Its `Build and install the package` job builds the sdist and wheel and runs the demo from the installed wheel, so packaging problems show up here rather than during the upload.

## 3. Tag `main` to publish

Wait for CI on `main` to pass for the merge commit, then:

```bash
git switch main && git pull
git tag -a vX.Y.Z -m "testledger X.Y.Z"
git push origin vX.Y.Z
gh run watch    # pick the "Publish to PyPI" run
```

The tag starts [`publish.yml`](.github/workflows/publish.yml). It checks that the tag matches `pyproject.toml`, runs the tests, builds, runs `twine check --strict`, test-installs the wheel, and uploads to PyPI by trusted publishing (no stored token). The `pypi` environment only accepts `v*` tags.

**This is the point of no return:** PyPI never accepts the same version twice. Check the version and changelog before pushing the tag.

## 4. Check PyPI

```bash
pip install --no-cache-dir testledger==X.Y.Z
python -c "import testledger; print(testledger.__version__)"
```

If https://pypi.org/project/testledger/ still shows the old version, reload it without the cache (Ctrl+F5): the page is cached for a while.

## 5. Update the Marketplace action

In [surkuar/testledger-action](https://github.com/surkuar/testledger-action):

1. Open a PR that sets the `testledger-version` default in `action.yml` to `vX.Y.Z` and updates the `@v<previous>` example and the version table in `README.md`.
2. Merge once `Action (engine default)` passes. That job installs the new default and fails if the installed engine isn't `X.Y.Z`.
3. Tag `main` there: `git tag -a vX.Y.Z -m "TestLedger Action vX.Y.Z" && git push origin vX.Y.Z`.
4. In the web UI (GitHub offers no API for this): **Releases → Draft a new release**, choose the existing tag `vX.Y.Z`, tick **Publish this Action to the GitHub Marketplace**, title it `TestLedger Action vX.Y.Z`, link the [changelog](CHANGELOG.md) section in the notes, and publish. Publishing needs two-factor authentication on the account.
5. Check that the [listing](https://github.com/marketplace/actions/testledger-test-estate-balance-sheet) shows the new version.

## If something goes wrong

| Problem | What to do |
|---|---|
| `publish.yml` says the tag doesn't match the version | Delete the tag (`git push origin :refs/tags/vX.Y.Z` and `git tag -d vX.Y.Z`), fix the version in a PR, then tag again |
| It fails before the upload step (tests, build, `twine`) | Nothing reached PyPI. Fix it on `main`, delete the tag, and tag the new commit |
| A broken version reached PyPI | Release the next patch version with the fix, then yank the broken one on PyPI (Manage project → Releases → Options next to the version → Yank) so `pip` stops choosing it |
| The Marketplace listing still shows the old version | Check the release on testledger-action isn't a draft and has the Marketplace box ticked; the listing follows that repo's latest release, not this repo's tags |

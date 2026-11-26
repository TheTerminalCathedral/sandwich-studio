# Automation: what is planned

**No workflow is active in this repository.** Until automation is approved, the checks are run locally (`CONTRIBUTING.md`) and
their result is written in the pull request. A private repository has a limited free allowance of minutes, Windows minutes count
more than once, and the full suite takes about 90 minutes; therefore automation needs a decision first.

`docs/ci/validate.yml` is a prepared workflow. It does nothing here: GitHub only reads `.github/workflows/`. It has not been run.

| Check | Locally | Prepared | Remaining |
|---|---|---|---|
| Repository, licences, secrets, paths, language | `tools/verify_repository.py` | yes | approval |
| Tests of the repository tools | `tools/tests` | yes | approval |
| Build and identity | `tools/build_release.py` | yes | approval |
| Distribution: install the built ZIP and verify it | by hand | yes | approval |
| English-only product tests | yes | yes | approval |
| Full regression suite | yes | optional step when started by hand | run time, and whether hosted runners can show the confirmation windows, are not known |
| Upgrade and rollback chain | private harness | no | move a sanitized version of it here |
| Dependency and secret scanning by GitHub | no | no | depends on the account plan |

## Rules on GitHub

Branch rules for `main` are a setting of the repository and are not stored in these files. Where the account plan does not
support them for a private repository, the pull-request way of working is an agreement, not an enforced rule. Check
*Settings → Rules* for what is really active before you rely on it.

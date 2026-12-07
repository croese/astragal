# Releasing astragal

Releases go to PyPI from GitHub Actions ([`publish.yml`](.github/workflows/publish.yml))
using [Trusted Publishing](https://docs.pypi.org/trusted-publishers/), so no
API token is needed.

## One-time setup

1. Create accounts on [pypi.org](https://pypi.org/account/register/) and
   [test.pypi.org](https://test.pypi.org/account/register/). They are separate
   sites. Turn on two-factor authentication on both, since PyPI requires it.
2. On each site, go to **Account settings → Publishing → Add a new pending
   publisher → GitHub** and enter:

   | Field             | pypi.org      | test.pypi.org |
   | ----------------- | ------------- | ------------- |
   | PyPI project name | `astragal`    | `astragal`    |
   | Owner             | `croese`      | `croese`      |
   | Repository name   | `astragal`    | `astragal`    |
   | Workflow name     | `publish.yml` | `publish.yml` |
   | Environment name  | `pypi`        | `testpypi`    |

   A pending publisher does **not** reserve the name. The first successful
   upload does.
3. Optional: in the GitHub repo, open **Settings → Environments → pypi** and
   add yourself as a required reviewer. Each PyPI upload then waits for your
   approval. GitHub creates the environment the first time the workflow uses
   it, or you can create it ahead of time.

## Dry run on TestPyPI

1. On GitHub, open **Actions → Publish → Run workflow** and run it on `main`.
2. Install the result in a throwaway environment. TestPyPI doesn't host the
   dependencies, so take those from the real PyPI:

   ```sh
   uv run --isolated --no-project \
     --index https://test.pypi.org/simple/ --index-strategy unsafe-best-match \
     --with astragal python -c "import astragal; print(astragal.__version__)"
   ```

TestPyPI, like PyPI, never accepts the same version twice. To repeat the dry
run, bump the version first, for example to `0.1.0rc2`.

## Links in the README

PyPI shows `README.md` as the package page, where relative links like
`[guide](docs/cli.md)` break (they point at pypi.org). The README's links are absolute
and point at the release's tag, e.g.
`https://github.com/croese/astragal/blob/v0.1.0/docs/cli.md`, so each release's page
matches that release. They 404 on GitHub until the tag exists. Update them to the new
tag in each release.

The header image is the exception: it links to `main`, so it shows on GitHub before a
tag exists.

## Making a release

1. Update `version` in `pyproject.toml`, the version in `tests/test_package.py`, the
   README's links to the new tag, and the changelog: replace "(unreleased)" with the
   date. Then commit and push.
2. On GitHub, create a release with the tag `v<version>`, for example `v0.1.0`.
3. Publishing the release runs the workflow. It checks that the tag matches the
   version, runs the tests, builds the package and uploads it to PyPI.

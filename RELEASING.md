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

## Before the first release meant for people to try

Pending items. Remove each one once it's done.

- **Add a console command**, so installs get `astragal` on their PATH. Today the CLI only runs as
  `python -m astragal`. Wait until it shows something distinctive (outcomes
  from step 3, or packs from step 5), because the command's name, flags and
  output format become a public interface once released. Before adding it,
  decide whether `--seed`, `--json`, `--verify` and the text output format are stable, and choose the
  name (`astragal`, or something shorter like `roll` that's more likely to
  clash with other tools). Then add to `pyproject.toml`:

  ```toml
  [project.scripts]
  astragal = "astragal.__main__:main"
  ```

- **Write the CLI guide**, as a README section or `docs/cli.md`, once the command's
  name and options are settled (see the previous item). Until then, the `--help` text and
  the docstring in `src/astragal/__main__.py` are the CLI's documentation: keep them
  current with each change. Cover rolling, `--seed`, `--pack`, saving rolls with `--json`
  and checking them with `--verify`, with examples from the step 5 packs.

- **Make README links absolute.** PyPI shows `README.md` as the
  package page (`readme = "README.md"` in `pyproject.toml`), but relative
  links like `[design](docs/design.md)` only work on GitHub. On PyPI they
  point at pypi.org and break. Use absolute links instead, e.g.
  `https://github.com/croese/astragal/blob/main/docs/design.md`, and the same
  for images (`https://raw.githubusercontent.com/croese/astragal/main/...`).
  Linking to a release tag (`/blob/v0.1.0/...`) instead of `main` keeps an
  old release's page matching that release. The current README already has
  one relative link (to `docs/design.md`).

## Making a release

1. Update `version` in `pyproject.toml`, then commit and push.
2. On GitHub, create a release with the tag `v<version>`, for example `v0.1.0`.
3. Publishing the release runs the workflow. It checks that the tag matches the
   version, runs the tests, builds the package and uploads it to PyPI.

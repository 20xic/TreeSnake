<div align="center">

```
                                  -
                                 :@:   .
                                 -@..=**:
              -+*****+=:         +@%%+.
            =%@%+%@@@@@@%:      .%@#.
          :@@@@@#@@@##@@@@.    :@@+
           -+++++-:.  +@@@=   =@@=
                    .+@@@@:  =@@:    :
                 .=#@@@@#.  =@@: :+##+
               -#@@@@%+:   =@@*=%%*:
              *@@@%=.     +@@@@#-
             +@@@*       .@@@@+-***+-.
             *@@@-     ..+@@@+=@@@@@@@#.
             :@@@@#+==##-@@@# :...:+@@@@.
              .*@@@@@@@:*@@@-       *@@@-
                 :=+++=.@@@#       :%@@@:
              .:::...  :###+    .-*@@@@=
           :*%@@@@@@@@@%##****#%@@@@@#.
          +@@@@#++++*#%@@@@@@@@@@%#=.
         =@@@*.       +++=-----:.
         +@@@.       *@@@-
         .%@@@*=-== =@@@*
           =#@@@%*:+@@@@.=*-.  .:
              ...-%@@@@@:.%@@@@@*
                :==----=- .-===:
   _                                  _
  | |_ _ __ ___  ___ ___ _ __   __ _| | _____
  | __| '__/ _ \/ _ \/ __| '_ \ / _` | |/ / _ \
  | |_| | |  __/  __/\__ \ | | | (_| |   <  __/
   \__|_|  \___|\___||___/_| |_|\__,_|_|\_\___|
```

**Scan your directory tree. Feed it to an LLM. Ship faster.**

</div>

---

treesnake scans a directory tree and exports its structure and file contents in formats optimized for humans, LLMs, or machines. Use it to instantly copy your entire codebase into a prompt, save it to a file, or pipe it wherever you need.

## Features

- **Four output formats** — human-readable tree, LLM-optimized text, nested XML, or JSON
- **Three output destinations** — stdout, file, or clipboard
- **Flexible filtering** — exclude dirs, files, or just their content via patterns, globs, or regex
- **Config file support** — store your settings in `.env`, `.yml`, `.toml`, or `.json`
- **Cross-platform** — Windows, macOS, Linux
- **Single binary** — ships as a standalone `.exe` / binary, no Python required

## Installation

### Download binary (recommended)

Grab the latest binary for your platform from [Releases](https://github.com/20xic/TreeSnake/releases):

| Platform | File |
|----------|------|
| Windows  | `treesnake.exe` |
| macOS    | `treesnake-macos` |
| Linux    | `treesnake-linux` |

### From source

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) to install the CLI from a checkout.

```bash
git clone https://github.com/20xic/TreeSnake.git
cd TreeSnake
uv tool install .
```

## Quick start

```bash
# Scan current directory and print to console
treesnake scan .

# Copy your codebase to clipboard for an LLM prompt
treesnake scan . --fmt llm --output clipboard

# Save to file
treesnake scan . --fmt llm --output file --out-file context.txt
```

## Commands

### `scan`

Scan a directory and output its structure.

```
treesnake scan [PATH] [OPTIONS]
```

| Option | Short | Description |
|--------|-------|-------------|
| `--config PATH` | `-c` | Path to a config file. |
| `--fmt` | `-f` | Output format: `default`, `llm`, `xml`, `json` |
| `--output` | `-o` | Destination: `stdout`, `file`, `clipboard` |
| `--out-file PATH` | | Output file path (required when `--output=file`) |
| `--exclude-dir` | `-ed` | Exclude a directory entirely. Repeatable. |
| `--exclude-file` | `-ef` | Exclude a file entirely. Repeatable. |
| `--no-content-dir` | `-ncd` | Include directory name but not its contents. Repeatable. |
| `--no-content-file` | `-ncf` | Include file name but not its contents. Repeatable. |

When writing to a file, TreeSnake excludes that path from the scan and replaces
the previous export only after writing the new one successfully.

Scans skip symbolic links inside the tree, Windows junctions, `.git`, `.ssh`,
`.env` and `.env.*` entries, and common key filenames and extensions such as
`id_ed25519`, `.key`, and `.pem`. Ordinary filters can still select
`.env.example`, `.env.sample`, and `.env.template`. These defaults use names
and extensions as their criteria.

**Output formats:**

- `default` — indented tree with file sizes, human-readable
- `llm` — token-efficient format with file paths as headers, ideal for LLM context
- `xml` — nested `<project>`/`<directory>`/`<file>` tree; makes the hierarchy explicit for an LLM, each file carries its full `path`, and content is kept verbatim in CDATA
- `json` — structured JSON, useful for piping into other tools

```xml
<?xml version="1.0" encoding="UTF-8"?>
<project name="myapp">
  <file name="main.py" path="myapp/main.py" size="42"><![CDATA[
print("hello")
]]></file>
  <directory name="core">
    <file name="scanner.py" path="myapp/core/scanner.py" size="1204"><![CDATA[
...
]]></file>
  </directory>
</project>
```

**Filtering patterns:**

Patterns support exact names, globs, and regex:

```bash
# Exact match
--exclude-dir .git

# Glob
--exclude-file "*.pyc"

# Regex (prefix with re: or regex:)
--exclude-file "re:^\\..*"   # all hidden files
```

Multiple values can be passed in a single option using spaces:

```bash
--exclude-file "*.pyc *.exe .env"
--exclude-dir ".git venv __pycache__"
```

**Examples:**

```bash
# Minimal scan with inline filters
treesnake scan . \
  --exclude-dir ".git venv __pycache__" \
  --exclude-file "*.pyc .env uv.lock" \
  --fmt llm \
  --output clipboard

# Scan a specific path, save to file
treesnake scan ./src \
  --fmt llm \
  --output file \
  --out-file context.txt

# Use a config file, override format from CLI
treesnake scan . --config treesnake.toml --fmt json
```

---

### `init`

Create a default config file in the given directory.

```
treesnake init [PATH] [OPTIONS]
```

| Option | Short | Description |
|--------|-------|-------------|
| `--fmt` | `-f` | Config format: `env`, `json`, `yaml`, `yml`, `toml` (default: `json`) |
| `--force` | | Write the selected format even if a config already exists. |
| `--gitignore` / `--no-gitignore` | | Set whether scans use `.gitignore` in the generated config. |
| `--update-gitignore` | | Add TreeSnake entries to the project's `.gitignore`. |

`init` preserves an existing config by default. Keep the generated config in
version control when you want to share scan settings with the team.

```bash
treesnake init .                             # creates treesnake.json
treesnake init ./myproject --fmt toml         # creates treesnake.toml in an existing directory
treesnake init . --force                     # rewrites treesnake.json
treesnake init . --update-gitignore          # adds entries to .gitignore
```

---

### `version`

Print the current version.

```bash
treesnake version
# treesnake 1.0.0
```

---

### `art`

Print the treesnake ASCII art.

```bash
treesnake art
```

## Config file

Run `treesnake init . --fmt toml` to generate a config file, then edit it:

```toml
mode = "llm"
output = "file"
out_file = "context.txt"

[config]
exclude_dirs = [".git", "venv", "__pycache__", "dist", "build"]
exclude_files = [".env", "*.pyc", "uv.lock", "*.exe"]
exclude_content_dirs = []
exclude_content_files = ["*.log", "*.lock"]
```

Each CLI option overrides its corresponding setting. For example,
`--exclude-file` replaces the configured `exclude_files` list and keeps
`exclude_dirs`. When enabled, the `.gitignore` at the scan root adds path-based
exclusions. Patterns such as `docs/draft.txt` match relative to that root, and
`/build/` matches only the root `build` directory. A later rule such as
`!docs/keep.txt` can re-include a file when its parent directories are included.
Exclusions set through the config or CLI still apply. `--only-tree` applies the
filters and skips file contents.

Supported formats: `.env`, `.yml`, `.yaml`, `.toml`, `.json`.

## Patterns reference

| Pattern | Example | Matches |
|---------|---------|---------|
| Exact | `.git` | Only `.git` |
| Glob | `*.pyc` | Any `.pyc` file |
| Regex | `re:^\\..*` | Any hidden file/dir |

## Building from source

Install [uv](https://docs.astral.sh/uv/getting-started/installation/). The project supports Python 3.12–3.14.

```bash
uv run --locked python build.py
```

Output binary will be at `dist/treesnake` (or `dist/treesnake.exe` on Windows).

## Development

```bash
# Sync the local environment, including development dependencies
uv sync --locked

# Run tests
uv run --locked pytest

# Lint and format
uv run --locked ruff check .
uv run --locked ruff format .

# Install git hooks (ruff on commit, commit message check)
uv run --locked pre-commit install --hook-type pre-commit --hook-type commit-msg

# Run from source
uv run --locked treesnake scan .
```

### Commits and releases

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/)
(`feat(scan): ...`, `fix(formatter): ...`, `docs: ...`) and are checked by
`cz check` in CI and by the `commit-msg` hook locally.

`main` publishes stable releases. After CI passes, Commitizen reads the commits
since the current version's tag. `fix`, `perf`, and `refactor` trigger a patch,
`feat` triggers a minor release, and `BREAKING CHANGE` or `!` triggers a major
release. CI uses `uv version` to update `pyproject.toml` and `uv.lock`, generates
`CHANGELOG.md` with Commitizen, and pushes the release commit and tag together.
`Release-Stage: post` publishes a post-release such as `v0.5.3.post1` when the
range since the last release does not require a regular version bump.

`next` automatically builds a dev version for new `fix`, `perf`, `feat`, or
breaking changes. A regular `refactor` can request a build with `Release-Stage`.
From stable `0.5.3`, a fix starts `v0.5.4.dev1`, a feature starts
`v0.6.0.dev1`, and a breaking change starts `v1.0.0.dev1`. Dev binaries are
available as artifacts from the GitHub Actions run. The GitHub Releases page
contains stable releases and explicitly requested alpha, beta, and rc builds.
For example, the corresponding stable fix uses the separate tag `v0.5.4`.

Add a `Release-Stage` trailer to request `alpha`, `beta`, or `rc`. The most
recent trailer since the last experimental build takes precedence. An explicit
`dev` trailer can also request a build from a release-only commit. From stable
`0.5.3`, this commit starts `v0.6.0a1`.

```bash
git commit -m 'feat(scan): add a new output format' --trailer 'Release-Stage: alpha'
```

New fixes on the same base advance the dev counter. After an alpha, beta, or
rc, the next dev build targets the following prerelease in that stage, for
example `v0.6.0a2.dev1` after `v0.6.0a1`. A feature or breaking change can raise
the base version. The tag points to the exact version and lockfile, and the
`next` branch contains the source commits. PyInstaller builds binaries for
tagged versions. TreeSnake's update checker uses the latest stable release.

Merge stable fixes from `main` into `next` as needed. When promoting a release
candidate, a regular merge lets CI find the candidate from its source commit.
For a squash merge, use a Conventional Commit title and add a trailer such as
`Release-Candidate: v0.6.0rc1` to the squash message. CI checks the stable
version calculated from the commits against the candidate's base version. After
`main` reaches the tested version, the next stage request starts a new series.

Use `uv version --short` to print the current version or
`uv version --bump patch --dry-run` to preview a local bump.

## License

MIT

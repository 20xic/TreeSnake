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
| `--config PATH` | `-c` | Path to a config file. Overrides inline options. |
| `--fmt` | `-f` | Output format: `default`, `llm`, `xml`, `json` |
| `--output` | `-o` | Destination: `stdout`, `file`, `clipboard` |
| `--out-file PATH` | | Output file path (required when `--output=file`) |
| `--exclude-dir` | `-ed` | Exclude a directory entirely. Repeatable. |
| `--exclude-file` | `-ef` | Exclude a file entirely. Repeatable. |
| `--no-content-dir` | `-ncd` | Include directory name but not its contents. Repeatable. |
| `--no-content-file` | `-ncf` | Include file name but not its contents. Repeatable. |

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
| `--fmt` | `-f` | Config format: `env`, `json`, `yaml`, `toml` (default: `env`) |

```bash
treesnake init .                  # creates .env.treesnake
treesnake init . --fmt toml       # creates treesnake.toml
treesnake init ./myproject --fmt yaml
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
mode = "--llm"
output = "--file"
out_file = "context.txt"

[config]
exclude_dirs = [".git", "venv", "__pycache__", "dist", "build"]
exclude_files = [".env", "*.pyc", "uv.lock", "*.exe"]
exclude_content_dirs = []
exclude_content_files = ["*.log", "*.lock"]
```

All fields in the config can be overridden from the CLI — CLI options always take precedence.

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

Releases are automatic. After CI passes on `main`, Commitizen reads the commits
since the current version's tag. `fix`, `perf`, and `refactor` trigger a patch,
`feat` triggers a minor release, and `BREAKING CHANGE` or `!` triggers a major
release. `uv version --bump` updates `pyproject.toml` and `uv.lock`, and
Commitizen updates `CHANGELOG.md`. CI pushes the release commit and its tag
together, builds the binaries, and publishes them on GitHub.

To choose a release stage, add a `Release-Stage` Git trailer to a Conventional
Commit that reaches `main`. The most recent stage trailer since the last version
tag takes precedence. For example, from `0.5.3` this commit starts `v0.6.0a1`.

```bash
git commit -m 'feat(scan): add a new output format' --trailer 'Release-Stage: alpha'
```

The supported stages are `dev`, `alpha`, `beta`, `rc`, `stable`, and `post`.
The first prerelease uses the major, minor, or patch bump inferred from the
commits, with patch as the default. During a prerelease, pushes without a stage
still run CI and build the binaries. A new stage trailer advances the same
target version, such as `v0.6.0a2` for a second `alpha`, `v0.6.0rc1` for `rc`, or
`v0.6.0` for `stable`. A `chore(release)` commit can carry the trailer even when
it has no feature or fix. GitHub marks `dev`, `alpha`, `beta`, and `rc` as
prereleases. `post` follows a stable release and increments only the `.postN`
suffix.

Use `uv version --short` to print the current version or
`uv version --bump patch --dry-run` to preview a local bump.

## License

MIT

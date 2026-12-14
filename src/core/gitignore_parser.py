from pathlib import Path
from typing import NamedTuple

from pathspec import GitIgnoreSpec
from pathspec.patterns.gitignore import GitIgnorePatternError
from pathspec.patterns.gitignore.spec import GitIgnoreSpecPattern


def load_gitignore(project_root: Path) -> GitIgnoreSpec | None:
    """Compile the scan root's .gitignore for matching relative paths."""
    path = project_root / ".gitignore"
    if path.is_symlink() or not path.is_file():
        return None

    patterns = []
    try:
        with path.open(encoding="utf-8", errors="surrogateescape") as stream:
            for line in stream:
                try:
                    pattern = GitIgnoreSpecPattern(line)
                except GitIgnorePatternError:
                    continue
                if pattern.include is not None:
                    patterns.append(pattern)
    except OSError:
        return None

    return GitIgnoreSpec(patterns) if patterns else None


class GitignorePatterns(NamedTuple):
    dirs: list[str]
    files: list[str]


class GitignoreParser:
    """Read .treesnakeignore as the existing TreeSnake name filters.

    Treesnake's RuleSet only matches a bare item name at a single
    directory level (no path awareness — see core/rule.py), so this
    parser only supports the subset of gitignore syntax that maps onto
    that model without silently changing its meaning:

    - comments ("# ...") and blank lines are skipped
    - a trailing "/" marks a directory-only pattern -> exclude_dirs only
    - a pattern with no trailing "/" matches both files and directories
      (as in real gitignore semantics) -> added to both exclude_dirs and
      exclude_files
    - a leading "/" (root-anchoring) is stripped; treesnake has no notion
      of "anchored to project root" since every directory level is
      checked independently with the same rules

    Lines that can't be represented faithfully by a flat name pattern are
    skipped rather than guessed at, since a wrong guess would silently
    exclude (or fail to exclude) the wrong things:

    - negation ("!pattern") — there is no "un-ignore" in RuleSet
    - any pattern with an internal "/" (e.g. "build/temp") — this
      describes a path relationship, not a single name
    """

    def parse(self, path: str) -> GitignorePatterns:
        try:
            lines = Path(path).read_text(encoding="utf-8").splitlines()
        except OSError:
            return GitignorePatterns(dirs=[], files=[])

        dirs: list[str] = []
        files: list[str] = []

        for raw_line in lines:
            pattern = self._clean(raw_line)
            if pattern is None:
                continue

            if pattern.endswith("/"):
                dirs.append(pattern[:-1])
            else:
                dirs.append(pattern)
                files.append(pattern)

        return GitignorePatterns(dirs=dirs, files=files)

    def _clean(self, raw_line: str) -> str | None:
        line = raw_line.strip()

        if not line or line.startswith("#"):
            return None
        if line.startswith("!"):
            return None
        line = line.removeprefix("/")
        if not line:
            return None

        bare = line.removesuffix("/")
        if "/" in bare:
            return None

        return line

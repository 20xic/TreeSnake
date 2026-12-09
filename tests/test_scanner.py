import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest

from core.atomic_file import TEMP_PREFIX, TEMP_SUFFIX
from core.scanner import BaseScanner
from models import ScanConfig


@pytest.fixture
def scanner():
    return BaseScanner()


@pytest.fixture
def empty_config():
    return ScanConfig()


class TestBaseScanner:
    def test_scan_empty_dir(self, tmp_path, scanner, empty_config):
        result = scanner.scan(str(tmp_path), empty_config)

        assert result.directory.name == tmp_path.name
        assert result.directory.files == []
        assert result.directory.subdirectories == []

    def test_scan_with_files(self, tmp_path, scanner, empty_config):
        (tmp_path / "file.txt").write_text("content")
        (tmp_path / "file.py").write_text("print()")

        result = scanner.scan(str(tmp_path), empty_config)

        assert len(result.directory.files) == 2
        assert {f.name for f in result.directory.files} == {"file.txt", "file.py"}

    def test_scan_with_subdirectory(self, tmp_path, scanner, empty_config):
        subdir = tmp_path / "subdir"
        subdir.mkdir()
        (subdir / "nested.txt").write_text("nested")

        result = scanner.scan(str(tmp_path), empty_config)

        assert len(result.directory.subdirectories) == 1
        assert result.directory.subdirectories[0].name == "subdir"
        assert result.directory.subdirectories[0].files[0].name == "nested.txt"

    def test_exclude_dirs(self, tmp_path, scanner):
        (tmp_path / ".git").mkdir()
        (tmp_path / "src").mkdir()
        config = ScanConfig(exclude_dirs=[".git"])

        result = scanner.scan(str(tmp_path), config)

        assert not any(d.name == ".git" for d in result.directory.subdirectories)
        assert any(d.name == "src" for d in result.directory.subdirectories)

    def test_exclude_files(self, tmp_path, scanner):
        (tmp_path / "main.py").write_text("code")
        (tmp_path / "data.pyc").write_bytes(b"\xff")
        config = ScanConfig(exclude_files=["*.pyc"])

        result = scanner.scan(str(tmp_path), config)

        assert not any(f.name == "data.pyc" for f in result.directory.files)
        assert any(f.name == "main.py" for f in result.directory.files)

    def test_exclude_content_dirs(self, tmp_path, scanner):
        dist = tmp_path / "dist"
        dist.mkdir()
        (dist / "bundle.js").write_text("js")
        config = ScanConfig(exclude_content_dirs=["dist"])

        result = scanner.scan(str(tmp_path), config)

        dist_dir = next(d for d in result.directory.subdirectories if d.name == "dist")
        assert dist_dir.files == []
        assert dist_dir.subdirectories == []

    def test_exclude_content_files(self, tmp_path, scanner):
        (tmp_path / "app.log").write_text("logs")
        config = ScanConfig(exclude_content_files=["*.log"])

        result = scanner.scan(str(tmp_path), config)

        log_file = next(f for f in result.directory.files if f.name == "app.log")
        assert log_file.content == ""

    def test_permission_error(self, tmp_path, scanner, empty_config):
        locked = tmp_path / "locked"
        locked.mkdir()
        locked.chmod(0o000)

        result = scanner.scan(str(tmp_path), empty_config)

        locked_dir = next(
            d for d in result.directory.subdirectories if d.name == "locked"
        )
        assert locked_dir.files == []
        locked.chmod(0o755)

    def test_max_depth_zero_hides_subdirectory_contents(self, tmp_path, scanner):
        sub = tmp_path / "sub"
        sub.mkdir()
        (sub / "nested.txt").write_text("nested")
        (tmp_path / "root.txt").write_text("root")
        config = ScanConfig(max_depth=0)

        result = scanner.scan(str(tmp_path), config)

        assert any(f.name == "root.txt" for f in result.directory.files)
        sub_dir = next(d for d in result.directory.subdirectories if d.name == "sub")
        assert sub_dir.files == []
        assert sub_dir.subdirectories == []

    def test_max_depth_allows_recursion_up_to_limit(self, tmp_path, scanner):
        level1 = tmp_path / "level1"
        level2 = level1 / "level2"
        level2.mkdir(parents=True)
        (level1 / "a.txt").write_text("a")
        (level2 / "b.txt").write_text("b")
        config = ScanConfig(max_depth=1)

        result = scanner.scan(str(tmp_path), config)

        level1_dir = result.directory.subdirectories[0]
        assert any(f.name == "a.txt" for f in level1_dir.files)
        level2_dir = level1_dir.subdirectories[0]
        assert level2_dir.files == []
        assert level2_dir.subdirectories == []

    def test_max_file_size_replaces_content_with_placeholder(self, tmp_path, scanner):
        big = tmp_path / "big.bin"
        big.write_bytes(b"0" * 100)
        config = ScanConfig(max_file_size=10)

        result = scanner.scan(str(tmp_path), config)

        big_file = next(f for f in result.directory.files if f.name == "big.bin")
        assert big_file.content == "[File too large: 100 bytes]"
        assert big_file.size == 100

    def test_max_file_size_keeps_content_under_limit(self, tmp_path, scanner):
        small = tmp_path / "small.txt"
        small.write_text("hi")
        config = ScanConfig(max_file_size=10)

        result = scanner.scan(str(tmp_path), config)

        small_file = next(f for f in result.directory.files if f.name == "small.txt")
        assert small_file.content == "hi"

    def test_exclude_content_files_wins_over_max_file_size(self, tmp_path, scanner):
        big = tmp_path / "big.log"
        big.write_bytes(b"0" * 100)
        config = ScanConfig(max_file_size=10, exclude_content_files=["*.log"])

        result = scanner.scan(str(tmp_path), config)

        big_file = next(f for f in result.directory.files if f.name == "big.log")
        assert big_file.content == ""

    def test_include_files_keeps_only_matched(self, tmp_path, scanner):
        (tmp_path / "main.py").write_text("code")
        (tmp_path / "README.md").write_text("docs")
        config = ScanConfig(include_files=["*.py"])

        result = scanner.scan(str(tmp_path), config)

        assert {f.name for f in result.directory.files} == {"main.py"}

    def test_include_dirs_keeps_only_matched(self, tmp_path, scanner):
        (tmp_path / "src").mkdir()
        (tmp_path / "assets").mkdir()
        config = ScanConfig(include_dirs=["src"])

        result = scanner.scan(str(tmp_path), config)

        assert {d.name for d in result.directory.subdirectories} == {"src"}

    def test_empty_include_lists_keep_everything(self, tmp_path, scanner, empty_config):
        (tmp_path / "main.py").write_text("code")
        (tmp_path / "sub").mkdir()

        result = scanner.scan(str(tmp_path), empty_config)

        assert len(result.directory.files) == 1
        assert len(result.directory.subdirectories) == 1

    def test_safety_exclusions_apply_even_with_wildcard_includes(
        self, tmp_path, scanner
    ):
        for directory in (".git", ".ssh", "src"):
            (tmp_path / directory).mkdir()
        for name in (
            ".env",
            ".ENV.local",
            ".env.treesnake",
            "id_ed25519",
            "private.PEM",
            f"{TEMP_PREFIX}fixture{TEMP_SUFFIX}",
            ".env.example",
            "id_ed25519.pub",
        ):
            (tmp_path / name).write_text("fixture", encoding="utf-8")
        (tmp_path / "src" / ".git").write_text("gitdir: fixture", encoding="utf-8")
        (tmp_path / "src" / "main.py").write_text("print(1)", encoding="utf-8")
        config = ScanConfig(include_dirs=["*"], include_files=["*"])

        result = scanner.scan(str(tmp_path), config)

        assert {file.name for file in result.directory.files} == {
            ".env.example",
            "id_ed25519.pub",
        }
        assert [directory.name for directory in result.directory.subdirectories] == [
            "src"
        ]
        assert [file.name for file in result.directory.subdirectories[0].files] == [
            "main.py"
        ]

    def test_scan_skips_symlink_files_and_directories(
        self, tmp_path, scanner, empty_config
    ):
        project = tmp_path / "project"
        project.mkdir()
        outside = tmp_path / "outside"
        outside.mkdir()
        ordinary = outside / "other.txt"
        ordinary.write_text("fixture", encoding="utf-8")
        (project / "main.py").write_text("print(1)", encoding="utf-8")
        try:
            (project / "linked.txt").symlink_to(ordinary)
            (project / "linked-dir").symlink_to(outside, target_is_directory=True)
        except OSError:
            pytest.skip("This environment does not allow creating symbolic links")

        result = scanner.scan(str(project), empty_config)

        assert [file.name for file in result.directory.files] == ["main.py"]
        assert result.directory.subdirectories == []

    @pytest.mark.skipif(sys.platform != "win32", reason="Windows directory junctions")
    def test_scan_skips_windows_junctions(self, tmp_path, scanner, empty_config):
        project = tmp_path / "project"
        project.mkdir()
        ordinary = tmp_path / "ordinary"
        ordinary.mkdir()
        junction = project / "junction"
        result = subprocess.run(
            ["cmd.exe", "/c", "mklink", "/J", str(junction), str(ordinary)],
            capture_output=True,
            check=False,
        )
        if result.returncode:
            pytest.skip("This environment does not allow creating junctions")

        scanned = scanner.scan(str(project), empty_config)

        assert scanned.directory.subdirectories == []


class TestScanResult:
    def test_elapsed_is_positive(self, tmp_path, scanner, empty_config):
        result = scanner.scan(str(tmp_path), empty_config)

        assert result.elapsed > 0

    def test_file_count(self, tmp_path, scanner, empty_config):
        (tmp_path / "a.txt").write_text("a")
        (tmp_path / "b.txt").write_text("b")

        result = scanner.scan(str(tmp_path), empty_config)

        assert result.file_count == 2

    def test_dir_count(self, tmp_path, scanner, empty_config):
        (tmp_path / "sub1").mkdir()
        (tmp_path / "sub2").mkdir()

        result = scanner.scan(str(tmp_path), empty_config)

        assert result.dir_count == 2

    def test_nested_counts(self, tmp_path, scanner, empty_config):
        sub = tmp_path / "sub"
        sub.mkdir()
        (sub / "nested.txt").write_text("x")
        (tmp_path / "root.txt").write_text("y")

        result = scanner.scan(str(tmp_path), empty_config)

        assert result.file_count == 2
        assert result.dir_count == 1

    def test_entries_sorted_by_name(self, tmp_path, scanner, empty_config):
        for name in ("zeta.txt", "alpha.txt", "Beta.txt"):
            (tmp_path / name).write_text("x")
        for name in ("zdir", "adir", "Mdir"):
            (tmp_path / name).mkdir()

        result = scanner.scan(str(tmp_path), empty_config)

        # bytewise order (как git и ls в C-локали): заглавные раньше строчных
        assert [f.name for f in result.directory.files] == [
            "Beta.txt",
            "alpha.txt",
            "zeta.txt",
        ]
        assert [d.name for d in result.directory.subdirectories] == [
            "Mdir",
            "adir",
            "zdir",
        ]


class TestParallelReading:
    @staticmethod
    def _make_tree(tmp_path, n=40):
        for i in range(n):
            sub = tmp_path / f"d{i % 5}"
            sub.mkdir(exist_ok=True)
            (sub / f"f{i:02}.txt").write_text(f"content {i}", encoding="utf-8")

    @staticmethod
    def _flatten(directory):
        out = [(f.name, f.content) for f in directory.files]
        for sub in directory.subdirectories:
            out.extend(TestParallelReading._flatten(sub))
        return out

    def test_parallel_matches_sequential(self, tmp_path, empty_config):
        self._make_tree(tmp_path)

        sequential = BaseScanner(workers=1).scan(str(tmp_path), empty_config)
        parallel = BaseScanner(workers=8).scan(str(tmp_path), empty_config)

        assert self._flatten(parallel.directory) == self._flatten(sequential.directory)
        assert parallel.file_count == 40

    def test_every_pending_file_gets_its_own_content(self, tmp_path, empty_config):
        self._make_tree(tmp_path)

        result = BaseScanner(workers=8).scan(str(tmp_path), empty_config)

        for name, content in self._flatten(result.directory):
            assert content == f"content {int(name[1:3])}"

    def test_excluded_content_is_not_read(self, tmp_path):
        self._make_tree(tmp_path, n=5)
        reads = []

        class SpyReader:
            def read(self, path, size=None):
                reads.append(path)
                from core.file_reader import FileReader

                return FileReader().read(path, size)

        config = ScanConfig(exclude_content_files=["f0*"])
        BaseScanner(file_reader=SpyReader(), workers=4).scan(str(tmp_path), config)

        assert reads == []

    def test_scanner_is_reusable(self, tmp_path, empty_config):
        self._make_tree(tmp_path, n=6)
        scanner = BaseScanner(workers=4)

        first = scanner.scan(str(tmp_path), empty_config)
        second = scanner.scan(str(tmp_path), empty_config)

        assert self._flatten(first.directory) == self._flatten(second.directory)

    def test_concurrent_scans_keep_their_own_pending_files(
        self, tmp_path, empty_config, monkeypatch
    ):
        first_dir = tmp_path / "first"
        nested_dir = first_dir / "nested"
        nested_dir.mkdir(parents=True)
        (first_dir / "a.txt").write_text("first root", encoding="utf-8")
        (nested_dir / "b.txt").write_text("first nested", encoding="utf-8")
        second_dir = tmp_path / "second"
        second_dir.mkdir()
        (second_dir / "z.txt").write_text("second last", encoding="utf-8")
        (second_dir / "a.txt").write_text("second first", encoding="utf-8")

        scanner = BaseScanner(workers=2)
        first_waiting = Event()
        resume_first = Event()
        scan_recursive = scanner._scan_recursive

        def pause_nested_scan(path, *args):
            if path == str(nested_dir):
                # The root file is queued before the sorted walk reaches this directory.
                first_waiting.set()
                if not resume_first.wait(timeout=10):
                    raise TimeoutError("The first scan was not resumed")
            return scan_recursive(path, *args)

        monkeypatch.setattr(scanner, "_scan_recursive", pause_nested_scan)
        with ThreadPoolExecutor(max_workers=2) as pool:
            first_future = pool.submit(scanner.scan, str(first_dir), empty_config)
            try:
                assert first_waiting.wait(timeout=10)
                second_future = pool.submit(scanner.scan, str(second_dir), empty_config)
                second = second_future.result(timeout=10)
            finally:
                resume_first.set()
            first = first_future.result(timeout=10)

        assert self._flatten(first.directory) == [
            ("a.txt", "first root"),
            ("b.txt", "first nested"),
        ]
        assert self._flatten(second.directory) == [
            ("a.txt", "second first"),
            ("z.txt", "second last"),
        ]

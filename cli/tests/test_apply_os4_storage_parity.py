import hashlib
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".github" / "scripts" / "apply-os4-storage-parity.sh"
PATCH_DIR = ROOT / ".github" / "patches" / "os4-storage-parity"
BUILD_YML = ROOT / ".github" / "workflows" / "build.yml"


def run_script(repo_dir: Path, custom_options: str = "", expected_base: str | None = None):
    env = os.environ.copy()
    env["CUSTOM_KERNEL_OPTIONS"] = custom_options
    if expected_base is not None:
        env["OS4_STORAGE_EXPECTED_BASE"] = expected_base
    return subprocess.run(
        ["bash", str(SCRIPT), str(repo_dir)],
        env=env,
        capture_output=True,
        text=True,
    )


def init_dummy_repo(tmp: Path) -> str:
    subprocess.run(["git", "init", "-q", str(tmp)], check=True)
    subprocess.run(["git", "-C", str(tmp), "config", "user.email", "test@example.com"], check=True)
    subprocess.run(["git", "-C", str(tmp), "config", "user.name", "Test"], check=True)
    (tmp / "README").write_text("dummy\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(tmp), "add", "README"], check=True)
    subprocess.run(["git", "-C", str(tmp), "commit", "-q", "-m", "init"], check=True)
    return subprocess.check_output(["git", "-C", str(tmp), "rev-parse", "HEAD"], text=True).strip()


class ApplyOs4StorageParityTest(unittest.TestCase):
    def test_noop_when_no_option_selected(self):
        with tempfile.TemporaryDirectory() as d:
            res = run_script(Path(d), "CONFIG_FOO=y\n# CONFIG_F2FS_VIP_FILE is not set\n")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("No OS4 storage parity option selected", res.stdout)

    def test_last_assignment_wins_disables_selection(self):
        with tempfile.TemporaryDirectory() as d:
            opts = "CONFIG_F2FS_VIP_FILE=y\n# CONFIG_F2FS_VIP_FILE is not set\n"
            res = run_script(Path(d), opts)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertIn("No OS4 storage parity option selected", res.stdout)

    def test_rejects_forbidden_f2fs_layout_options(self):
        with tempfile.TemporaryDirectory() as d:
            for forbidden in ("CONFIG_F2FS_CHECK_FS=y", "CONFIG_F2FS_FAULT_INJECTION=y"):
                res = run_script(Path(d), f"CONFIG_F2FS_FS_HYBRID_UFS=y\n{forbidden}\n")
                self.assertNotEqual(res.returncode, 0)
                self.assertIn("f2fs_mount_info", res.stderr)

    def test_rejects_mismatched_base_head(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            head = init_dummy_repo(repo)
            res = run_script(
                repo,
                "CONFIG_F2FS_VIP_FILE=y\n",
                expected_base="339c7c85511e9c6df8d67e7e06ff111a246a40b8",
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn(head, res.stderr)
            self.assertIn("339c7c85511e9c6df8d67e7e06ff111a246a40b8", res.stderr)

    def test_rejects_non_6_6_kernel_tree_without_expected_base(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            init_dummy_repo(repo)
            (repo / "Makefile").write_text("VERSION = 6\nPATCHLEVEL = 1\nSUBLEVEL = 118\n", encoding="utf-8")
            res = run_script(repo, "CONFIG_F2FS_VIP_FILE=y\n")
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("Linux 6.6", res.stderr)

    def test_accepts_shallow_6_6_tree_from_external_cwd(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            init_dummy_repo(repo)
            (repo / "Makefile").write_text("VERSION = 6\nPATCHLEVEL = 6\nSUBLEVEL = 118\n", encoding="utf-8")
            # Passes Makefile check and copies repo/.git/index cleanly even when cwd != repo,
            # failing later at strict git apply on missing kernel files.
            res = run_script(repo, "CONFIG_F2FS_VIP_FILE=y\n")
            self.assertNotEqual(res.returncode, 0)
            self.assertNotIn("Linux 6.6", res.stderr)
            self.assertNotIn("cp:", res.stderr)
            self.assertIn("fs/f2fs/Kconfig", res.stderr)

    def test_accepts_descendant_commit_after_feature_modules(self):
        with tempfile.TemporaryDirectory() as d:
            repo = Path(d)
            base = init_dummy_repo(repo)
            (repo / "extra.txt").write_text("feature module commit\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "extra.txt"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "ABK module"], check=True)
            # Passes ancestor check and fails later at git apply (missing kernel files), not HEAD check.
            res = run_script(repo, "CONFIG_F2FS_VIP_FILE=y\n", expected_base=base)
            self.assertNotEqual(res.returncode, 0)
            self.assertNotIn("descend from", res.stderr)

    def test_script_patch_list_and_hashes_match_archive(self):
        text = SCRIPT.read_text(encoding="utf-8")
        self.assertNotIn("0001-erofs-lz4-oem-parity.patch", text)
        self.assertNotIn("0007-test-only-hybrid-bypass.patch", text)

        expected_order = [
            "0002-f2fs-vip-oem.patch",
            "0003-scsi-bounded-batch-unmap.patch",
            "0004-f2fs-oem-layout-hybrid-contract.patch",
            "0005-f2fs-vip-reload-fix.patch",
            "0006-f2fs-hybrid-geometry-fix.patch",
            "0008-f2fs-hybrid-allocator-gc.patch",
            "0009-sd-dm-hybrid-query.patch",
        ]
        found_patches = re.findall(r'"\$patch_dir/([^"]+\.patch)"', text)
        self.assertEqual(found_patches, expected_order)

        found_hashes = re.findall(r'"([0-9a-f]{64})"', text)
        self.assertEqual(len(found_hashes), len(expected_order))
        for name, expected_sha in zip(expected_order, found_hashes):
            actual_sha = hashlib.sha256((PATCH_DIR / name).read_bytes()).hexdigest()
            self.assertEqual(actual_sha, expected_sha, f"SHA256 mismatch for {name}")

    def test_build_workflow_wires_os4_storage_parity_before_custom_options(self):
        text = BUILD_YML.read_text(encoding="utf-8")
        erofs_idx = text.find("patch-erofs-lz4-margin.py")
        os4_idx = text.find("apply-os4-storage-parity.sh")
        custom_idx = text.find("- name: 应用自定义内核选项")
        self.assertGreater(erofs_idx, 0)
        self.assertGreater(os4_idx, erofs_idx)
        self.assertGreater(custom_idx, os4_idx)


if __name__ == "__main__":
    unittest.main()

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".github" / "scripts" / "prepare-nyasu-build.py"
PROVIDER_DIR = ROOT / "root-providers" / "sukisu-builtin"
LOCAL_ARCHIVE = Path("/home/OceanSlat/Downloads/SukiSU-builtin.zip")


def load_module():
    spec = importlib.util.spec_from_file_location("prepare_nyasu_build", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


class SukiSuBuiltinProviderTest(unittest.TestCase):
    def setUp(self):
        self.mod = load_module()

    def test_provider_registered_in_catalog(self):
        self.assertIn("SukiSU-Builtin", self.mod.PROVIDERS)
        self.assertEqual(self.mod.PROVIDERS["SukiSU-Builtin"], "sukisu-builtin")
        self.assertIn("SukiSU-Builtin", self.mod.ROOT_SOLUTIONS)

    def test_missing_archive_env_fails_cleanly(self):
        with tempfile.TemporaryDirectory() as d:
            old_env = {k: os.environ.pop(k, None) for k in (
                "ABK_SUKISU_BUILTIN_ARCHIVE",
                "ABK_SUKISU_BUILTIN_ARCHIVE_URL",
                "ABK_SUKISU_BUILTIN_TOKEN",
            )}
            try:
                with self.assertRaises(self.mod.BuildPreparationError) as ctx:
                    self.mod.checkout_provider("SukiSU-Builtin", Path(d) / "KernelSU")
                self.assertIn("ABK_SUKISU_BUILTIN_ARCHIVE", str(ctx.exception))
            finally:
                for k, v in old_env.items():
                    if v is not None:
                        os.environ[k] = v

    def test_rejects_non_https_url_and_sha_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            bad_zip = tmp / "bad.zip"
            with zipfile.ZipFile(bad_zip, "w") as zf:
                zf.writestr("sukisu/kernel/Kbuild", "obj-y := init.o\n")

            old_env = {k: os.environ.pop(k, None) for k in (
                "ABK_SUKISU_BUILTIN_ARCHIVE",
                "ABK_SUKISU_BUILTIN_ARCHIVE_URL",
            )}
            try:
                os.environ["ABK_SUKISU_BUILTIN_ARCHIVE_URL"] = "http://example.com/a.zip"
                with self.assertRaises(self.mod.BuildPreparationError) as ctx:
                    self.mod.checkout_provider("SukiSU-Builtin", tmp / "ksu1")
                self.assertIn("HTTPS", str(ctx.exception))

                os.environ.pop("ABK_SUKISU_BUILTIN_ARCHIVE_URL", None)
                os.environ["ABK_SUKISU_BUILTIN_ARCHIVE"] = str(bad_zip)
                with self.assertRaises(self.mod.BuildPreparationError) as ctx:
                    self.mod.checkout_provider("SukiSU-Builtin", tmp / "ksu2")
                self.assertIn("SHA-256", str(ctx.exception))
            finally:
                for k, v in old_env.items():
                    os.environ.pop(k, None)
                    if v is not None:
                        os.environ[k] = v

    def test_rejects_zip_traversal_and_symlinks(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            trav_zip = tmp / "trav.zip"
            with zipfile.ZipFile(trav_zip, "w") as zf:
                zf.writestr("sukisu/../../evil.txt", "nope")
            with self.assertRaises(self.mod.BuildPreparationError):
                self.mod._extract_provider_archive(trav_zip, tmp / "out1", "sukisu")

            sym_zip = tmp / "sym.zip"
            with zipfile.ZipFile(sym_zip, "w") as zf:
                info = zipfile.ZipInfo("sukisu/link")
                info.external_attr = (0o120777 << 16)
                zf.writestr(info, "/etc/passwd")
            with self.assertRaises(self.mod.BuildPreparationError):
                self.mod._extract_provider_archive(sym_zip, tmp / "out2", "sukisu")

    def test_synthetic_archive_checkout_and_git_init(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            arc = tmp / "synth.zip"
            with zipfile.ZipFile(arc, "w") as zf:
                zf.writestr("sukisu/kernel/Kbuild", "obj-$(CONFIG_KSU) := kernelsu.o\n")
                zf.writestr("sukisu/kernel/Kconfig", "config KSU\n\tbool\n")
            sha = hashlib.sha256(arc.read_bytes()).hexdigest()
            props = {
                "rootArchiveSha256": sha,
                "rootArchiveStripPrefix": "sukisu",
                "rootArchiveEnv": "TEST_ABK_ARC",
            }
            os.environ["TEST_ABK_ARC"] = str(arc)
            try:
                dest = tmp / "KernelSU"
                self.mod._checkout_archive_provider("Synth", props, dest)
                self.assertTrue((dest / "kernel" / "Kbuild").is_file())
                self.assertTrue((dest / ".git").is_dir())
                head = subprocess.check_output(["git", "-C", str(dest), "rev-parse", "HEAD"], text=True).strip()
                self.assertEqual(len(head), 40)
            finally:
                os.environ.pop("TEST_ABK_ARC", None)

    @unittest.skipUnless(LOCAL_ARCHIVE.is_file(), "local SukiSU-builtin.zip not present")
    def test_real_local_archive_checkout_and_patchpack(self):
        with tempfile.TemporaryDirectory() as d:
            dest = Path(d) / "KernelSU"
            old = os.environ.get("ABK_SUKISU_BUILTIN_ARCHIVE")
            os.environ["ABK_SUKISU_BUILTIN_ARCHIVE"] = str(LOCAL_ARCHIVE)
            try:
                pack, _ = self.mod.checkout_provider("SukiSU-Builtin", dest)
                self.assertEqual(pack, PROVIDER_DIR)
                self.assertTrue((dest / "kernel" / "Kbuild").is_file())
                ksud_c = (dest / "kernel" / "runtime" / "ksud_integration.c").read_text(encoding="utf-8")
                self.assertIn('"/metadata/vold/ksu/modules.rc"', ksud_c)
                self.assertIn("ksu_handle_vfs_fstat", ksud_c)

                # Verify patchpack.json applies cleanly to version.mk
                pp = json.loads((PROVIDER_DIR / "patchpack.json").read_text(encoding="utf-8"))
                for step in pp["steps"]:
                    rel = step["path"].removeprefix("KernelSU/")
                    target = dest / rel
                    text = target.read_text(encoding="utf-8")
                    self.assertIn(step["old"], text, f"anchor not found in {rel}")
                    patched = text.replace(step["old"], step["new"], 1)
                    self.assertIn("KSU_VERSION     := 35000", patched)
                    self.assertIn("VERSION_TAG     := 3.0.0", patched)
            finally:
                if old is None:
                    os.environ.pop("ABK_SUKISU_BUILTIN_ARCHIVE", None)
                else:
                    os.environ["ABK_SUKISU_BUILTIN_ARCHIVE"] = old

    def test_overlay_files_match_generated_index(self):
        for ver in (3, 4):
            path = ROOT / f"overlay-v{ver}.yaml"
            text = path.read_text(encoding="utf-8")
            self.assertIn("abk_root_sukisu_builtin", text)
            self.assertIn('"values": ["SukiSU-Builtin"]', text)


if __name__ == "__main__":
    unittest.main()

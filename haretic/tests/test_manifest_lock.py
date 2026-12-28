import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import manifest_lock as lock


class ManifestTest(unittest.TestCase):
    def setUp(self):
        self.sources = json.loads((lock.HERE / "sources.json").read_text())
        self.sha = "a" * 40

    def test_pins(self):
        projects = lock.read_lock()
        lock.verify_pins(projects, self.sources)
        self.assertIn("external/linux-firmware-mainline", projects)
        self.assertIn("kernel/configs", projects)

    def test_restore_inherited_revisions_without_duplicate_or_firmware_projects(self):
        projects = lock.read_lock()
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "pins.xml"
            lock.overlay(file, projects, self.sources)
            with self.assertRaises(FileExistsError):
                lock.overlay(file, projects, self.sources)
            entries = ET.parse(file).getroot()
            expected = projects.keys() - self.sources["projects"].keys() - self.sources["excluded"].keys()
            self.assertEqual(len(entries), len(expected))
            self.assertEqual({entry.get("path") for entry in entries}, expected)
            for entry in entries:
                self.assertEqual(entry.tag, "extend-project")
                name, revision, branch = projects[entry.attrib["path"]]
                self.assertEqual((entry.attrib["name"], entry.attrib["revision"]), (name, revision))
                self.assertEqual(entry.get("upstream"), None if branch == "-" else "refs/heads/" + branch)

    def test_aliases(self):
        for path, name in lock.ALIASES.items():
            pin = self.sources["projects"][path]
            root = ET.Element("manifest")
            project = ET.SubElement(root, "project", path=path, name=name, revision=pin["revision"])
            self.assertEqual(lock.resolve(root, self.sources)[path][0], pin["repository"])
            project.set("revision", self.sha)
            self.assertEqual(lock.resolve(root, self.sources)[path][0], name)

    def test_invalid(self):
        root = ET.Element("manifest")
        project = ET.SubElement(root, "project", name="kernel/configs", revision=self.sha)
        self.assertIn("kernel/configs", lock.resolve(root, self.sources))
        for path in ("../bad", "/bad", "a//b", "a/../b", "a\tb", ""):
            project.set("path", path)
            with self.assertRaises(ValueError):
                lock.resolve(root, self.sources)
        project.set("path", "kernel/configs")
        root.append(project)
        with self.assertRaises(ValueError):
            lock.resolve(root, self.sources)

    def test_candidate_and_drift(self):
        old = {"kernel/configs": ("kernel/configs", self.sha, "-")}
        new = {"kernel/configs": ("kernel/configs", "b" * 40, "-")}
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "candidate"
            lock.write_lock(target, old)
            with self.assertRaises(FileExistsError):
                lock.write_lock(target, new)
            self.assertEqual(lock.read_lock(target), old)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            self.assertEqual(lock.compare(old, old), 0)
            self.assertEqual(lock.compare(old, new), 1)
        self.assertIn("changed [kernel] kernel/configs", output.getvalue())

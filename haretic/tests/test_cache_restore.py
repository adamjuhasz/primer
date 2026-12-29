"""Offline checks for archive manifests and object-bound download URLs."""
import hashlib
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.parse import SplitResult

from haretic.linux.cache_restore import INDEX, parse_manifest, receive, ticket, validate_url


DIGEST = "a" * 64
BUCKET = "primer-build-" + "b" * 18
PIN = "c" * 64
NAME = "workspace.zst.part-0000"
HOST = f"{BUCKET}.sfo3.digitaloceanspaces.com"
PATH = f"/cache/{PIN}/{NAME}"
QUERY = f"X-Amz-Signature={DIGEST}&X-Amz-Expires=1800"
URL = f"https://{HOST}{PATH}?{QUERY}"


def line(name):
    return f"{DIGEST}  {name}\n".encode()


def parse(data):
    return parse_manifest(data, hashlib.sha256(data).hexdigest())


class ManifestTest(unittest.TestCase):
    def test_valid_names_and_entry_limit(self):
        names = ["RESTORE.txt", NAME, "Package_v2-3.xml"]
        names.extend(f"chunk-{i}" for i in range(253))
        data = b"".join(map(line, names))
        self.assertEqual(parse(data), dict.fromkeys(names, DIGEST))
        with self.assertRaises(ValueError):
            parse(data + line("overflow"))

    def test_pin_binds_exact_manifest_bytes(self):
        data = line(NAME)
        pin = hashlib.sha256(data).hexdigest()
        with self.assertRaises(ValueError):
            parse_manifest(data + line("another"), pin)

    def test_invalid_manifests_even_with_correct_pin(self):
        for data in (b"", b"\n", line(NAME) * 2, line(NAME) + b"\n",
                     line(NAME).replace(b"  ", b" "), line(NAME).replace(b"  ", b"   "),
                     line(NAME)[1:], line(NAME).upper(), line(NAME).replace(b"a", b"g", 1),
                     line(NAME) + b"\xff"):
            with self.subTest(data=data), self.assertRaises(ValueError):
                parse(data)

    def test_unsafe_or_reserved_names(self):
        for name in ("", ".", "..", "../part", "/part", "sub/part", r"sub\part",
                     "part 1", "part\t1", "part\x00", "é", "SHA256SUMS"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                parse(line(name))


class UrlTest(unittest.TestCase):
    def test_exact_object(self):
        self.assertEqual(validate_url(URL, BUCKET, PIN, NAME),
                         SplitResult("https", HOST, PATH, QUERY, ""))

    def test_wrong_origin(self):
        for origin in (f"http://{HOST}", f"https://user@{HOST}", f"https://{HOST}:443",
                       f"https://{HOST}.example", f"https://{HOST}@example.invalid",
                       f"https://{BUCKET}.nyc3.digitaloceanspaces.com",
                       "https://other.sfo3.digitaloceanspaces.com", "//" + HOST):
            with self.subTest(origin=origin), self.assertRaises(ValueError):
                validate_url(f"{origin}{PATH}?{QUERY}", BUCKET, PIN, NAME)

    def test_wrong_object_or_unsafe_suffix(self):
        for url in (URL.replace(PIN, DIGEST), URL.replace(NAME, "different"),
                    URL.replace("/cache/", "/redirect/"), URL.replace(NAME, "../" + NAME),
                    URL.replace(NAME, "%2e%2e/" + NAME), URL.split("?")[0],
                    URL.split("?")[0] + "?", URL + "#fragment"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_url(url, BUCKET, PIN, NAME)


class ReceiveTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.part = b"test"
        digest = hashlib.sha256(self.part).hexdigest()
        self.manifest = f"{digest}  {NAME}\n".encode()
        self.pin = hashlib.sha256(self.manifest).hexdigest()
        self.payload = {
            "bucket": BUCKET,
            "manifest": self.manifest.decode(),
            "links": {name: f"https://{HOST}/cache/{self.pin}/{name}?{QUERY}"
                      for name in (INDEX, NAME)},
        }
        connection = patch("haretic.linux.cache_restore.http.client.HTTPSConnection")
        self.addCleanup(connection.stop)
        self.connect = connection.start()
        self.response = self.connect.return_value.getresponse.return_value
        self.response.status = 200

    def restore(self):
        return receive(self.payload, self.pin, self.root, workers=1)

    def test_ticket_without_local_manifest_requires_independent_pin(self):
        client = Mock()
        body = io.BytesIO(self.manifest)
        client.get_object.return_value = {"Body": body}
        client.generate_presigned_url.side_effect = [self.payload["links"][name] for name in (NAME, INDEX)]
        self.assertEqual(ticket(client, BUCKET, None, self.pin), self.payload)
        client.get_object.assert_called_once_with(Bucket=BUCKET, Key=f"cache/{self.pin}/{INDEX}")
        self.assertTrue(body.closed)
        client.generate_presigned_url.reset_mock()
        client.get_object.return_value = {"Body": io.BytesIO(line(NAME))}
        with self.assertRaisesRegex(ValueError, "Unrecognized manifest"):
            ticket(client, BUCKET, None, self.pin)
        client.generate_presigned_url.assert_not_called()

    def test_reject_shared_destination_before_fetch(self):
        self.root.chmod(0o750)
        with self.assertRaisesRegex(ValueError, "private directory"):
            self.restore()
        self.connect.assert_not_called()

    def test_resume_only_downloads_missing_part(self):
        index = self.root / INDEX
        index.write_bytes(self.manifest)
        self.response.getheader.return_value = str(len(self.part))
        self.response.read.side_effect = [self.part, b""]
        self.assertEqual(self.restore(), len(self.manifest) + len(self.part))
        self.assertEqual((self.root / NAME).read_bytes(), self.part)
        self.connect.return_value.request.assert_called_once_with(
            "GET", f"/cache/{self.pin}/{NAME}?{QUERY}")
        self.restore()
        self.connect.assert_called_once()
        self.assertEqual(index.read_bytes(), self.manifest)

    def test_corrupt_part_is_never_published_or_overwritten(self):
        (self.root / INDEX).write_bytes(self.manifest)
        self.response.getheader.return_value = str(len(self.part))
        self.response.read.side_effect = [b"fail", b""]
        with self.assertRaises(ValueError):
            self.restore()
        self.assertEqual(list(self.root.iterdir()), [self.root / INDEX])
        path = self.root / NAME
        path.write_bytes(b"old")
        with self.assertRaises(ValueError):
            self.restore()
        self.assertEqual(path.read_bytes(), b"old")
        self.connect.assert_called_once()

    def test_missing_link_rejected_before_download(self):
        del self.payload["links"][NAME]
        with self.assertRaises(ValueError):
            self.restore()
        self.connect.assert_not_called()

    def test_redirect_rejected_before_reading_or_publishing(self):
        self.response.status = 302
        self.response.getheader.return_value = str(len(self.manifest))
        with self.assertRaises(ValueError):
            self.restore()
        self.response.read.assert_not_called()
        self.connect.return_value.close.assert_called_once()
        self.assertEqual(list(self.root.iterdir()), [])

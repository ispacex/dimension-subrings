"""Tests of boinc-fetcher against a fake BOINC server (no network).

    python3 -m unittest boinc/fetcher/test_fetcher.py
"""

from __future__ import annotations

import io
import json
import os
import sys
import tarfile
import tempfile
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetcher  # noqa: E402

AUTH = "s3cr3t-authenticator-0123456789"


def make_tar(n: int) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as t:
        for i in range(n):
            data = f"result {i}\n".encode()
            ti = tarfile.TarInfo(f"batch_7__job_c_{i:04d}.0__file_result.txt")
            ti.size = len(data)
            t.addfile(ti, io.BytesIO(data))
    return buf.getvalue()


class Fake:
    batches = []  # list of dicts
    tar = b""
    truncate = False
    requests = []


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        req = urllib.parse.parse_qs(body)["request"][0]
        Fake.requests.append(req)
        assert f"<authenticator>{AUTH}</authenticator>" in req
        out = ["<batches>"]
        for b in Fake.batches:
            out.append("<batch>" + "".join(f"<{k}>{v}</{k}>" for k, v in b.items()) + "</batch>")
        out.append("</batches>")
        self.send_response(200)
        self.end_headers()
        self.wfile.write("".join(out).encode())

    def do_GET(self):
        Fake.requests.append(self.path)
        if self.headers.get("Cookie") != f"auth={AUTH}":
            self.send_response(302)
            self.send_header("Location", "/login_form.php")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Disposition", 'attachment; filename="batch_7.tar"')
        self.send_header("Content-Length", str(len(Fake.tar)))
        self.end_headers()
        self.wfile.write(Fake.tar[: len(Fake.tar) // 2] if Fake.truncate else Fake.tar)


class FakeS3Handler(BaseHTTPRequestHandler):
    """Objects and multipart uploads in memory; checks the SigV4 signature of every request."""
    objects: dict = {}
    uploads: dict = {}
    fail = False
    fail_delete = False
    aborted: list = []

    def log_message(self, *a):
        pass

    def _check(self, body: bytes):
        u = urllib.parse.urlsplit(self.path)
        q = dict(urllib.parse.parse_qsl(u.query, keep_blank_values=True))
        h = {k: self.headers[k] for k in ("x-amz-date", "x-amz-content-sha256") }
        if self.headers.get("Content-Type"):
            h["Content-Type"] = self.headers["Content-Type"]
        assert self.headers["x-amz-content-sha256"] == fetcher.hashlib.sha256(body).hexdigest()
        want = fetcher.sigv4_authorization(self.command, self.headers["Host"], urllib.parse.unquote(u.path), q, h,
                                           self.headers["x-amz-content-sha256"], S3_ID, S3_SECRET, "auto",
                                           self.headers["x-amz-date"])
        assert self.headers["Authorization"] == want, (self.headers["Authorization"], want)
        assert u.path.startswith("/bkt/")
        return urllib.parse.unquote(u.path)[len("/bkt/"):], q

    def _send(self, code, body=b"", headers=None):
        self.send_response(code)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _body(self):
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def do_PUT(self):
        body = self._body()
        key, q = self._check(body)
        if FakeS3Handler.fail:
            return self._send(500, b"<Error><Code>InternalError</Code></Error>")
        if "uploadId" in q:
            FakeS3Handler.uploads[q["uploadId"]][int(q["partNumber"])] = body
            return self._send(200, headers={"ETag": f'"p{q["partNumber"]}"'})
        FakeS3Handler.objects[key] = body
        self._send(200)

    def do_POST(self):
        body = self._body()
        key, q = self._check(body)
        if "uploads" in q:
            uid = f"u{len(FakeS3Handler.uploads)}"
            FakeS3Handler.uploads[uid] = {}
            return self._send(200, f"<InitiateMultipartUploadResult><UploadId>{uid}</UploadId>"
                                   f"</InitiateMultipartUploadResult>".encode())
        parts = FakeS3Handler.uploads.pop(q["uploadId"])
        FakeS3Handler.objects[key] = b"".join(parts[n] for n in sorted(parts))
        self._send(200, b"<CompleteMultipartUploadResult/>")

    def do_HEAD(self):
        key, _ = self._check(b"")
        if key not in FakeS3Handler.objects:
            return self._send(404)
        self.send_response(200)
        self.send_header("Content-Length", str(len(FakeS3Handler.objects[key])))
        self.end_headers()

    def do_DELETE(self):
        key, q = self._check(b"")
        if FakeS3Handler.fail_delete:
            return self._send(403, b"<Error><Code>AccessDenied</Code></Error>")
        if "uploadId" in q:
            FakeS3Handler.uploads.pop(q.get("uploadId"), None)
            FakeS3Handler.aborted.append(key)
        else:
            FakeS3Handler.objects.pop(key, None)
        self._send(204)


S3_ID, S3_SECRET = "AKIDTESTKEY000", "s3-secret-0123456789abcdef"


def batch(state=2, njobs=10, nerr=0, create=1000.0):
    return {"id": 7, "name": "buda_x", "app_name": "buda", "state": state, "njobs": njobs,
            "nerror_jobs": nerr, "fraction_done": 1, "create_time": create, "completion_time": 2000}


class FetcherTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}/"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        (d / "secrets").mkdir(mode=0o700)
        for name, val in (("boinc-authenticator", AUTH), ("telegram-bot-token", "123:tok")):
            p = d / "secrets" / name
            p.write_text(val + "\n")
            p.chmod(0o600)
        (d / "registry.json").write_text(json.dumps({"batches": {"7": {"issue": "MATH-1"}}}))
        self.cfg = fetcher.load_config(Path("/nonexistent"), {})
        self.cfg.update(boinc_url=self.url, results_dir=str(d / "results"), secrets_dir=str(d / "secrets"),
                        registry=str(d / "registry.json"), state_dir=str(d / "state"), min_free_gb=1,
                        heartbeat_hour_utc=25)
        self.cfg["telegram"].update(enabled=True, chat_id=1)
        self.cfg["tracker"]["enabled"] = True
        self.d = d
        Fake.batches, Fake.tar, Fake.truncate, Fake.requests = [batch()], make_tar(10), False, []
        self.sent = []

    def tearDown(self):
        self.tmp.cleanup()

    def run_once(self, now=1_000_000.0, free=100 * fetcher.GB):
        f = fetcher.Fetcher(self.cfg, now=now, free_bytes=lambda p: free)
        f.notifier._telegram = lambda text: self.sent.append(("tg", text))
        f.notifier._tracker = lambda issue, text: self.sent.append(("tr", issue, text))
        rc = f.run()
        return rc, f

    def test_download_verify_once(self):
        rc, f = self.run_once()
        self.assertEqual(rc, 0)
        tar = self.d / "results" / "7" / "batch_7.tar"
        self.assertTrue(tar.exists())
        man = json.loads((self.d / "results" / "7" / "manifest.json").read_text())
        self.assertTrue(man["ok"])
        self.assertEqual(man["files"], 10)
        self.assertEqual(man["jobs_with_output"], 10)
        self.assertEqual([s[0] for s in self.sent], ["tg", "tr"])
        self.assertIn("downloaded", self.sent[0][1])
        self.assertEqual(self.sent[1][1], "MATH-1")
        # second run: not downloaded again
        n_get = sum(1 for r in Fake.requests if r.startswith("/get_output3"))
        self.sent.clear()
        self.run_once(now=1_000_100.0)
        self.assertEqual(sum(1 for r in Fake.requests if r.startswith("/get_output3")), n_get)
        self.assertEqual(self.sent, [])

    def test_status_file(self):
        """MATH-541: status.json lists every batch with its issue and what was done with it."""
        reg = {"batches": {"7": {"issue": "MATH-1", "note": "case 7", "processed": "MATH-1, comment 5"},
                           "3": {"issue": "MATH-2"}}}
        (self.d / "registry.json").write_text(json.dumps(reg))
        other = dict(batch(state=1), id=8, name="buda_y", fraction_done=0.25)
        Fake.batches = [batch(), other]
        self.run_once()
        path = self.d / "results" / "status.json"
        self.assertEqual(path.stat().st_mode & 0o777, 0o644)
        st = json.loads(path.read_text())
        self.assertEqual(st["last_ok_poll"], 1_000_000.0)
        self.assertIsNone(st["poll_failing_since"])
        by = {b["id"]: b for b in st["batches"]}
        self.assertEqual([b["id"] for b in st["batches"]], [8, 7, 3])
        self.assertEqual(by[7]["issue"], "MATH-1")
        self.assertEqual(by[7]["processed"], "MATH-1, comment 5")
        self.assertEqual(by[7]["state"], "complete")
        self.assertTrue(by[7]["downloaded"] and by[7]["local"])
        self.assertEqual(by[7]["files"], 10)
        self.assertFalse(by[8]["registered"])
        self.assertEqual(by[8]["state"], "in_progress")
        self.assertEqual(by[8]["fraction_done"], 0.25)
        self.assertIsNone(by[8]["downloaded"])
        self.assertEqual(by[3]["state"], "not listed")  # registry batch BOINC does not list (retired)
        self.assertNotIn(AUTH, path.read_text())
        # the local copy removed by hand: still downloaded, no longer local
        (self.d / "results" / "7" / "batch_7.tar").unlink()
        self.run_once(now=1_000_100.0)
        st = json.loads(path.read_text())
        b7 = [b for b in st["batches"] if b["id"] == 7][0]
        self.assertTrue(b7["downloaded"])
        self.assertFalse(b7["local"])
        # BOINC unreachable: the last list is shown, with when the polls began to fail
        self.cfg["boinc_url"] = "http://127.0.0.1:9/"
        self.run_once(now=1_000_200.0)
        st = json.loads(path.read_text())
        self.assertEqual(st["poll_failing_since"], 1_000_200.0)
        self.assertEqual(st["last_ok_poll"], 1_000_100.0)
        self.assertEqual([b["id"] for b in st["batches"]], [8, 7, 3])

    def test_archive(self):
        """MATH-541: a batch over, with no copy held and nothing to do, is archived; one BOINC no
        longer lists stays (from state "seen") with what BOINC last said of it."""
        reg = {"batches": {"7": {"issue": "MATH-1"}, "9": {"issue": "MATH-3"}}}
        (self.d / "registry.json").write_text(json.dumps(reg))
        other = dict(batch(), id=8, name="buda_unreg", create_time=500_000, completion_time=600_000)
        aborted = dict(batch(state=3), id=9, name="buda_ab")
        running = dict(batch(state=1), id=10, name="buda_run")
        Fake.batches = [batch(), other, aborted, running]
        self.run_once()
        path = self.d / "results" / "status.json"
        by = {b["id"]: b for b in json.loads(path.read_text())["batches"]}
        self.assertFalse(by[7]["archived"])   # downloaded, the copy is held, not processed
        self.assertFalse(by[8]["watched"])
        self.assertTrue(by[8]["archived"])    # not registered (nor fetched: download_unregistered off), over
        self.assertFalse(fetcher.archived(dict(state="complete", registered=False, watched=True, local=False,
                                               s3=None, gave_up=1.0, last_error="download failed")))
        self.assertTrue(by[9]["archived"])    # aborted
        self.assertFalse(by[10]["archived"])  # running
        # processed and the copy gone: archived; BOINC retires 7 and 8: both stay
        reg["batches"]["7"]["processed"] = "MATH-1, comment 1"
        (self.d / "registry.json").write_text(json.dumps(reg))
        (self.d / "results" / "7" / "batch_7.tar").unlink()
        Fake.batches = [running]
        self.run_once(now=1_000_100.0)
        by = {b["id"]: b for b in json.loads(path.read_text())["batches"]}
        self.assertEqual(sorted(by), [7, 8, 9, 10])
        if by[7]["s3"]:  # the S3 variants: the copy there is held until it expires, so not yet
            self.assertFalse(by[7]["archived"])
            return
        self.assertTrue(by[7]["archived"] and by[7]["downloaded"])
        self.assertEqual(by[8]["state"], "not listed")
        self.assertEqual(by[8]["boinc_state"], "complete")
        self.assertEqual((by[8]["name"], by[8]["create_time"], by[8]["completion_time"]),
                         ("buda_unreg", 500_000, 600_000))
        self.assertTrue(by[8]["archived"])
        self.assertEqual(by[9]["boinc_state"], "aborted")
        self.assertTrue(by[9]["archived"])
        # registered, finished, not processed, no copy (deleted by hand): stays current
        reg["batches"]["7"].pop("processed")
        (self.d / "registry.json").write_text(json.dumps(reg))
        self.run_once(now=1_000_200.0)
        by = {b["id"]: b for b in json.loads(path.read_text())["batches"]}
        self.assertFalse(by[7]["archived"])

    def test_status_before_any_list(self):
        """BOINC down from the first run: registry batches are unknown, not shown as retired."""
        self.cfg["boinc_url"] = "http://127.0.0.1:9/"
        self.run_once()
        st = json.loads((self.d / "results" / "status.json").read_text())
        self.assertEqual([(b["id"], b["state"]) for b in st["batches"]], [(7, "unknown")])

    def test_dry_run_writes_no_status(self):
        f = fetcher.Fetcher(self.cfg, now=1_000_000.0, free_bytes=lambda p: 100 * fetcher.GB, dry_run=True)
        f.run()
        self.assertFalse((self.d / "results" / "status.json").exists())

    def test_low_disk_skips_download(self):
        rc, f = self.run_once(free=fetcher.GB // 2)
        self.assertEqual(rc, 1)
        self.assertFalse((self.d / "results" / "7" / "batch_7.tar").exists())
        texts = [s[-1] for s in self.sent]
        self.assertTrue(any("NOT downloaded: not enough disk" in t and "other storage" in t
                            and "no S3 storage is configured" in t for t in texts))
        self.assertTrue(any(t.startswith("boinc-fetcher") and "low disk" in t for t in texts))
        # MATH-541: the status file shows it as waiting for storage
        st = json.loads((self.d / "results" / "status.json").read_text())
        self.assertEqual(st["batches"][0]["needs_offload"]["bytes"], len(Fake.tar))
        self.assertIsNone(st["batches"][0]["downloaded"])
        # with space again the next run downloads
        self.run_once(now=1_000_100.0)
        self.assertTrue((self.d / "results" / "7" / "batch_7.tar").exists())
        st = json.loads((self.d / "results" / "status.json").read_text())
        self.assertIsNone(st["batches"][0]["needs_offload"])
        self.assertEqual(st["batches"][0]["stored"], "local")

    def test_truncated_download_backoff(self):
        Fake.truncate = True
        rc, f = self.run_once()
        self.assertEqual(rc, 1)
        rec = f.state["batches"]["7"]
        self.assertEqual(rec["attempts"], 1)
        self.assertGreater(rec["next_attempt"], 1_000_000.0)
        self.assertFalse(list((self.d / "results" / "7").glob("*.part")))
        Fake.truncate = False
        n = len(Fake.requests)
        self.run_once(now=1_000_010.0)  # inside backoff: no download attempt
        self.assertFalse(any(r.startswith("/get_output3") for r in Fake.requests[n:]))
        self.run_once(now=1_000_000.0 + 3 * 3600)
        self.assertTrue((self.d / "results" / "7" / "batch_7.tar").exists())

    def test_corrupt_archive(self):
        Fake.tar = b"not a tar at all" * 100
        rc, f = self.run_once()
        self.assertEqual(rc, 1)
        self.assertIn("archive check failed", f.state["batches"]["7"]["last_error"])
        self.assertFalse((self.d / "results" / "7" / "batch_7.tar").exists())

    def test_running_long_and_errors(self):
        Fake.batches = [batch(state=1, njobs=100, nerr=20, create=1.0)]
        rc, f = self.run_once(now=1_000_000.0)
        texts = [s[-1] for s in self.sent if s[0] == "tg"]
        self.assertTrue(any("20 of 100 jobs failed" in t for t in texts))
        self.assertTrue(any("still in_progress" in t for t in texts))
        self.sent.clear()
        self.run_once(now=1_000_600.0)  # no repeat within realert_hours
        self.assertEqual(self.sent, [])

    def test_unregistered_below_min_id_ignored(self):
        Fake.batches = [dict(batch(), id=5)]
        self.cfg["min_batch_id"] = 6
        self.run_once()
        self.assertFalse(any(r.startswith("/get_output3") for r in Fake.requests))

    def test_read_only(self):
        b = fetcher.Boinc(self.url, self.d / "secrets" / "boinc-authenticator", 10)
        for op in ("abort_batch", "retire_batch", "delete_batch"):
            with self.assertRaises(fetcher.BoincError):
                b.rpc(op, batch_id=7)
        src = Path(fetcher.__file__).read_text()
        self.assertEqual(sorted(fetcher.ALLOWED_RPCS), ["query_batch", "query_batches"])
        self.assertNotIn("abort_batch\"", src.replace("\"abort_batch\", \"retire_batch\"", ""))

    def test_secret_not_in_errors(self):
        fetcher.SCRUB.add(AUTH)
        self.assertNotIn(AUTH, fetcher.SCRUB(f"can't parse <authenticator>{AUTH}</authenticator>"))

    def test_bad_secret_mode(self):
        (self.d / "secrets" / "boinc-authenticator").chmod(0o644)
        rc, f = self.run_once()
        self.assertEqual(rc, 1)
        self.assertIn("fail_since", f.state["global"])

    def test_heartbeat_daily(self):
        self.cfg["heartbeat_hour_utc"] = 0
        Fake.batches = []
        self.run_once(now=1_000_000.0)
        self.run_once(now=1_000_100.0)
        hb = [s for s in self.sent if "alive" in s[-1]]
        self.assertEqual(len(hb), 1)
        self.assertEqual(hb[0][0], "tg")  # heartbeat never goes to the tracker

    def test_outbox_retry(self):
        f = fetcher.Fetcher(self.cfg, now=1_000_000.0, free_bytes=lambda p: 100 * fetcher.GB)

        def boom(text):
            raise RuntimeError("telegram down")
        f.notifier._telegram = boom
        f.notifier._tracker = lambda issue, text: None
        f.run()
        self.assertEqual(len(f.state["outbox"]), 1)
        rc, f2 = self.run_once(now=1_000_100.0)
        self.assertEqual(f2.state["outbox"], [])
        self.assertTrue(any("downloaded" in s[-1] for s in self.sent))

    def test_dry_run_leaves_no_trace(self):
        Fake.batches = [batch(state=1, njobs=100, nerr=20, create=1.0)]
        f = fetcher.Fetcher(self.cfg, now=1_000_000.0, free_bytes=lambda p: 100 * fetcher.GB, dry_run=True)
        f.notifier._telegram = f.notifier._tracker = lambda *a: self.fail("dry run sent")
        f.run()
        self.assertFalse((self.d / "state" / "state.json").exists())
        self.run_once(now=1_000_100.0)  # the real run still alerts
        self.assertTrue(any("20 of 100 jobs failed" in s[-1] for s in self.sent))

    def test_interrupted_download_counts_as_attempt(self):
        st = {"batches": {"7": {"download_started": 999_000.0}}}
        (self.d / "state").mkdir()
        (self.d / "state" / "state.json").write_text(json.dumps(st))
        (self.d / "results" / "7").mkdir(parents=True)
        (self.d / "results" / "7" / "batch_7.tar.part").write_bytes(b"x")
        rc, f = self.run_once()
        rec = f.state["batches"]["7"]
        self.assertEqual(rec["attempts"], 1)
        self.assertNotIn("download_started", rec)
        self.assertFalse((self.d / "results" / "7" / "batch_7.tar.part").exists())
        self.assertTrue(any("interrupted" in s[-1] for s in self.sent))

    def test_only_latest_bad_copy_kept(self):
        Fake.tar = b"not a tar at all" * 100
        self.run_once(now=1_000_000.0)
        self.run_once(now=1_000_000.0 + 3600)
        self.assertEqual(len(list((self.d / "results" / "7").glob("*.bad-*"))), 1)

    def test_missing_content_length_is_failure(self):
        f = fetcher.Fetcher(self.cfg, now=1_000_000.0, free_bytes=lambda p: 100 * fetcher.GB)
        f.notifier._telegram = lambda text: self.sent.append(("tg", text))
        f.notifier._tracker = lambda issue, text: None
        import contextlib as cl

        class R:
            headers = {}
        f.boinc.open_batch_tar = lambda bid: cl.nullcontext(R())
        f.run()
        self.assertEqual(f.state["batches"]["7"]["attempts"], 1)

    def test_broken_registry_alerts(self):
        (self.d / "registry.json").write_text("{broken")
        cfgp = self.d / "config.json"
        cfgp.write_text(json.dumps(self.cfg))
        sent = []
        orig = fetcher.Notifier._telegram
        fetcher.Notifier._telegram = lambda self_, text: sent.append(text)
        try:
            self.assertEqual(fetcher.main(["--config", str(cfgp)]), 3)
            self.assertEqual(fetcher.main(["--config", str(cfgp)]), 3)
        finally:
            fetcher.Notifier._telegram = orig
        self.assertEqual(len(sent), 1)  # not repeated within realert_hours
        self.assertIn("cannot start", sent[0])


if __name__ == "__main__":
    unittest.main()


class SigV4Test(unittest.TestCase):
    def test_aws_example(self):
        """AWS S3 docs, 'Example: GET Object' (Signature Version 4, header-based auth)."""
        auth = fetcher.sigv4_authorization(
            "GET", "examplebucket.s3.amazonaws.com", "/test.txt", {},
            {"Range": "bytes=0-9", "x-amz-date": "20130524T000000Z",
             "x-amz-content-sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"},
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
            "AKIAIOSFODNN7EXAMPLE", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY", "us-east-1", "20130524T000000Z")
        self.assertEqual(auth, "AWS4-HMAC-SHA256 Credential=AKIAIOSFODNN7EXAMPLE/20130524/us-east-1/s3/aws4_request, "
                               "SignedHeaders=host;range;x-amz-content-sha256;x-amz-date, "
                               "Signature=f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41")


class S3StorageTest(FetcherTest):
    """MATH-541: S3 copies, streaming a batch too big for the disk, and the cleanup of local copies."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.s3srv = HTTPServer(("127.0.0.1", 0), FakeS3Handler)
        threading.Thread(target=cls.s3srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.s3srv.shutdown()
        super().tearDownClass()

    def setUp(self):
        super().setUp()
        FakeS3Handler.objects, FakeS3Handler.uploads, FakeS3Handler.fail, FakeS3Handler.aborted = {}, {}, False, []
        FakeS3Handler.fail_delete = False
        for name, val in (("s3-access-key-id", S3_ID), ("s3-secret-access-key", S3_SECRET)):
            p = self.d / "secrets" / name
            p.write_text(val + "\n")
            p.chmod(0o600)
        self.cfg["s3"].update(enabled=True, endpoint=f"http://127.0.0.1:{self.s3srv.server_port}", bucket="bkt",
                              prefix="boinc/")

    def run_once(self, now=1_000_000.0, free=100 * fetcher.GB, part=None):
        f = fetcher.Fetcher(self.cfg, now=now, free_bytes=lambda p: free)
        if part and f.s3:
            f.s3.part = part  # small parts: the multipart path on a small tar
        f.notifier._telegram = lambda text: self.sent.append(("tg", text))
        f.notifier._tracker = lambda issue, text: self.sent.append(("tr", issue, text))
        return f.run(), f

    def status(self):
        st = json.loads((self.d / "results" / "status.json").read_text())
        return {b["id"]: b for b in st["batches"]}, st

    # the FetcherTest cases run here too, with S3 on; these two expect no S3 and are covered below
    def test_low_disk_skips_download(self):
        pass

    def test_download_verify_once(self):
        pass

    def test_local_download_copied_to_s3(self):
        rc, _ = self.run_once(part=4096)
        self.assertEqual(rc, 0)
        tar = self.d / "results" / "7" / "batch_7.tar"
        self.assertEqual(FakeS3Handler.objects["boinc/7/batch_7.tar"], tar.read_bytes())
        self.assertIn("boinc/7/manifest.json", FakeS3Handler.objects)
        b, st = self.status()
        self.assertEqual((b[7]["stored"], b[7]["s3"], b[7]["local"]), ("local", "s3://bkt/boinc/7/batch_7.tar", True))
        self.assertTrue(st["s3"]["ok"])
        self.assertTrue(any("s3://bkt/boinc/7/batch_7.tar" in t[-1] for t in self.sent))
        self.assertNotIn(S3_SECRET, (self.d / "results" / "status.json").read_text())
        # 8 days later the local copy goes (it is in S3); the manifest stays
        self.run_once(now=1_000_000.0 + 8 * 86400)
        self.assertFalse(tar.exists())
        self.assertTrue((tar.parent / "manifest.json").exists())
        b, _ = self.status()
        self.assertFalse(b[7]["local"])
        self.assertTrue(b[7]["local_removed"])

    def test_low_disk_streams_to_s3(self):
        rc, _ = self.run_once(free=fetcher.GB // 2, part=4096)
        self.assertEqual(rc, 0)
        self.assertEqual(FakeS3Handler.objects["boinc/7/batch_7.tar"], Fake.tar)
        man = json.loads(FakeS3Handler.objects["boinc/7/manifest.json"])
        self.assertEqual((man["ok"], man["files"], man["stored"]), (True, 10, "s3"))
        self.assertEqual(man["sha256"], fetcher.hashlib.sha256(Fake.tar).hexdigest())
        self.assertFalse((self.d / "results" / "7" / "batch_7.tar").exists())
        b, _ = self.status()
        self.assertEqual((b[7]["stored"], b[7]["local"], b[7]["files"]), ("s3", False, 10))
        self.assertIsNone(b[7]["needs_offload"])
        self.assertTrue(any("streamed: not enough local disk" in t[-1] for t in self.sent))

    def test_stream_of_a_bad_archive_is_aborted(self):
        Fake.tar = b"\x01" * 20480
        rc, _ = self.run_once(free=fetcher.GB // 2, part=4096)
        self.assertEqual(rc, 1)
        self.assertNotIn("boinc/7/batch_7.tar", FakeS3Handler.objects)
        self.assertEqual(FakeS3Handler.uploads, {})  # the multipart upload was aborted
        self.assertIn("boinc/7/batch_7.tar", FakeS3Handler.aborted)

    def test_s3_down_keeps_local_copy(self):
        FakeS3Handler.fail = True
        rc, _ = self.run_once(part=1 << 30)
        tar = self.d / "results" / "7" / "batch_7.tar"
        self.assertTrue(tar.exists())
        b, _ = self.status()
        self.assertIn("HTTP 500", b[7]["s3_error"])
        self.assertTrue(any("copy to S3 failed" in t[-1] for t in self.sent))
        # 8 days on, S3 still down: not in S3, not processed -> kept, and said
        self.sent.clear()
        self.run_once(now=1_000_000.0 + 8 * 86400)
        self.assertTrue(tar.exists())
        self.assertTrue(any("is kept" in t[-1] for t in self.sent))
        # S3 back: the next run (after retry_hours) copies it, the one after removes it
        FakeS3Handler.fail = False
        self.run_once(now=1_000_000.0 + 9 * 86400)
        self.assertFalse(tar.exists())
        self.assertIn("boinc/7/batch_7.tar", FakeS3Handler.objects)

    def test_bad_s3_config_alerts_and_offloads(self):
        self.cfg["s3"]["bucket"] = None
        rc, f = self.run_once(free=fetcher.GB // 2)
        self.assertIsNone(f.s3)
        texts = [t[-1] for t in self.sent]
        self.assertTrue(any("S3 storage is enabled but not usable" in t for t in texts))
        self.assertTrue(any("other storage" in t for t in texts))


class S3ExpiryTest(S3StorageTest):
    def test_s3_copy_deleted_a_week_after_once_processed(self):
        self.run_once(part=4096)
        self.assertIn("boinc/7/batch_7.tar", FakeS3Handler.objects)
        self.sent.clear()
        self.run_once(now=1_000_000.0 + 8 * 86400)  # local copy goes (in S3); S3 copy stays: not processed
        self.assertFalse((self.d / "results" / "7" / "batch_7.tar").exists())
        self.assertIn("boinc/7/batch_7.tar", FakeS3Handler.objects)
        self.run_once(now=1_000_000.0 + 8 * 86400 + 60)
        self.assertTrue(any("is in S3" in t[-1] and "kept there" in t[-1] for t in self.sent))
        reg = json.loads((self.d / "registry.json").read_text())
        reg["batches"]["7"]["processed"] = "2026-11-29, MATH-1"
        (self.d / "registry.json").write_text(json.dumps(reg))
        self.run_once(now=1_000_000.0 + 8 * 86400 + 120)
        self.assertNotIn("boinc/7/batch_7.tar", FakeS3Handler.objects)
        self.assertNotIn("boinc/7/manifest.json", FakeS3Handler.objects)
        b, _ = self.status()
        self.assertIsNone(b[7]["s3"])
        self.assertTrue(b[7]["s3_removed"])
        self.run_once(now=1_000_000.0 + 9 * 86400)  # not uploaded again
        self.assertEqual(FakeS3Handler.objects, {})


class S3ReviewTest(S3StorageTest):
    def test_s3_failing_at_run_time_marks_offload(self):
        FakeS3Handler.fail = True  # PUT fails: the multipart parts are refused
        rc, _ = self.run_once(free=fetcher.GB // 2, part=4096)
        self.assertEqual(rc, 1)
        b, _ = self.status()
        self.assertEqual(b[7]["needs_offload"]["bytes"], len(Fake.tar))
        self.assertTrue(any("other storage" in t[-1] and "S3 fails" in t[-1] for t in self.sent))

    def test_interrupted_copy_is_noticed(self):
        self.run_once(part=4096)
        st = json.loads((self.d / "state" / "state.json").read_text())
        rec = st["batches"]["7"]
        rec.pop("s3")
        rec["s3_upload_started"] = 999_000.0  # the run that copied it died
        (self.d / "state" / "state.json").write_text(json.dumps(st))
        self.sent.clear()
        self.run_once(now=1_000_100.0)
        b, _ = self.status()
        self.assertIn("interrupted", b[7]["s3_error"])
        self.assertTrue(any("copy to S3 failed" in t[-1] for t in self.sent))
        self.run_once(now=1_000_100.0 + 7 * 3600)  # after retry_hours: copied
        b, _ = self.status()
        self.assertEqual(b[7]["s3"], "s3://bkt/boinc/7/batch_7.tar")

    def test_changed_local_file_not_copied(self):
        FakeS3Handler.fail = True
        self.run_once()
        tar = self.d / "results" / "7" / "batch_7.tar"
        tar.write_bytes(tar.read_bytes()[:-512] + b"x" * 512)  # post_collect changed it
        FakeS3Handler.fail = False
        self.run_once(now=1_000_000.0 + 7 * 3600)
        self.assertNotIn("boinc/7/batch_7.tar", FakeS3Handler.objects)
        b, _ = self.status()
        self.assertIn("changed since it was verified", b[7]["s3_error"])

    def test_object_gone_from_s3_keeps_local(self):
        self.run_once(part=4096)
        FakeS3Handler.objects.clear()  # e.g. a lifecycle rule took it
        self.run_once(now=1_000_000.0 + 8 * 86400)
        self.assertTrue((self.d / "results" / "7" / "batch_7.tar").exists())

    def test_part_size_grows_for_big_objects(self):
        f = fetcher.Fetcher(self.cfg, now=1.0, free_bytes=lambda p: 100 * fetcher.GB)
        self.assertEqual(f.s3.sink("k", 10).part, 32 << 20)
        self.assertGreater(f.s3.sink("k", 900 * fetcher.GB).part * 9000, 900 * fetcher.GB - 1)


class S3NoDeleteTest(S3StorageTest):
    def test_key_without_delete_right(self):
        """A backup key that may write but not delete: said once, retried daily, the copy is kept."""
        FakeS3Handler.fail_delete = True
        reg = {"batches": {"7": {"issue": "MATH-1", "processed": "yes"}}}
        (self.d / "registry.json").write_text(json.dumps(reg))
        self.run_once(part=4096)
        self.sent.clear()
        self.run_once(now=1_000_000.0 + 8 * 86400)
        self.assertIn("boinc/7/batch_7.tar", FakeS3Handler.objects)
        self.assertEqual(sum("S3 refuses" in t[-1] for t in self.sent if t[0] == "tg"), 1)
        b, _ = self.status()
        self.assertIn("AccessDenied", b[7]["s3_delete_error"])
        self.assertEqual(b[7]["s3"], "s3://bkt/boinc/7/batch_7.tar")
        self.sent.clear()
        self.run_once(now=1_000_000.0 + 8 * 86400 + 1800)  # next run: not tried, not said
        self.assertFalse(any("S3 refuses" in t[-1] for t in self.sent))
        FakeS3Handler.fail_delete = False
        self.run_once(now=1_000_000.0 + 9 * 86400 + 1)  # a day later, allowed now: deleted
        self.assertNotIn("boinc/7/batch_7.tar", FakeS3Handler.objects)
        self.assertNotIn("boinc/7/manifest.json", FakeS3Handler.objects)
        b, _ = self.status()
        self.assertIsNone(b[7]["s3_delete_error"])
        st = json.loads((self.d / "state" / "state.json").read_text())["batches"]["7"]
        self.assertNotIn("s3_delete_next", st)
        self.assertNotIn("s3_delete", st.get("alerts", {}))


class S3LifecycleTest(S3StorageTest):
    """The bucket's rule expires the copies: warn before an unprocessed only-copy goes, notice it went."""

    def setUp(self):
        super().setUp()
        self.cfg["s3"]["lifecycle_days"] = 7

    # these expect a local tar removed for being in S3: under a lifecycle rule it is not (below)
    def test_local_download_copied_to_s3(self):
        pass

    def test_s3_down_keeps_local_copy(self):
        pass

    def test_streamed_only_copy(self):
        self.run_once(free=fetcher.GB // 2, part=4096)  # streamed: S3 is the only copy
        FakeS3Handler.fail_delete = True  # a key that may not delete: nothing tries to
        b, _ = self.status()
        self.assertEqual(b[7]["s3_expires"], 1_000_000.0 + 7 * 86400)
        self.sent.clear()
        self.run_once(now=1_000_000.0 + 3 * 86400)
        self.assertFalse(any("deleted by the bucket" in t[-1] for t in self.sent))
        self.run_once(now=1_000_000.0 + 4 * 86400 + 1)
        self.run_once(now=1_000_000.0 + 6 * 86400)
        self.assertEqual(sum("deleted by the bucket" in t[-1] for t in self.sent if t[0] == "tg"), 1)
        FakeS3Handler.objects.clear()  # the rule ran
        self.run_once(now=1_000_000.0 + 7 * 86400 + 60)
        b, _ = self.status()
        self.assertIsNone(b[7]["s3"])
        self.assertEqual(b[7]["s3_removed_by"], "lifecycle")
        self.assertIsNone(b[7]["s3_delete_error"])  # never tried to delete

    def test_missed_warning_still_said_when_gone(self):
        self.run_once(free=fetcher.GB // 2, part=4096)
        FakeS3Handler.objects.clear()
        self.sent.clear()
        self.run_once(now=1_000_000.0 + 8 * 86400)  # no run in the warning window
        self.assertTrue(any("was deleted by the bucket" in t[-1] and "--retry 7" in t[-1] for t in self.sent))

    def test_local_copy_kept_unless_processed(self):
        self.run_once(part=4096)
        tar = self.d / "results" / "7" / "batch_7.tar"
        self.run_once(now=1_000_000.0 + 8 * 86400)
        self.assertTrue(tar.exists())  # in S3, but S3 goes in days: not safe
        self.assertFalse(any("deleted by the bucket" in t[-1] for t in self.sent))  # a local copy is there
        reg = json.loads((self.d / "registry.json").read_text())
        reg["batches"]["7"]["processed"] = "yes"
        (self.d / "registry.json").write_text(json.dumps(reg))
        self.run_once(now=1_000_000.0 + 8 * 86400 + 60)
        self.assertFalse(tar.exists())


class CleanupWithoutS3Test(FetcherTest):
    def test_processed_batch_removed_after_a_week(self):
        self.run_once()
        tar = self.d / "results" / "7" / "batch_7.tar"
        self.run_once(now=1_000_000.0 + 6 * 86400)
        self.assertTrue(tar.exists())  # younger than a week
        self.sent.clear()
        self.run_once(now=1_000_000.0 + 8 * 86400)
        self.assertTrue(tar.exists())  # not processed, no S3: kept, and said once
        self.assertTrue(any("is kept" in t[-1] for t in self.sent))
        reg = json.loads((self.d / "registry.json").read_text())
        reg["batches"]["7"]["processed"] = "2026-11-29, MATH-1"
        (self.d / "registry.json").write_text(json.dumps(reg))
        self.run_once(now=1_000_000.0 + 8 * 86400 + 60)
        self.assertFalse(tar.exists())

    def test_keep_days_zero_keeps_everything(self):
        self.cfg["local_keep_days"] = 0
        reg = {"batches": {"7": {"issue": "MATH-1", "processed": "yes"}}}
        (self.d / "registry.json").write_text(json.dumps(reg))
        self.run_once()
        self.run_once(now=1_000_000.0 + 30 * 86400)
        self.assertTrue((self.d / "results" / "7" / "batch_7.tar").exists())

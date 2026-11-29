#!/usr/bin/env python3
"""boinc-fetcher: collect finished BOINC Central batches and report problems.

One run (from a systemd timer or cron, every ~30 min):

  1. query_batches on BOINC Central (read-only remote submission RPC);
  2. for every batch we watch (in the registry, or any batch with
     id >= min_batch_id when download_unregistered is on):
       - complete and not yet downloaded -> check free disk space against the
         size the server announces, stream the batch tar into
         RESULTS/<id>/batch_<id>.tar, verify it, write manifest.json and
         notify (Telegram and/or a comment on the registry's tracker issue),
         then run the registry's optional post_collect command;
       - error-job fraction above the threshold, running much longer than
         expected, aborted -> notify (once, repeated after realert_hours);
  3. low disk on the results filesystem, BOINC unreachable for too long ->
     notify; once a day a heartbeat ("alive") line.

The service NEVER changes anything on BOINC: the only RPCs it can send are
query_batches and query_batch (see ALLOWED_RPCS), and the only other request
is the batch tar download.  Retire/abort are decisions for a human.

Secrets (BOINC authenticator, Telegram bot token, tracker token) are read from
files in secrets_dir that must be mode 600; they are never logged.

Python 3.9+ standard library only.
"""

from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import hmac
import http.client
import math
import html
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape

DEFAULT_CONFIG = Path("/etc/boinc-fetcher/config.json")

DEFAULTS: dict = {
    "boinc_url": "https://boinc.berkeley.edu/central/",
    "results_dir": "/srv/boinc-results",
    "secrets_dir": "/etc/boinc-fetcher/secrets",
    "registry": "/etc/boinc-fetcher/registry.json",
    "state_dir": "/var/lib/boinc-fetcher",
    # a download needs announced size (x2 with extract) + min_free_gb left over;
    # below min_free_gb on the results filesystem at any time -> low-disk alert
    "min_free_gb": 20,
    "extract": False,
    # also download complete batches that are not in the registry, if id >= min_batch_id
    "download_unregistered": False,
    "min_batch_id": 0,
    "error_fraction_threshold": 0.05,
    "default_expected_hours": 120,
    "long_running_factor": 1.5,
    "retry_base_minutes": 30,
    "retry_max_hours": 12,
    "max_attempts": 10,
    "realert_hours": 24,
    "low_disk_realert_hours": 6,
    "boinc_fail_alert_hours": 3,
    "heartbeat_hour_utc": 6,
    "heartbeat_url": None,
    "http_timeout_s": 120,
    "post_collect_timeout_s": 3600,
    "telegram": {"enabled": False, "chat_id": None, "token_file": "telegram-bot-token"},
    "tracker": {
        "enabled": False,
        "base_url": "https://default.kaiku.tech",
        "token_file": "tracker-token",
        # events that also go to the registry issue as a comment
        "events": ["complete", "download_failed", "verify_failed", "error_fraction",
                   "long_running", "aborted", "post_collect", "offload", "keep_expired", "s3_failed"],
    },
    "boinc_auth_file": "boinc-authenticator",
    # MATH-541: a local batch tar older than this many days is removed once it is safe (in S3, or
    # marked processed in the registry); 0 keeps everything
    "local_keep_days": 7,
    # S3-compatible storage (AWS, Cloudflare R2, MinIO...): every downloaded batch is copied there;
    # a batch too big for the local disk is streamed there directly. Keys are files in secrets_dir.
    "s3": {"enabled": False, "endpoint": None, "region": "auto", "bucket": None,
           "prefix": "boinc-results/", "access_key_file": "s3-access-key-id",
           "secret_key_file": "s3-secret-access-key", "part_mb": 32, "retry_hours": 6,
           # an S3 copy older than this many days is deleted once the batch is processed; 0: never
           "keep_days": 7,
           # the bucket itself expires objects under the prefix after this many days (a lifecycle
           # rule): the fetcher then deletes nothing, warns before an unprocessed only-copy goes,
           # notices when it went, and does not count an S3 copy as safe for removing a local tar
           "lifecycle_days": 0},
}

# html/inc/common_defs.inc
BATCH_STATES = {0: "init", 1: "in_progress", 2: "complete", 3: "aborted", 4: "retired"}

# The service is read-only towards BOINC: no other RPC may ever be sent.
ALLOWED_RPCS = frozenset({"query_batches", "query_batch"})

GB = 1024 ** 3

# The summary the tm monitor reads through its agent (MATH-541), under results_dir.
STATUS_FILE = "status.json"


def log(msg: str) -> None:
    print(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) + " " + SCRUB(msg), flush=True)


def human(n: float) -> str:
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(n) < 1024 or unit == "TiB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return str(n)


def utc(t: float | None) -> str:
    if not t:
        return "-"
    return time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(t))


# ---------------------------------------------------------------- secrets


class SecretError(Exception):
    pass


def read_secret(path: Path) -> str:
    try:
        st = path.stat()
    except FileNotFoundError:
        raise SecretError(f"secret file {path} does not exist") from None
    if not stat.S_ISREG(st.st_mode):
        raise SecretError(f"secret file {path} is not a regular file")
    if st.st_mode & 0o077:
        raise SecretError(f"secret file {path} is accessible by group/others "
                          f"(mode {stat.S_IMODE(st.st_mode):o}); chmod 600 it")
    value = path.read_text(encoding="utf-8").strip()
    if not value:
        raise SecretError(f"secret file {path} is empty")
    return value


class Scrubber:
    """Removes every known secret from text before it is logged or sent."""

    def __init__(self) -> None:
        self.secrets: list[str] = []

    def add(self, s: str) -> str:
        if s and s not in self.secrets:
            self.secrets.append(s)
            q = urllib.parse.quote(s, safe="")
            for v in (escape(s), q):
                if v != s and v not in self.secrets:
                    self.secrets.append(v)
        return s

    def __call__(self, text: str) -> str:
        for s in self.secrets:
            text = text.replace(s, "[REDACTED]")
        return text


SCRUB = Scrubber()


# ---------------------------------------------------------------- BOINC


class BoincError(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


_BARE_AMP = re.compile(r"&(?!(?:[A-Za-z]+|#[0-9]+|#x[0-9A-Fa-f]+);)")


def parse_reply(text: str) -> ET.Element:
    body = re.sub(r"^\s*<\?xml[^>]*\?>", "", text)
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        try:
            root = ET.fromstring(_BARE_AMP.sub("&amp;", body))
        except ET.ParseError as e:
            raise BoincError(f"unparseable reply from server: {e}") from None
    err = root if root.tag == "error" else root.find("error")
    if err is not None:
        raise BoincError(f"server error {(err.findtext('error_num') or '').strip()}: "
                         f"{(err.findtext('error_msg') or '').strip()}")
    return root


def _num(el: ET.Element, tag: str, default: float = 0.0) -> float:
    t = el.findtext(tag)
    try:
        return float(t) if t not in (None, "") else default
    except ValueError:
        return default


def parse_batch(el: ET.Element) -> dict:
    st = int(_num(el, "state", -1))
    return {
        "id": int(_num(el, "id")),
        "name": (el.findtext("name") or "").strip(),
        "app_name": (el.findtext("app_name") or "").strip(),
        "state": BATCH_STATES.get(st, f"unknown({st})"),
        "njobs": int(_num(el, "njobs")),
        "nerror_jobs": int(_num(el, "nerror_jobs")),
        "fraction_done": _num(el, "fraction_done"),
        "create_time": _num(el, "create_time"),
        "completion_time": _num(el, "completion_time"),
    }


class Boinc:
    def __init__(self, url: str, auth_file: Path, timeout: float):
        self.url = url if url.endswith("/") else url + "/"
        self.auth_file = auth_file
        self.timeout = timeout
        self._auth: str | None = None
        self._opener = urllib.request.build_opener(NoRedirect)

    def _authenticator(self) -> str:
        if self._auth is None:
            self._auth = SCRUB.add(read_secret(self.auth_file))
        return self._auth

    def rpc(self, op: str, **params) -> ET.Element:
        if op not in ALLOWED_RPCS:
            raise BoincError(f"RPC {op!r} is not allowed: this service is read-only")
        parts = [f"<{op}>", f"<authenticator>{escape(self._authenticator())}</authenticator>"]
        for k, v in params.items():
            parts.append(f"<{k}>{escape(str(v))}</{k}>")
        parts.append(f"</{op}>")
        data = urllib.parse.urlencode({"request": "\n".join(parts)}).encode()
        req = urllib.request.Request(self.url + "submit_rpc_handler.php", data=data)
        try:
            with self._opener.open(req, timeout=self.timeout) as r:
                text = r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            raise BoincError(f"HTTP {e.code} from submit_rpc_handler.php") from None
        except (urllib.error.URLError, OSError) as e:
            raise BoincError(SCRUB(f"request failed: {type(e).__name__}: {e}")) from None
        try:
            return parse_reply(text)
        except BoincError as e:
            raise BoincError(SCRUB(str(e))) from None

    def query_batches(self) -> list[dict]:
        return [parse_batch(b) for b in self.rpc("query_batches", get_cpu_time=0).findall("batch")]

    @contextlib.contextmanager
    def open_batch_tar(self, batch_id: int):
        """GET get_output3.php?action=get_batch_tar; yields the response.

        The server sends Content-Length (``tar --totals``) before the body, so
        the caller can check free space and close the response without
        reading it.
        """
        q = urllib.parse.urlencode({"action": "get_batch_tar", "batch_id": str(int(batch_id))})
        req = urllib.request.Request(self.url + "get_output3.php?" + q,
                                     headers={"Cookie": f"auth={self._authenticator()}"})
        try:
            r = self._opener.open(req, timeout=self.timeout)
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308):
                loc = e.headers.get("Location", "")
                if "login_form" in loc:
                    raise BoincError("not logged in: the server rejected the authenticator") from None
                raise BoincError(SCRUB(f"unexpected redirect to {loc}")) from None
            raise BoincError(f"HTTP {e.code} from get_output3.php") from None
        except (urllib.error.URLError, OSError) as e:
            raise BoincError(SCRUB(f"download failed: {type(e).__name__}: {e}")) from None
        try:
            ctype = r.headers.get("Content-Type", "")
            if "text/html" in ctype or "attachment" not in r.headers.get("Content-Disposition", ""):
                text = r.read(65536).decode("utf-8", "replace")
                raise BoincError(SCRUB("server refused: " + html_text(text)))
            yield r
        finally:
            r.close()


def html_text(text: str, limit: int = 300) -> str:
    text = re.sub(r"(?is)<(script|style|head).*?</\1>", " ", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", html.unescape(text)).strip()
    m = re.search(r"Unable to handle request\s*(.*)", text)
    return (m.group(1) if m else text)[:limit]


# ---------------------------------------------------------------- S3 (MATH-541)


class S3Error(Exception):
    pass


def _q(s: str, safe: str = "-_.~") -> str:
    return urllib.parse.quote(s, safe=safe)


def sigv4_authorization(method: str, host: str, path: str, query: dict, headers: dict, payload_hash: str,
                        access_key: str, secret_key: str, region: str, amz_date: str,
                        service: str = "s3") -> str:
    """The Authorization header of AWS Signature Version 4. headers: every header to sign
    (host, x-amz-date and x-amz-content-sha256 among them), names in any case."""
    h = {k.lower(): " ".join(str(v).strip().split()) for k, v in headers.items()}
    h["host"] = host
    signed = ";".join(sorted(h))
    canon = "\n".join([
        method, _q(path, safe="/-_.~"),
        "&".join(f"{_q(k)}={_q(str(v))}" for k, v in sorted(query.items())),
        "".join(f"{k}:{h[k]}\n" for k in sorted(h)), signed, payload_hash])
    day = amz_date[:8]
    scope = f"{day}/{region}/{service}/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canon.encode()).hexdigest()])
    k = ("AWS4" + secret_key).encode()
    for part in (day, region, service, "aws4_request"):
        k = hmac.new(k, part.encode(), hashlib.sha256).digest()
    sig = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
    return f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, SignedHeaders={signed}, Signature={sig}"


class S3:
    """The few calls the fetcher needs, path-style addressing, standard library only."""

    def __init__(self, cfg: dict, secrets: Path, timeout: float):
        if not cfg.get("endpoint") or not cfg.get("bucket"):
            raise S3Error("s3.endpoint and s3.bucket must be set")
        u = urllib.parse.urlsplit(cfg["endpoint"])
        if u.scheme not in ("https", "http") or not u.netloc:
            raise S3Error("s3.endpoint must be an http(s) URL")
        self.base, self.host = f"{u.scheme}://{u.netloc}", u.netloc
        self.bucket = cfg["bucket"]
        self.prefix = cfg.get("prefix") or ""
        self.region = cfg.get("region") or "auto"
        self.part = max(5, int(cfg.get("part_mb") or 32)) << 20  # S3: every part but the last >= 5 MiB
        self.access = SCRUB.add(read_secret(secrets / cfg["access_key_file"]))
        self.secret = SCRUB.add(read_secret(secrets / cfg["secret_key_file"]))
        self.timeout = timeout
        self._opener = urllib.request.build_opener(NoRedirect)

    def key(self, bid, name: str) -> str:
        return f"{self.prefix}{bid}/{name}"

    def url(self, key: str) -> str:  # for people: where it is; no credentials in it
        return f"s3://{self.bucket}/{key}"

    def request(self, method: str, key: str, query: dict | None = None, body: bytes = b"",
                headers: dict | None = None) -> tuple[int, dict, bytes]:
        query = query or {}
        path = f"/{self.bucket}/{key}"
        payload = hashlib.sha256(body).hexdigest()
        amz_date = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        hdr = dict(headers or {}, **{"x-amz-date": amz_date, "x-amz-content-sha256": payload})
        if method in ("PUT", "POST"):  # else urllib adds its own form type, unsigned
            hdr.setdefault("Content-Type", "application/octet-stream")
        hdr["Authorization"] = sigv4_authorization(method, self.host, path, query, hdr, payload,
                                                   self.access, self.secret, self.region, amz_date)
        url = self.base + _q(path, safe="/-_.~")
        if query:
            url += "?" + "&".join(f"{_q(k)}={_q(str(v))}" for k, v in sorted(query.items()))
        req = urllib.request.Request(url, data=body if method in ("PUT", "POST") else None,
                                     method=method, headers=hdr)
        try:
            with self._opener.open(req, timeout=self.timeout) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            if method == "HEAD" and e.code == 404:
                return 404, {}, b""
            text = e.read()[:300].decode("utf-8", "replace") if e.fp else ""
            m = re.search(r"<Code>([^<]+)</Code>", text)
            raise S3Error(SCRUB(f"S3 {method} {key}: HTTP {e.code} {m.group(1) if m else ''}".strip())) from None
        except (urllib.error.URLError, OSError, http.client.HTTPException, ValueError) as e:
            raise S3Error(SCRUB(f"S3 {method} {key}: {type(e).__name__}: {e}")) from None

    def size(self, key: str) -> int | None:
        st, h, _ = self.request("HEAD", key)
        try:
            return int(h.get("Content-Length", -1)) if st == 200 else None
        except ValueError:
            raise S3Error(f"S3 HEAD {key}: bad Content-Length") from None

    def delete(self, key: str) -> None:
        self.request("DELETE", key)

    def put(self, key: str, data: bytes, ctype: str = "application/octet-stream") -> None:
        self.request("PUT", key, body=data, headers={"Content-Type": ctype})

    def sink(self, key: str, size: int | None = None) -> "S3Sink":
        return S3Sink(self, key, size)


class S3Sink:
    """Bytes written in order go to one object: a single PUT if they fit in one part, else a
    multipart upload, one part (self.s3.part bytes) in memory at a time."""

    def __init__(self, s3: S3, key: str, size: int | None = None):
        self.s3, self.key = s3, key
        # S3 takes at most 10 000 parts: a big object gets bigger parts
        self.part = max(s3.part, math.ceil((size or 0) / 9000))
        self.buf = bytearray()
        self.upload_id: str | None = None
        self.parts: list[tuple[int, str]] = []
        self.total = 0

    def write(self, data: bytes) -> None:
        self.buf += data
        self.total += len(data)
        while len(self.buf) >= self.part:
            with memoryview(self.buf) as mv:
                chunk = bytes(mv[: self.part])
            self._part(chunk)
            del self.buf[: self.part]

    def _part(self, data: bytes) -> None:
        if self.upload_id is None:
            _, _, body = self.s3.request("POST", self.key, {"uploads": ""})
            m = re.search(rb"<UploadId>([^<]+)</UploadId>", body)
            if not m:
                raise S3Error(f"S3 multipart {self.key}: no UploadId in the answer")
            self.upload_id = m.group(1).decode()
        n = len(self.parts) + 1
        _, h, _ = self.s3.request("PUT", self.key, {"partNumber": n, "uploadId": self.upload_id}, data)
        etag = {k.lower(): v for k, v in h.items()}.get("etag")
        if not etag:
            raise S3Error(f"S3 part {n} of {self.key}: no ETag")
        self.parts.append((n, etag))

    def close(self) -> None:
        if self.upload_id is None:
            self.s3.put(self.key, bytes(self.buf))
            return
        if self.buf:
            self._part(bytes(self.buf))
            self.buf.clear()
        body = "<CompleteMultipartUpload>" + "".join(
            f"<Part><PartNumber>{n}</PartNumber><ETag>{escape(e)}</ETag></Part>" for n, e in self.parts
        ) + "</CompleteMultipartUpload>"
        _, _, ans = self.s3.request("POST", self.key, {"uploadId": self.upload_id}, body.encode(),
                                    {"Content-Type": "application/xml"})
        if b"<Error>" in ans:  # S3 may answer 200 and an error in the body
            raise S3Error(f"S3 complete {self.key}: " + SCRUB(ans[:200].decode("utf-8", "replace")))

    def abort(self) -> None:
        if self.upload_id is not None:
            with contextlib.suppress(S3Error):
                self.s3.request("DELETE", self.key, {"uploadId": self.upload_id})


class TeeReader:
    """A file object over the download for tarfile's stream mode: what is read is also hashed
    and handed to the sink."""

    def __init__(self, resp, sink: S3Sink):
        self.resp, self.sink = resp, sink
        self.sha = hashlib.sha256()
        self.n = 0

    def read(self, n: int = -1) -> bytes:
        if n is None or n < 0:
            chunks = []
            while True:
                c = self.read(1 << 20)
                if not c:
                    return b"".join(chunks)
                chunks.append(c)
        data = self.resp.read(n)
        if data:
            self.sha.update(data)
            self.n += len(data)
            self.sink.write(data)
        return data


# ---------------------------------------------------------------- verification

_JOB_RE = re.compile(r"__job_(.+?)__file_")


def _scan_tar(t: tarfile.TarFile, res: dict) -> None:
    jobs: set[str] = set()
    try:
        for m in t:
            if not m.isfile():
                continue
            res["files"] += 1
            if m.size == 0:
                res["empty_files"] += 1
            fo = t.extractfile(m)
            if fo is not None:  # reading the data detects truncation
                while fo.read(1 << 20):
                    pass
            jm = _JOB_RE.search(os.path.basename(m.name))
            if jm:
                jobs.add(jm.group(1))
        res["complete"] = True
    except (tarfile.TarError, EOFError, OSError) as e:
        res["error"] = f"{type(e).__name__}: {e}"
    res["jobs_with_output"] = len(jobs)
    res["ok"] = bool(res["complete"] and res["files"] > 0 and res["empty_files"] < res["files"])


def _empty_result() -> dict:
    return {"files": 0, "empty_files": 0, "jobs_with_output": 0, "complete": False, "error": None}


def verify_tar(path: Path) -> dict:
    """Read the whole tar: it must open, read to the end, hold regular files.

    Returns counts; 'ok' is False when the archive is unreadable or holds no
    file or only empty files.
    """
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    res = dict(_empty_result(), sha256=h.hexdigest(), bytes=path.stat().st_size)
    try:
        with tarfile.open(path, "r:") as t:
            _scan_tar(t, res)
    except (tarfile.TarError, EOFError, OSError) as e:
        res["error"] = f"{type(e).__name__}: {e}"
        res["ok"] = False
    return res


def verify_stream(tee: TeeReader) -> dict:
    """The same checks as verify_tar, on the download as it passes (to S3): the tar is read in
    stream mode, then the rest (padding) is drained, so sha256 and bytes cover all of it."""
    res = _empty_result()
    try:
        with tarfile.open(fileobj=tee, mode="r|") as t:
            _scan_tar(t, res)
    except (tarfile.TarError, EOFError, OSError) as e:
        res["error"] = f"{type(e).__name__}: {e}"
        res["ok"] = False
    while tee.read(1 << 20):
        pass
    res.update(sha256=tee.sha.hexdigest(), bytes=tee.n)
    return res


def safe_extract(tar_path: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(tar_path, "r:") as t:
        try:
            t.extractall(dest, filter="data")
        except TypeError:  # Python without extraction filters
            root = dest.resolve()
            for m in t.getmembers():
                target = (dest / m.name).resolve()
                if not (m.isfile() or m.isdir()) or not str(target).startswith(str(root) + os.sep):
                    raise BoincError(f"refusing to extract unsafe member {m.name!r}")
            t.extractall(dest)


# ---------------------------------------------------------------- notifications


class Notifier:
    def __init__(self, cfg: dict, secrets_dir: Path, outbox: list, dry_run: bool = False):
        self.cfg = cfg
        self.secrets_dir = secrets_dir
        self.outbox = outbox  # persisted in state; undelivered messages are retried
        self.dry_run = dry_run
        self.sent: list[dict] = []
        self.down: set[str] = set()  # channels that failed in this run: not tried again in it
        self.logged = 0  # dry run: outbox entries already shown

    def notify(self, event: str, text: str, issue: str | None = None) -> None:
        log(f"notify [{event}]{' ' + issue if issue else ''}: {text.splitlines()[0]}")
        tg = self.cfg["telegram"]
        tr = self.cfg["tracker"]
        if tg.get("enabled"):
            self.outbox.append({"ch": "telegram", "text": text, "t": time.time()})
        if tr.get("enabled") and issue and (event in tr.get("events", []) or event == "test"):
            self.outbox.append({"ch": "tracker", "issue": issue, "text": text, "t": time.time()})

    def flush(self) -> None:
        if self.dry_run:
            for m in self.outbox[self.logged:]:
                log(f"dry-run: would send via {m['ch']}: {m['text'].splitlines()[0]}")
            self.logged = len(self.outbox)
            return
        keep = []
        down = self.down
        for m in self.outbox:
            if m["ch"] in down:
                keep.append(m)
                continue
            try:
                if m["ch"] == "telegram":
                    self._telegram(m["text"])
                elif m["ch"] == "tracker":
                    self._tracker(m["issue"], m["text"])
                self.sent.append(m)
            except Exception as e:  # noqa: BLE001 - keep it for the next run
                m["tries"] = m.get("tries", 0) + 1
                down.add(m["ch"])
                log(SCRUB(f"delivery via {m['ch']} failed (try {m['tries']}): {type(e).__name__}: {e}"))
                # drop after ~2 days of failures, so the outbox does not grow forever
                if m["tries"] < 100 and time.time() - m["t"] < 2 * 86400:
                    keep.append(m)
        self.outbox[:] = keep[-200:]

    def _post(self, url: str, body: bytes, headers: dict) -> None:
        req = urllib.request.Request(url, data=body, headers=headers)
        try:
            # no redirects: a redirect must not carry the token to another host
            with urllib.request.build_opener(NoRedirect).open(req, timeout=60) as r:
                r.read()
        except urllib.error.HTTPError as e:
            detail = e.read(500).decode("utf-8", "replace")
            raise RuntimeError(SCRUB(f"HTTP {e.code}: {detail}")) from None
        except (urllib.error.URLError, OSError) as e:
            raise RuntimeError(SCRUB(f"{type(e).__name__}: {e}")) from None

    def _telegram(self, text: str) -> None:
        tg = self.cfg["telegram"]
        token = SCRUB.add(read_secret(self.secrets_dir / tg["token_file"]))
        body = urllib.parse.urlencode({"chat_id": str(tg["chat_id"]), "text": text[:4000],
                                       "disable_web_page_preview": "true"}).encode()
        self._post(f"https://api.telegram.org/bot{token}/sendMessage", body,
                   {"Content-Type": "application/x-www-form-urlencoded"})

    def _tracker(self, issue: str, text: str) -> None:
        tr = self.cfg["tracker"]
        token = SCRUB.add(read_secret(self.secrets_dir / tr["token_file"]))
        url = tr["base_url"].rstrip("/") + f"/rest/api/2/issue/{urllib.parse.quote(issue)}/comment"
        self._post(url, json.dumps({"body": text}).encode(),
                   {"Content-Type": "application/json", "Authorization": f"Bearer {token}"})


# ---------------------------------------------------------------- state


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return default


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
    os.replace(tmp, path)


def load_config(path: Path, overrides: dict) -> dict:
    cfg = json.loads(json.dumps(DEFAULTS))
    user = load_json(path, {})
    for k, v in user.items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k].update(v)
        else:
            cfg[k] = v
    cfg.update({k: v for k, v in overrides.items() if v is not None})
    return cfg


def due(rec: dict, key: str, hours: float, now: float) -> bool:
    """True if alert `key` was never sent or was sent more than `hours` ago."""
    last = rec.get("alerts", {}).get(key)
    return last is None or now - last >= hours * 3600


def mark(rec: dict, key: str, now: float) -> None:
    rec.setdefault("alerts", {})[key] = now


# ---------------------------------------------------------------- the run


STATUS_WARN_BYTES = 3 << 20  # tm-agent passes at most 4 MB of status.json on

# what is kept of each batch BOINC ever listed (state "seen"), for the archive once it is retired
SEEN_FIELDS = ("name", "app_name", "state", "njobs", "nerror_jobs", "fraction_done", "create_time", "completion_time")


def archived(d: dict) -> bool:
    """A status row for the archive (MATH-541): the batch is over and nothing is left to do or keep:
    no copy is held (local or S3), nothing waits for storage, and it is processed, or nobody waits
    for it (not registered, or aborted). A registered finished batch that is neither processed nor
    held stays current: it still needs a download or someone to take it apart."""
    if d.get("state") in ("init", "in_progress", "unknown") or d.get("needs_offload"):
        return False
    if d.get("local") or d.get("s3"):
        return False
    if d.get("state") == "complete" and d.get("watched") and not d.get("downloaded"):
        return False  # still to be fetched (or failing to be: backoff, gave up, a bad tar kept aside)
    return bool(d.get("processed")) or not d.get("registered") or d.get("state") == "aborted" \
        or d.get("boinc_state") == "aborted"


class Fetcher:
    def __init__(self, cfg: dict, boinc: Boinc | None = None, now: float | None = None,
                 dry_run: bool = False, free_bytes=None, s3: "S3 | None" = None):
        self.cfg = cfg
        self.now = now if now is not None else time.time()
        self.results = Path(cfg["results_dir"]).expanduser()
        self.secrets = Path(cfg["secrets_dir"]).expanduser()
        self.state_dir = Path(cfg["state_dir"]).expanduser()
        self.state_path = self.state_dir / "state.json"
        self.registry = load_json(Path(cfg["registry"]).expanduser(), {"batches": {}}).get("batches", {})
        self.state = load_json(self.state_path, {})
        self.state.setdefault("batches", {})
        self.state.setdefault("outbox", [])
        self.state.setdefault("global", {})
        self.boinc = boinc or Boinc(cfg["boinc_url"], self.secrets / cfg["boinc_auth_file"],
                                    cfg["http_timeout_s"])
        self.notifier = Notifier(cfg, self.secrets, self.state["outbox"], dry_run)
        self.dry_run = dry_run
        self._free = free_bytes or (lambda p: shutil.disk_usage(p).free)
        # every secret is known to the scrubber before anything can be logged
        for name in (cfg["boinc_auth_file"], cfg["telegram"]["token_file"], cfg["tracker"]["token_file"],
                     cfg["s3"]["access_key_file"], cfg["s3"]["secret_key_file"]):
            with contextlib.suppress(SecretError, OSError):
                SCRUB.add(read_secret(self.secrets / name))
        self.s3: S3 | None = None
        self.s3_error: str | None = None
        if cfg["s3"].get("enabled"):
            try:
                self.s3 = s3 if s3 is not None else S3(cfg["s3"], self.secrets, cfg["http_timeout_s"])
            except (S3Error, SecretError, OSError, ValueError) as e:
                self.s3_error = SCRUB(f"S3 storage is enabled but not usable: {e}")

    def save(self) -> None:
        if not self.dry_run:  # a dry run leaves no trace in the state
            save_json(self.state_path, self.state)

    # -- helpers
    def free(self) -> int:
        self.results.mkdir(parents=True, exist_ok=True)
        return self._free(self.results)

    def min_free(self) -> int:
        return int(float(self.cfg["min_free_gb"]) * GB)

    def reg(self, bid: int) -> dict:
        return self.registry.get(str(bid)) or {}

    def watched(self, b: dict) -> bool:
        if str(b["id"]) in self.registry:
            return True
        return bool(self.cfg["download_unregistered"]) and b["id"] >= int(self.cfg["min_batch_id"])

    def title(self, b: dict) -> str:
        r = self.reg(b["id"])
        s = f"BOINC batch {b['id']} ({b['name']}"
        if r.get("issue"):
            s += f", {r['issue']}"
        return s + ")"

    # -- main
    def run(self) -> int:
        rc = 0
        g = self.state["global"]
        try:
            batches = self.boinc.query_batches()
        except (BoincError, SecretError) as e:
            log(f"query_batches failed: {e}")
            g.setdefault("fail_since", self.now)
            if (self.now - g["fail_since"] >= self.cfg["boinc_fail_alert_hours"] * 3600
                    and due(g, "boinc_fail", self.cfg["realert_hours"], self.now)):
                self.notifier.notify("boinc_unreachable",
                                     f"boinc-fetcher: BOINC Central query fails since "
                                     f"{utc(g['fail_since'])}: {e}")
                mark(g, "boinc_fail", self.now)
            batches = None
            rc = 1
        if batches is not None:
            g.pop("fail_since", None)
            g.get("alerts", {}).pop("boinc_fail", None)
            g["last_ok_poll"] = self.now
            for b in batches:
                if self.watched(b):
                    try:
                        if not self.handle(b):
                            rc = 1
                    except Exception as e:  # noqa: BLE001 - one batch must not stop the others
                        rc = 1
                        msg = SCRUB(f"unexpected {type(e).__name__}: {e}")
                        log(f"batch {b['id']}: {msg}")
                        rec = self.state["batches"].setdefault(str(b["id"]), {})
                        if rec.get("last_unexpected") != msg or due(rec, "unexpected", self.cfg["realert_hours"], self.now):
                            self.notifier.notify("error", f"{self.title(b)}: boinc-fetcher error: {msg}",
                                                 self.reg(b["id"]).get("issue"))
                            mark(rec, "unexpected", self.now)
                            rec["last_unexpected"] = msg
                    # after every batch: a run killed later (timeout, reboot) loses nothing
                    self.notifier.flush()
                    self.save()
            self.check_registry_missing({b["id"] for b in batches})
            g["listed"] = batches  # what the status file shows while BOINC cannot be queried
            # every batch ever listed, so a retired one stays on the page (archive) with what BOINC said
            seen = self.state.setdefault("seen", {})
            for b in batches:
                seen[str(b["id"])] = dict({k: b.get(k) for k in SEEN_FIELDS}, last_seen=self.now)
        self.check_s3_config()
        self.maintain_local()
        self.check_disk()
        self.heartbeat()
        self.notifier.flush()
        self.state["last_run"] = self.now
        self.save()
        if not self.dry_run:
            try:
                self.write_status(batches)
            except Exception as e:  # noqa: BLE001 - the page is a convenience: never a reason to fail the run
                log(f"cannot write {self.results / STATUS_FILE}: {e}")
        return rc

    def check_s3_config(self) -> None:
        g = self.state["global"]
        if self.s3_error:
            if due(g, "s3_config", self.cfg["realert_hours"], self.now):
                self.notifier.notify("s3_failed", f"boinc-fetcher on {os.uname().nodename}: {self.s3_error}")
                mark(g, "s3_config", self.now)
        else:
            g.get("alerts", {}).pop("s3_config", None)

    def tar_path(self, sid: str) -> Path:
        return self.results / sid / f"batch_{sid}.tar"

    def maintain_local(self) -> None:
        """Local copies (MATH-541): copy to S3 what is not there yet; remove the tar of a batch
        downloaded more than local_keep_days ago once that is safe — it is in S3, or the registry
        marks it processed. One that is neither stays, and that is said (weekly)."""
        for sid, rec in sorted(self.state["batches"].items(), key=lambda kv: int(kv[0])):
            try:
                self.maintain_one(sid, rec)
            except Exception as e:  # noqa: BLE001 - one batch must not stop the run (status, heartbeat)
                msg = SCRUB(f"{type(e).__name__}: {e}")
                log(f"batch {sid}: local/S3 upkeep failed: {msg}")
                if due(rec, "upkeep", self.cfg["realert_hours"], self.now):
                    self.notifier.notify("error", f"BOINC batch {sid}: boinc-fetcher upkeep error: {msg}")
                    mark(rec, "upkeep", self.now)
            self.notifier.flush()
            self.save()

    def in_s3(self, rec: dict, tar: Path) -> bool:
        """The S3 copy is there and is this file: same size here, in the record and in S3 now (a
        changed bucket, prefix or a lifecycle rule would show)."""
        c = rec.get("s3")
        if float(self.cfg["s3"].get("lifecycle_days") or 0) > 0:
            return False  # the bucket deletes it within days: not a place to rely on
        if not c or self.s3 is None or tar.stat().st_size != c.get("bytes"):
            return False
        try:
            return self.s3.size(c["key"]) == c["bytes"]
        except S3Error as e:
            log(f"S3 check of {c.get('url')} failed: {e}")
            return False

    def maintain_one(self, sid: str, rec: dict) -> None:
        keep_days = float(self.cfg.get("local_keep_days") or 0)
        tar = self.tar_path(sid)
        if rec.get("s3_upload_started"):  # the run that copied it died (timeout, reboot)
            started = rec.pop("s3_upload_started")
            self.s3_failed(sid, rec, f"the copy started {utc(started)} was interrupted (run killed or timed out)")
        if rec.get("downloaded") and rec.get("s3"):
            self.expire_s3(sid, rec)
        if not rec.get("downloaded") or not tar.is_file():
            return
        if (self.s3 and not rec.get("s3") and not rec.get("s3_removed") and not self.dry_run
                and rec.get("s3_next", 0) <= self.now):
            self.upload_local(sid, rec, tar)
            self.notifier.flush()
            self.save()
        if keep_days <= 0 or self.now - rec["downloaded"] < keep_days * 86400:
            return
        r = self.reg(int(sid))
        processed = bool(r.get("processed"))
        if processed or self.in_s3(rec, tar):
            if self.dry_run:
                log(f"dry-run: batch {sid}: would remove the local copy {tar}")
                return
            tar.unlink(missing_ok=True)
            shutil.rmtree(tar.parent / "files", ignore_errors=True)  # an extract, if any
            rec["local_removed"] = self.now
            log(f"batch {sid}: local copy removed after {keep_days:g} days "
                f"({'processed' if processed else 'in S3'}); manifest.json kept")
        elif due(rec, "keep_expired", self.cfg["realert_hours"] * 7, self.now):
            self.notifier.notify("keep_expired",
                                 f"BOINC batch {sid} ({r.get('issue') or 'no issue'}) was downloaded "
                                 f"{(self.now - rec['downloaded']) / 86400:.0f} days ago and is kept: it is not "
                                 f"(verifiably) in S3 and not marked processed. Mark it \"processed\" in the "
                                 f"registry (then it is removed) or copy it elsewhere.", r.get("issue"))
            mark(rec, "keep_expired", self.now)

    def lifecycle(self, sid: str, rec: dict) -> None:
        """The bucket's own rule deletes the copy lifecycle_days after it was written (s3.at)."""
        days = float(self.cfg["s3"].get("lifecycle_days") or 0)
        c = rec["s3"]
        gone_at = c.get("at", rec["downloaded"]) + days * 86400
        r = self.reg(int(sid))
        if self.now >= gone_at:
            if self.s3 is None:
                return
            try:
                there = self.s3.size(c["key"]) is not None
            except S3Error as e:
                log(f"batch {sid}: S3 check failed: {e}")
                return
            if not there:
                log(f"batch {sid}: S3 copy {c.get('url')} expired by the bucket's rule")
                if not r.get("processed") and not self.tar_path(sid).is_file():
                    # the only copy of an unprocessed batch went (a run missed the warning, or none came)
                    self.notifier.notify("keep_expired",
                                         f"BOINC batch {sid} ({r.get('issue') or 'no issue'}): its only copy, "
                                         f"{c.get('url')}, was deleted by the bucket's {days:g}-day rule and the "
                                         f"batch is not marked processed. Fetch it again from BOINC while it is not "
                                         f"retired there (fetcher.py --retry {sid}).", r.get("issue"))
                rec["s3_removed"] = {"at": self.now, "url": c.get("url"), "by": "lifecycle"}
                rec.pop("s3", None)
                self.save()
            return
        # 3 days ahead: S3 counts from the start of a multipart upload, a few hours before s3.at
        if (self.now >= gone_at - 3 * 86400 and not r.get("processed") and not self.tar_path(sid).is_file()
                and not rec.get("lifecycle_warned")):
            self.notifier.notify("keep_expired",
                                 f"BOINC batch {sid} ({r.get('issue') or 'no issue'}): its only copy, {c.get('url')}, "
                                 f"is deleted by the bucket's {days:g}-day rule about {utc(gone_at)}, and it is not "
                                 f"marked processed. Take its results apart or copy it elsewhere before then.",
                                 r.get("issue"))
            rec["lifecycle_warned"] = self.now

    def expire_s3(self, sid: str, rec: dict) -> None:
        """The S3 copy goes s3.keep_days after the download, once the batch is processed (the
        registry says so): unprocessed, it may be the only copy left, so it stays, said weekly.
        With s3.lifecycle_days the bucket deletes it instead (lifecycle)."""
        if float(self.cfg["s3"].get("lifecycle_days") or 0) > 0:
            return self.lifecycle(sid, rec)
        days = float(self.cfg["s3"].get("keep_days") or 0)
        if days <= 0 or self.now - rec["downloaded"] < days * 86400:
            return
        r = self.reg(int(sid))
        if not r.get("processed"):
            if not self.tar_path(sid).is_file() and due(rec, "s3_keep_expired", self.cfg["realert_hours"] * 7, self.now):
                self.notifier.notify("keep_expired",
                                     f"BOINC batch {sid} ({r.get('issue') or 'no issue'}) is in S3 "
                                     f"({rec['s3'].get('url')}) for {(self.now - rec['downloaded']) / 86400:.0f} days "
                                     f"and is kept there: it is not marked processed. Mark it \"processed\" in the "
                                     f"registry once its results are taken apart (then it is deleted).", r.get("issue"))
                mark(rec, "s3_keep_expired", self.now)
            return
        if self.s3 is None or self.dry_run:
            if self.dry_run:
                log(f"dry-run: batch {sid}: would delete {rec['s3'].get('url')}")
            return
        if rec.get("s3_delete_next", 0) > self.now:
            return
        try:
            tar_key = rec["s3"]["key"]
            for key in (tar_key, tar_key.rsplit("/", 1)[0] + "/manifest.json"):
                self.s3.delete(key)
        except S3Error as e:
            # e.g. AccessDenied: a key that may write but not delete (a backup key). Daily, not every run.
            msg = SCRUB(str(e))
            rec["s3_delete_error"] = msg
            rec["s3_delete_next"] = self.now + 86400
            log(f"batch {sid}: deleting the S3 copy failed: {msg}; tried again in a day")
            if due(rec, "s3_delete", self.cfg["realert_hours"] * 7, self.now):
                self.notifier.notify("s3_failed", f"BOINC batch {sid} is processed and its S3 copy "
                                     f"{rec['s3'].get('url')} is due for deletion, but S3 refuses: {msg}. "
                                     f"The S3 key needs the right to delete under the prefix, or delete it by hand.",
                                     r.get("issue"))
                mark(rec, "s3_delete", self.now)
            return
        log(f"batch {sid}: S3 copy {rec['s3'].get('url')} deleted after {days:g} days (processed)")
        rec["s3_removed"] = {"at": self.now, "url": rec["s3"].get("url")}
        for k in ("s3", "s3_delete_error", "s3_delete_next"):
            rec.pop(k, None)
        rec.get("alerts", {}).pop("s3_keep_expired", None)
        rec.get("alerts", {}).pop("s3_delete", None)
        self.save()

    def s3_failed(self, sid: str, rec: dict, msg: str) -> None:
        rec["s3_error"] = msg
        rec["s3_next"] = self.now + float(self.cfg["s3"].get("retry_hours") or 6) * 3600
        log(f"batch {sid}: copy to S3 failed: {msg}")
        if due(rec, "s3_failed", self.cfg["realert_hours"], self.now):
            self.notifier.notify("s3_failed", f"BOINC batch {sid}: copy to S3 failed: {msg}. "
                                 f"The local copy stays; tried again after {utc(rec['s3_next'])}.",
                                 self.reg(int(sid)).get("issue"))
            mark(rec, "s3_failed", self.now)

    def upload_local(self, sid: str, rec: dict, tar: Path) -> bool:
        """Copy a verified local batch tar and its manifest to S3. The file must still be the one
        verified at download (sha256; post_collect gets it and could change it), and S3 must then
        hold that many bytes."""
        assert self.s3 is not None
        size = tar.stat().st_size
        key = self.s3.key(sid, tar.name)
        sink = self.s3.sink(key, size)
        rec["s3_upload_started"] = self.now
        self.save()
        done = False
        try:
            h = hashlib.sha256()
            with open(tar, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
                    sink.write(chunk)
            if rec.get("sha256") and h.hexdigest() != rec["sha256"]:
                raise S3Error(f"{tar} changed since it was verified (sha256 differs); not copied")
            sink.close()
            done = True
            got = self.s3.size(key)
            if got != size:
                raise S3Error(f"S3 has {got} bytes of {size} for {key}: the object there is wrong")
            man = tar.parent / "manifest.json"
            if man.is_file():
                self.s3.put(self.s3.key(sid, "manifest.json"), man.read_bytes(), "application/json")
        except (S3Error, OSError) as e:
            if not done:
                sink.abort()
            rec.pop("s3_upload_started", None)
            self.s3_failed(sid, rec, SCRUB(str(e)))
            return False
        except BaseException:
            if not done:
                sink.abort()
            rec.pop("s3_upload_started", None)
            rec["s3_next"] = self.now + float(self.cfg["s3"].get("retry_hours") or 6) * 3600
            raise
        rec.pop("s3_upload_started", None)
        rec["s3"] = {"key": key, "url": self.s3.url(key), "bytes": size, "at": self.now}
        for k in ("s3_error", "s3_next"):
            rec.pop(k, None)
        rec.get("alerts", {}).pop("s3_failed", None)
        log(f"batch {sid}: copied to {self.s3.url(key)}")
        return True

    def status(self, batches: list | None) -> dict:
        """What the tm monitor's BOINC page shows (MATH-541): every batch BOINC lists, with the
        registry's issue and note and what this service did with it. Registry batches BOINC no
        longer lists (retired) stay, from the state file. No secret is in any of these fields."""
        g = self.state["global"]
        listed = batches if batches is not None else g.get("listed")
        # no list at all yet (BOINC down since the first run): registry batches are "unknown", not retired
        absent = "not listed" if listed is not None else "unknown"
        listed = listed or []
        out, seen = [], set()

        def row(sid: str, b: dict) -> dict:
            r = self.reg(int(sid))
            rec = self.state["batches"].get(sid, {})
            path = rec.get("path")
            d = {k: b.get(k) for k in ("id", "name", "app_name", "state", "njobs", "nerror_jobs",
                                       "fraction_done", "create_time", "completion_time", "boinc_state")}
            d.update(registered=sid in self.registry, watched=self.watched({"id": int(sid)}),
                     issue=r.get("issue"), note=r.get("note"), processed=r.get("processed"),
                     expected_hours=r.get("expected_hours"),
                     downloaded=rec.get("downloaded"), files=rec.get("files"), bytes=rec.get("bytes"),
                     sha256=rec.get("sha256"), warnings=rec.get("warnings") or [],
                     local=bool(path) and Path(path).is_file(),
                     last_error=rec.get("last_error"), gave_up=rec.get("gave_up"),
                     attempts=rec.get("attempts"), post_collect_rc=rec.get("post_collect_rc"),
                     stored=rec.get("stored") or ("local" if rec.get("downloaded") else None),
                     s3=(rec.get("s3") or {}).get("url"), s3_error=rec.get("s3_error"),
                     local_removed=rec.get("local_removed"), needs_offload=rec.get("needs_offload"),
                     s3_removed=(rec.get("s3_removed") or {}).get("at"), s3_delete_error=rec.get("s3_delete_error"),
                     s3_removed_by=(rec.get("s3_removed") or {}).get("by"),
                     s3_expires=((rec.get("s3") or {}).get("at", rec.get("downloaded") or 0)
                                 + float(self.cfg["s3"].get("lifecycle_days") or 0) * 86400)
                     if rec.get("s3") and float(self.cfg["s3"].get("lifecycle_days") or 0) > 0 else None)
            return d

        for b in listed:
            sid = str(b["id"])
            seen.add(sid)
            out.append(row(sid, b))
        once = self.state.get("seen", {})
        for sid in sorted(set(self.registry) | set(once), key=int):
            if sid not in seen:
                rec = self.state["batches"].get(sid, {})
                b = dict(once.get(sid) or {"name": rec.get("name"), "njobs": rec.get("njobs"),
                                           "nerror_jobs": rec.get("nerror_jobs"),
                                           "fraction_done": rec.get("fraction_done")})
                # the last state BOINC gave stays as boinc_state: "aborted" then "not listed" is still aborted
                b.update(id=int(sid), state=absent, boinc_state=b.get("state"))
                out.append(row(sid, b))
        for d in out:
            d["archived"] = archived(d)
        out.sort(key=lambda d: -d["id"])
        return {"version": 1, "generated": self.now, "host": os.uname().nodename,
                "boinc_url": self.cfg["boinc_url"], "last_ok_poll": g.get("last_ok_poll"),
                "poll_failing_since": g.get("fail_since"), "free_bytes": g.get("free_bytes"),
                "local_keep_days": self.cfg.get("local_keep_days"),
                "s3": {"enabled": bool(self.cfg["s3"].get("enabled")), "ok": self.s3 is not None,
                       "error": self.s3_error, "keep_days": self.cfg["s3"].get("keep_days"),
                       "lifecycle_days": self.cfg["s3"].get("lifecycle_days")},
                "batches": out}

    def write_status(self, batches: list | None) -> None:
        """RESULTS/status.json, world-readable, replaced atomically; scrubbed like every log line."""
        self.results.mkdir(parents=True, exist_ok=True)
        path = self.results / STATUS_FILE
        tmp = path.with_name(path.name + ".tmp")
        # compact: the archive only grows, and tm-agent passes at most 4 MB on
        text = json.dumps(self.status(batches), sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        if len(text.encode()) > STATUS_WARN_BYTES:
            log(f"{path}: {len(text.encode())} bytes, near tm-agent's 4 MB limit: prune state 'seen' of old archived batches")
        tmp.write_text(SCRUB(text) + "\n", encoding="utf-8")
        tmp.chmod(0o644)
        os.replace(tmp, path)

    def check_registry_missing(self, seen: set) -> None:
        for sid, r in self.registry.items():
            bid = int(sid)
            rec = self.state["batches"].setdefault(sid, {})
            if bid not in seen and not rec.get("downloaded") and due(rec, "missing", self.cfg["realert_hours"] * 7, self.now):
                self.notifier.notify("missing", f"boinc-fetcher: registry batch {bid} ({r.get('issue')}) is not "
                                     f"listed by BOINC Central (retired or wrong id?) and was never downloaded.",
                                     r.get("issue"))
                mark(rec, "missing", self.now)

    def check_disk(self) -> None:
        g = self.state["global"]
        free = self.free()
        g["free_bytes"] = free
        if free < self.min_free():
            if due(g, "low_disk", self.cfg["low_disk_realert_hours"], self.now):
                self.notifier.notify("low_disk", f"boinc-fetcher on {os.uname().nodename}: low disk: "
                                     f"{human(free)} free under {self.results} "
                                     f"(threshold {self.cfg['min_free_gb']} GB).")
                mark(g, "low_disk", self.now)
        else:
            g.get("alerts", {}).pop("low_disk", None)

    def heartbeat(self) -> None:
        g = self.state["global"]
        url = self.cfg.get("heartbeat_url")
        if url and g.get("last_ok_poll") == self.now and not self.dry_run:
            try:
                with urllib.request.build_opener(NoRedirect).open(url, timeout=30) as r:
                    r.read()
            except Exception as e:  # noqa: BLE001
                log(SCRUB(f"heartbeat ping failed: {e}"))
        day = time.strftime("%Y-%m-%d", time.gmtime(self.now))
        hour = time.gmtime(self.now).tm_hour
        if g.get("heartbeat_day") == day or hour < int(self.cfg["heartbeat_hour_utc"]):
            return
        parts = []
        for sid, rec in sorted(self.state["batches"].items(), key=lambda kv: int(kv[0])):
            if rec.get("downloaded"):
                parts.append(f"{sid}: downloaded")
            elif rec.get("last_state"):
                parts.append(f"{sid}: {rec['last_state']} {rec.get('fraction_done', 0) * 100:.0f}%")
        self.notifier.notify("heartbeat",
                             f"boinc-fetcher on {os.uname().nodename} alive. Last good BOINC poll "
                             f"{utc(g.get('last_ok_poll'))}; free {human(g.get('free_bytes', 0))}. "
                             f"Batches: {', '.join(parts) or 'none'}.")
        g["heartbeat_day"] = day

    # -- one batch; returns False on a failure worth a non-zero exit
    def handle(self, b: dict) -> bool:
        sid = str(b["id"])
        r = self.reg(b["id"])
        issue = r.get("issue")
        rec = self.state["batches"].setdefault(sid, {})
        rec.update(last_state=b["state"], njobs=b["njobs"], nerror_jobs=b["nerror_jobs"],
                   fraction_done=b["fraction_done"], name=b["name"])
        realert = self.cfg["realert_hours"]

        thr = r.get("error_fraction_threshold")
        if thr is None:
            thr = self.cfg["error_fraction_threshold"]
        if b["njobs"] and b["nerror_jobs"] / b["njobs"] > thr:
            # first time; again when the count doubles, or after realert_hours if it grew at all
            last_n = rec.get("error_alert_n")
            nerr = b["nerror_jobs"]
            if (last_n is None or nerr >= 2 * last_n
                    or (nerr > last_n and due(rec, "error_fraction", realert, self.now))):
                self.notifier.notify("error_fraction",
                                     f"{self.title(b)}: {nerr} of {b['njobs']} jobs failed "
                                     f"({100 * nerr / b['njobs']:.1f}% > {100 * thr:.1f}%), "
                                     f"state {b['state']}.", issue)
                mark(rec, "error_fraction", self.now)
                rec["error_alert_n"] = nerr

        if b["state"] in ("init", "in_progress"):
            exp_h = r.get("expected_hours")
            if exp_h is None:
                exp_h = self.cfg["default_expected_hours"]
            limit = exp_h * self.cfg["long_running_factor"] * 3600
            if b["create_time"] and self.now - b["create_time"] > limit and due(rec, "long_running", realert, self.now):
                self.notifier.notify("long_running",
                                     f"{self.title(b)}: still {b['state']} after "
                                     f"{(self.now - b['create_time']) / 3600:.0f} h (expected {exp_h} h), "
                                     f"{100 * b['fraction_done']:.1f}% done, {b['nerror_jobs']} error jobs.", issue)
                mark(rec, "long_running", self.now)
            return True

        if b["state"] == "aborted":
            if not rec.get("aborted_notified") and sid in self.registry:
                self.notifier.notify("aborted", f"{self.title(b)} was aborted on BOINC.", issue)
                rec["aborted_notified"] = self.now
            return True

        if b["state"] != "complete" or rec.get("downloaded"):
            return True
        if rec.get("download_started"):
            # the previous run died while downloading (timeout, kill, reboot)
            rec.pop("download_started")
            if not self.dry_run:
                self.cleanup_part(b["id"])
            return self._fail(b, rec, issue, "download_failed",
                              "previous download was interrupted (run killed or timed out)")
        if rec.get("gave_up"):
            return True
        if rec.get("next_attempt", 0) > self.now:
            return True
        return self.download(b, rec, issue, r)

    def _fail(self, b: dict, rec: dict, issue, event: str, msg: str) -> bool:
        n = rec["attempts"] = rec.get("attempts", 0) + 1
        delay = min(self.cfg["retry_base_minutes"] * 60 * 2 ** (n - 1), self.cfg["retry_max_hours"] * 3600)
        rec["next_attempt"] = self.now + delay
        rec["last_error"] = msg
        log(f"batch {b['id']}: {event}: {msg}; attempt {n}, next {utc(rec['next_attempt'])}")
        if n >= self.cfg["max_attempts"]:
            rec["gave_up"] = self.now
            self.notifier.notify(event, f"{self.title(b)}: giving up after {n} attempts: {msg}. "
                                 f"Fix the cause, then: fetcher.py --retry {b['id']}", issue)
        elif n == 1 or due(rec, event, self.cfg["realert_hours"], self.now):
            self.notifier.notify(event, f"{self.title(b)}: {msg} (attempt {n}; next try {utc(rec['next_attempt'])}).",
                                 issue)
            mark(rec, event, self.now)
        return False

    def cleanup_part(self, bid: int) -> None:
        (self.results / str(bid) / f"batch_{bid}.tar.part").unlink(missing_ok=True)

    def download(self, b: dict, rec: dict, issue, r: dict) -> bool:
        bid = b["id"]
        bdir = self.results / str(bid)
        final = bdir / f"batch_{bid}.tar"
        part = bdir / f"batch_{bid}.tar.part"
        mult = 2 if self.cfg["extract"] else 1
        log(f"batch {bid}: complete, downloading")
        try:
            with self.boinc.open_batch_tar(bid) as resp:
                try:
                    size = int(resp.headers.get("Content-Length") or -1)
                except ValueError:
                    size = -1
                if size < 0:
                    return self._fail(b, rec, issue, "download_failed",
                                      "server sent no usable Content-Length; not downloading blind")
                free = self.free()
                need = size * mult + self.min_free()
                if free < need:
                    why = (f"needs {human(size * mult)} + {self.cfg['min_free_gb']} GB reserve, "
                           f"{human(free)} free under {self.results}")
                    if self.s3 is not None:  # too big for here: straight to S3, verified on the way
                        log(f"batch {bid}: low disk ({why}), streaming to S3")
                        return self.download_to_s3(b, rec, issue, r, resp, size)
                    # not counted as an attempt and no backoff: checked again on the next run.
                    # needs_offload: the status file (tm's BOINC page) shows it as waiting for storage
                    rec["last_error"] = "low disk: " + why
                    rec["needs_offload"] = {"since": rec.get("needs_offload", {}).get("since", self.now),
                                            "bytes": size}
                    log(f"batch {bid}: skipped, low disk: {why}")
                    if due(rec, "offload", self.cfg["low_disk_realert_hours"] * 4, self.now):
                        how = (f"S3 is enabled but not usable ({self.s3_error})" if self.s3_error
                               else "no S3 storage is configured (config.json \"s3\")")
                        self.notifier.notify("offload", f"{self.title(b)} is complete but NOT downloaded: not enough "
                                             f"disk on {os.uname().nodename} ({why}), and {how}. It must be "
                                             f"fetched to other storage — S3 or another host — before the batch "
                                             f"is retired on BOINC.", issue)
                        mark(rec, "offload", self.now)
                    return False
                if self.dry_run:
                    log(f"dry-run: batch {bid}: would download {human(size)} to {final}")
                    return True
                bdir.mkdir(parents=True, exist_ok=True)
                rec["download_started"] = self.now
                self.save()
                n = 0
                with open(part, "wb") as f:
                    while True:
                        chunk = resp.read(1 << 20)
                        if not chunk:
                            break
                        f.write(chunk)
                        n += len(chunk)
                rec.pop("download_started", None)
                if n != size:
                    part.unlink(missing_ok=True)
                    return self._fail(b, rec, issue, "download_failed",
                                      f"download truncated: {n} of {size} bytes")
        except (BoincError, SecretError, OSError) as e:
            rec.pop("download_started", None)
            part.unlink(missing_ok=True)
            return self._fail(b, rec, issue, "download_failed", SCRUB(f"download failed: {e}"))
        os.replace(part, final)

        v = verify_tar(final)
        expected = b["njobs"] - b["nerror_jobs"]
        v["njobs"], v["nerror_jobs"], v["expected_outputs"] = b["njobs"], b["nerror_jobs"], expected
        v["downloaded_at"] = utc(self.now)
        v["batch"] = b
        if not v["ok"]:
            for old in bdir.glob(f"batch_{bid}.tar.bad-*"):  # keep only the latest bad copy
                old.unlink(missing_ok=True)
            bad = final.with_name(final.name + f".bad-{int(self.now)}")
            os.replace(final, bad)
            return self._fail(b, rec, issue, "verify_failed",
                              f"archive check failed ({v['error'] or 'no non-empty files'}); kept as {bad.name}")
        warn = self.warnings(v, expected)
        if self.cfg["extract"]:
            try:
                safe_extract(final, bdir / "files")
                v["extracted_to"] = str(bdir / "files")
            except Exception as e:  # noqa: BLE001
                warn.append(f"extract failed: {e}")
        v["warnings"] = warn
        save_json(bdir / "manifest.json", v)
        rec.update(downloaded=self.now, path=str(final), bytes=v["bytes"], files=v["files"],
                   sha256=v["sha256"], warnings=warn, stored="local")
        for k in ("next_attempt", "last_error", "needs_offload", "s3", "s3_error", "s3_next",
                  "s3_removed", "local_removed", "s3_upload_started", "lifecycle_warned"):  # a new download: the old copies are not it
            rec.pop(k, None)
        self.save()  # a kill during post_collect must not look like an interrupted download
        where = str(final)
        if self.s3 is not None and self.upload_local(str(bid), rec, final):
            where += f" and {rec['s3']['url']}"
        self.save()
        self.announce(b, v, where, warn, issue)
        if r.get("post_collect"):
            self.post_collect(b, rec, issue, r["post_collect"], bdir, final)
        return True

    @staticmethod
    def warnings(v: dict, expected: int) -> list:
        warn = []
        if v["files"] < expected:
            warn.append(f"only {v['files']} files for {expected} successful jobs")
        if 0 < v["jobs_with_output"] < expected:
            warn.append(f"output files name {v['jobs_with_output']} distinct jobs, {expected} succeeded")
        if v["empty_files"]:
            warn.append(f"{v['empty_files']} empty files")
        return warn

    def announce(self, b: dict, v: dict, where: str, warn: list, issue) -> None:
        msg = (f"{self.title(b)} downloaded on {os.uname().nodename}: {where} ({human(v['bytes'])}, "
               f"{v['files']} files, {v['jobs_with_output']} jobs with output; "
               f"{b['nerror_jobs']} of {b['njobs']} jobs failed). Archive verified (sha256 {v['sha256'][:16]}…).")
        if warn:
            msg += " WARNING: " + "; ".join(warn) + "."
        self.notifier.notify("complete", msg, issue)
        self.notifier.flush()

    def download_to_s3(self, b: dict, rec: dict, issue, r: dict, resp, size: int) -> bool:
        """The batch tar straight from BOINC to S3, never on the local disk: hashed and checked as
        a tar while it passes; the upload is completed only if the check passed and the length is
        right, else aborted. post_collect does not run (there is no local file)."""
        assert self.s3 is not None
        bid = b["id"]
        if self.dry_run:
            log(f"dry-run: batch {bid}: would stream {human(size)} to S3")
            return True
        key = self.s3.key(bid, f"batch_{bid}.tar")
        sink = self.s3.sink(key, size)
        rec["download_started"] = self.now
        self.save()
        completed = False
        try:
            tee = TeeReader(resp, sink)
            v = verify_stream(tee)
            rec.pop("download_started", None)
            if tee.n != size:
                sink.abort()
                return self._fail(b, rec, issue, "download_failed", f"download truncated: {tee.n} of {size} bytes")
            if not v["ok"]:
                sink.abort()
                return self._fail(b, rec, issue, "verify_failed",
                                  f"archive check failed ({v['error'] or 'no non-empty files'}); S3 upload aborted")
            sink.close()
            completed = True
            got = self.s3.size(key)
            if got != size:
                raise S3Error(f"S3 has {got} bytes of {size} for {key}: the object there is wrong")
            expected = b["njobs"] - b["nerror_jobs"]
            warn = self.warnings(v, expected)
            v.update(njobs=b["njobs"], nerror_jobs=b["nerror_jobs"], expected_outputs=expected,
                     downloaded_at=utc(self.now), batch=b, warnings=warn, stored="s3", s3=self.s3.url(key))
            try:  # the tar is in S3 and checked: a failed manifest is a warning, not a failed download
                self.s3.put(self.s3.key(bid, "manifest.json"),
                            (json.dumps(v, indent=1, sort_keys=True) + "\n").encode(), "application/json")
            except S3Error as e:
                warn.append(SCRUB(f"manifest.json not stored in S3: {e}"))
        except S3Error as e:
            rec.pop("download_started", None)
            if not completed:
                sink.abort()
            # S3 does not work now: the batch is still not stored anywhere — say so as for no S3
            msg = SCRUB(f"streaming to S3 failed: {e}")
            rec["needs_offload"] = {"since": (rec.get("needs_offload") or {}).get("since", self.now), "bytes": size}
            if due(rec, "offload", self.cfg["low_disk_realert_hours"] * 4, self.now):
                self.notifier.notify("offload", f"{self.title(b)} is complete but NOT downloaded: not enough disk "
                                     f"on {os.uname().nodename} and S3 fails ({msg}). It must be fetched to other "
                                     f"storage before the batch is retired on BOINC.", issue)
                mark(rec, "offload", self.now)
            return self._fail(b, rec, issue, "download_failed", msg)
        except Exception as e:  # noqa: BLE001 - BOINC/network errors mid-stream: abort, count an attempt
            rec.pop("download_started", None)
            if not completed:
                sink.abort()
            return self._fail(b, rec, issue, "download_failed", SCRUB(f"streaming to S3 failed: {type(e).__name__}: {e}"))
        rec.update(downloaded=self.now, bytes=v["bytes"], files=v["files"], sha256=v["sha256"],
                   warnings=warn, stored="s3", s3={"key": key, "url": self.s3.url(key), "bytes": size, "at": self.now})
        for k in ("next_attempt", "last_error", "needs_offload", "path", "s3_error", "s3_next", "s3_removed",
                  "local_removed", "lifecycle_warned"):
            rec.pop(k, None)
        self.save()
        self.announce(b, v, f"{self.s3.url(key)} (streamed: not enough local disk)", warn, issue)
        return True

    def post_collect(self, b, rec, issue, cmd: str, bdir: Path, tar: Path) -> None:
        env = dict(os.environ, BATCH_ID=str(b["id"]), BATCH_DIR=str(bdir), BATCH_TAR=str(tar),
                   BATCH_ISSUE=issue or "")
        logf = bdir / "post_collect.log"
        try:
            with open(logf, "wb") as lf:
                p = subprocess.run(cmd, shell=True, cwd=bdir, env=env, stdout=lf, stderr=subprocess.STDOUT,
                                   timeout=self.cfg["post_collect_timeout_s"])
            rc = p.returncode
        except subprocess.TimeoutExpired:
            rc = "timeout"
        rec["post_collect_rc"] = rc
        self.notifier.notify("post_collect", f"{self.title(b)}: post_collect finished with {rc}; log {logf}", issue)


# ---------------------------------------------------------------- CLI


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", default=os.environ.get("BOINC_FETCHER_CONFIG", str(DEFAULT_CONFIG)))
    ap.add_argument("--min-free-gb", type=float, help="override min_free_gb (e.g. to test the low-disk alert)")
    ap.add_argument("--dry-run", action="store_true", help="query and check, but download and send nothing")
    ap.add_argument("--retry", type=int, metavar="BATCH", help="forget failures/give-up of BATCH and exit")
    ap.add_argument("--test-notify", action="store_true", help="send a test message through the enabled channels")
    ap.add_argument("--test-issue", help="with --test-notify: also comment on this issue (tracker channel)")
    ap.add_argument("--status",action="store_true", help="print the state file and exit")
    a = ap.parse_args(argv)
    cfg = load_config(Path(a.config).expanduser(), {"min_free_gb": a.min_free_gb})
    state_dir = Path(cfg["state_dir"]).expanduser()
    if a.status:
        print(json.dumps(load_json(state_dir / "state.json", {}), indent=1, sort_keys=True))
        return 0
    if os.geteuid() == 0:
        # files it would create (lock, state) would be root-owned and break the service
        log("refusing to run as root: use  runuser -u boinc-fetcher -- python3 -I " + sys.argv[0])
        return 2
    state_dir.mkdir(parents=True, exist_ok=True)
    fd = os.open(state_dir / "lock", os.O_RDWR | os.O_CREAT, 0o600)
    with os.fdopen(fd, "r+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log("another run holds the lock; exiting")
            return 0 if not (a.retry is not None or a.test_notify) else 2
        if a.retry is not None:
            st = load_json(state_dir / "state.json", {})
            rec = st.get("batches", {}).get(str(a.retry), {})
            for k in ("attempts", "next_attempt", "gave_up", "last_error", "downloaded", "alerts", "download_started",
                      "s3", "s3_error", "s3_next", "s3_removed", "local_removed", "s3_upload_started", "stored",
                      "needs_offload", "path", "lifecycle_warned"):
                rec.pop(k, None)
            save_json(state_dir / "state.json", st)
            log(f"batch {a.retry}: state reset; it is fetched again on the next run")
            return 0
        try:
            f = Fetcher(cfg, dry_run=a.dry_run)
        except Exception as e:  # noqa: BLE001 - e.g. a broken state/registry/config file
            crash_alert(cfg, state_dir, a.dry_run, f"boinc-fetcher cannot start: {type(e).__name__}: {e}")
            return 3
        if a.test_notify:
            # its own outbox: a test line that fails is not queued for retry
            n = Notifier(cfg, f.secrets, [], a.dry_run)
            n.notify("test", f"boinc-fetcher on {os.uname().nodename}: test notification.", a.test_issue)
            n.flush()
            return 0 if not n.outbox else 1
        try:
            return f.run()
        except Exception as e:  # noqa: BLE001
            crash_alert(cfg, state_dir, a.dry_run, f"boinc-fetcher run crashed: {type(e).__name__}: {e}")
            return 3


def crash_alert(cfg: dict, state_dir: Path, dry_run: bool, msg: str) -> None:
    """Notify about a crash outside the state file (which may be the broken part).

    Repeated at most every realert_hours for the same message.
    """
    msg = SCRUB(f"{msg} (on {os.uname().nodename})")
    log(msg)
    key = msg.split(":", 1)[0] + ":" + msg.split(":", 2)[1] if msg.count(":") >= 2 else msg
    mark_file = state_dir / "crash-alert.json"
    try:
        last = load_json(mark_file, {})
    except Exception:  # noqa: BLE001
        last = {}
    if last.get("key") == key and time.time() - last.get("t", 0) < cfg["realert_hours"] * 3600:
        return
    n = Notifier(cfg, Path(cfg["secrets_dir"]).expanduser(), [], dry_run)
    n.notify("error", msg)
    n.flush()
    if not dry_run:
        try:
            save_json(mark_file, {"key": key, "msg": msg, "t": time.time()})
        except OSError as e:
            log(f"cannot write {mark_file} ({e}); crash alerts are not rate-limited")


if __name__ == "__main__":
    sys.exit(main())

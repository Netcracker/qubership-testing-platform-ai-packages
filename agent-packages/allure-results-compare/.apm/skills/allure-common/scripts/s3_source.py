"""Read the runs of Allure results from a results tree on S3.

The source names a bucket and a key prefix, either as a URL (`s3://bucket/prefix/`,
`https://host/bucket/prefix/`) or as the parts. The module lists the runs of the tree
with ListObjectsV2, and materializes one run into a cache under the system temporary
directory, in the same layout as a local results tree, so that the rest of the package
works on the cache as it works on a local folder.

The published snapshot of a run comes first: when the run holds `snapshot.json`, the
cache receives the snapshot and the email JSON, and no raw file leaves S3. Without a
snapshot the cache receives the raw `*-result.json` files of that one run; with
allow_raw off, the raw files stay on S3 no matter what, which is what the listing of
the runs does. The raw files are waste once the snapshot exists, so `prune_raw_files`
deletes them from the cache.

The requests go out as plain HTTP, signed with AWS Signature Version 4, which the
module signs itself with `hmac` and `hashlib`: boto3 stays out, because the scripts of
the package use the standard library only. The credentials come from the environment
(`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and the optional `AWS_SESSION_TOKEN`), or
from `s3-credentials.json` next to the config; without any, the requests go unsigned,
which suits a public bucket. The credentials never reach the printed output. The
requests to S3 carry the header `x-amz-content-sha256` as well, which the generic
vectors of the AWS test suite leave out; the tests pass `service="service"` for them.

An error is one JSON object on stderr, `{"ok": false, "error": "<code>",
"message": "<text>"}`, printed by `allure_common.fail`, with exit status 1.

Python 3.9+, standard library only.
"""

import concurrent.futures
import hashlib
import hmac
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree
from datetime import datetime, timezone
from pathlib import Path

import allure_common as common

SERVICE = "s3"
REQUEST_TIMEOUT = 30
PAGE_SIZE = 1000
MAX_PAGES = 500
WORKERS = 8
SNAPSHOT_FILE = "snapshot.json"
EMAIL_FILE = "email-notification-results-generated.json"
RESULT_SUFFIX = "-result.json"

OPTIONS = ("source", "bucket", "prefix", "endpoint", "region")

ENV_ACCESS_KEY = "AWS_ACCESS_KEY_ID"
ENV_SECRET_KEY = "AWS_SECRET_ACCESS_KEY"
ENV_SESSION_TOKEN = "AWS_SESSION_TOKEN"
ENV_REGION = "AWS_REGION"
ENV_REGION_FALLBACK = "AWS_DEFAULT_REGION"
DEFAULT_REGION = "us-east-1"
CREDENTIALS_FILE = "s3-credentials.json"

EMPTY_BODY_SHA = hashlib.sha256(b"").hexdigest()


def progress(message):
    """Print one progress line on stderr, so that a run over the network is not silent."""
    print(f"S3: {message}", file=sys.stderr, flush=True)


class S3Source:
    """A results tree on S3: the bucket, the key prefix, the endpoint, and the region."""

    def __init__(self, bucket, prefix, endpoint, region):
        self.bucket = bucket
        self.prefix = prefix
        self.endpoint = endpoint
        self.region = region

    def identity(self):
        """Return the string that tells this source apart from every other one."""
        return f"{self.endpoint}|{self.bucket}|{self.prefix}"

    def display(self):
        """Return the source the way the user writes it, for the messages."""
        return f"s3://{self.bucket}/{self.prefix}" if self.prefix else f"s3://{self.bucket}"


def resolve_source(options, config):
    """Return the S3 source of the run tree, or None when the run tree is local.

    Options holds the string options `source`, `bucket`, `prefix`, `endpoint`, and
    `region` of the script; the config holds the same under S3_URL, S3_ENDPOINT, and
    S3_REGION. An option wins over its config key, and a config key wins over the
    environment and the built-in defaults. Without a source, the caller reads the local
    tree, as before.
    """
    url = (options.get("source") or "").strip()
    bucket = (options.get("bucket") or "").strip()
    prefix = (options.get("prefix") or "").strip()
    endpoint = (options.get("endpoint") or config.get(common.S3_ENDPOINT) or "").strip()
    region = (options.get("region") or config.get(common.S3_REGION) or "").strip()
    if not url and not bucket:  # the decomposed options win over the URL of the config
        url = (config.get(common.S3_URL) or "").strip()
    if not url and not bucket:
        return None
    source = source_from_url(url) if url else S3Source(bucket, _normalize_prefix(prefix), "", "")
    source.region = region or _env_region() or DEFAULT_REGION
    if endpoint:
        source.endpoint = _endpoint_of(endpoint)
    if not source.endpoint:
        source.endpoint = f"https://s3.{source.region}.amazonaws.com"
    return source


def source_from_url(url):
    """Return the source of a URL, `s3://bucket/prefix/` or `https://host/bucket/prefix/`."""
    parts = urllib.parse.urlparse(url)
    if parts.scheme == "s3":
        bucket, prefix, endpoint = parts.netloc, parts.path, ""
    elif parts.scheme in ("http", "https"):
        segments = [segment for segment in parts.path.split("/") if segment]
        if not segments:
            common.fail("s3_bad_source", f"The URL {url} names no bucket. Write https://host/bucket/prefix/.")
        bucket, prefix, endpoint = segments[0], "/".join(segments[1:]), f"{parts.scheme}://{parts.netloc}"
    else:
        common.fail(
            "s3_bad_source", f"The URL {url} has an unsupported scheme '{parts.scheme}'. Use s3:// or https://."
        )
    if not bucket:
        common.fail("s3_bad_source", f"The URL {url} names no bucket.")
    return S3Source(bucket, _normalize_prefix(prefix), endpoint, "")


def _normalize_prefix(prefix):
    """Return the key prefix with the leading slash gone and a trailing slash on."""
    prefix = prefix.strip("/")
    return f"{prefix}/" if prefix else ""


def _endpoint_of(endpoint):
    """Return the endpoint URL of the endpoint the user gave, with its path dropped."""
    parts = urllib.parse.urlparse(endpoint if "//" in endpoint else f"https://{endpoint}")
    if parts.scheme not in ("http", "https") or not parts.netloc:
        common.fail("s3_bad_source", f"The endpoint '{endpoint}' is not an HTTP URL.")
    return f"{parts.scheme}://{parts.netloc}"


def _env_region():
    """Return the region that the environment names, or an empty string."""
    for name in (ENV_REGION, ENV_REGION_FALLBACK):
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return ""


def load_credentials():
    """Return the S3 credentials, from the environment or the credentials file, or None.

    The environment holds the pair in AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY, and
    the optional session token in AWS_SESSION_TOKEN. Without them, the file
    s3-credentials.json next to the config holds the same three, under the keys
    access_key, secret_key, and session_token, which may also be named the way the
    environment names them. Without any credentials, the requests go unsigned, and None
    comes back.
    """
    access = os.environ.get(ENV_ACCESS_KEY, "").strip()
    secret = os.environ.get(ENV_SECRET_KEY, "").strip()
    token = os.environ.get(ENV_SESSION_TOKEN, "").strip()
    if access or secret:
        if not (access and secret):
            common.fail("s3_bad_source", f"{ENV_ACCESS_KEY} and {ENV_SECRET_KEY} must be set together.")
        return {"access_key": access, "secret_key": secret, "session_token": token}
    path = common.find_in_config_dir(CREDENTIALS_FILE)
    if path is None:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        common.fail("s3_bad_source", f"Cannot read the credentials file {path}: {exc}")
    access = (data.get("access_key") or data.get(ENV_ACCESS_KEY) or "").strip()
    secret = (data.get("secret_key") or data.get(ENV_SECRET_KEY) or "").strip()
    token = (data.get("session_token") or data.get(ENV_SESSION_TOKEN) or "").strip()
    if access and secret:
        return {"access_key": access, "secret_key": secret, "session_token": token}
    common.fail("s3_bad_source", f"The credentials file {path} needs access_key and secret_key.")


class Signer:  # pylint: disable=too-few-public-methods
    """The signer of an S3 request: the credentials, the region, and the request time."""

    def __init__(self, credentials, region, amz_date=None):
        self.credentials = credentials or {}
        self.region = region
        self.amz_date = amz_date or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    def headers(self, method, url, service=SERVICE):
        """Return the headers that sign the request, or an empty dict without credentials."""
        if not self.credentials.get("access_key") or not self.credentials.get("secret_key"):
            return {}
        parts = urllib.parse.urlparse(url)
        values = {"host": parts.netloc.lower(), "x-amz-date": self.amz_date}
        if service == SERVICE:  # the S3 service signs the payload hash header too
            values["x-amz-content-sha256"] = EMPTY_BODY_SHA
        token = self.credentials.get("session_token")
        if token:
            values["x-amz-security-token"] = token
        names = sorted(values)
        scope = f"{self.amz_date[:8]}/{self.region}/{service}/aws4_request"
        canonical = _canonical_request(method, parts, names, values)
        key = _signing_key(self.credentials["secret_key"], scope)
        text = _string_to_sign(canonical, self.amz_date, scope)
        signature = hmac.new(key, text.encode("utf-8"), hashlib.sha256).hexdigest()
        headers = {name: values[name] for name in names if name != "host"}
        headers["Authorization"] = (
            f"AWS4-HMAC-SHA256 Credential={self.credentials['access_key']}/{scope}, "
            f"SignedHeaders={';'.join(names)}, Signature={signature}"
        )
        return headers


def _canonical_request(method, parts, names, values):
    """Return the canonical request text of Signature Version 4 of the parsed URL."""
    canonical_headers = "".join(f"{name}:{values[name]}\n" for name in names)
    return "\n".join(
        [
            method.upper(),
            parts.path or "/",
            _canonical_query(parts.query),
            canonical_headers,
            ";".join(names),
            EMPTY_BODY_SHA,
        ]
    )


def _canonical_query(query):
    """Return the query of the URL sorted and encoded the way the signature wants."""
    pairs = urllib.parse.parse_qsl(query, keep_blank_values=True)
    return "&".join(
        f"{urllib.parse.quote(key, safe='')}={urllib.parse.quote(value, safe='')}" for key, value in sorted(pairs)
    )


def _string_to_sign(canonical, amz_date, scope):
    """Return the string that the signing key signs."""
    return "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical.encode("utf-8")).hexdigest()])


def _signing_key(secret_key, scope):
    """Return the signing key that Signature Version 4 derives from the scope."""
    date_stamp, region, service, _ = scope.split("/")
    key = _hmac(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    for part in (region, service, "aws4_request"):
        key = _hmac(key, part)
    return key


def _hmac(key, message):
    """Return the HMAC-SHA256 of the message under the key, as bytes."""
    return hmac.new(key, message.encode("utf-8"), hashlib.sha256).digest()


def _request(method, url, headers, missing_ok=False):
    """Return the body of the response, or fail with an S3 error; None when a 404 is welcome."""
    request = urllib.request.Request(url, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        detail = _error_detail_of(exc)
        if exc.code == 404:
            if missing_ok:
                return None
            common.fail("s3_not_found", f"S3 has no such bucket or key, for the request {url}: {detail}")
        if exc.code == 403:
            common.fail("s3_access_denied", f"S3 refused the request {url}: {detail}")
        common.fail(
            "s3_endpoint_unreachable",
            f"S3 answered the request {url} with the status {exc.code}: {detail}",
            status=exc.code,
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        common.fail("s3_endpoint_unreachable", f"The S3 endpoint did not answer the request {url}: {exc}")


def _error_detail_of(exc):
    """Return the message of an S3 error response, from its XML body when it has one."""
    try:
        root = xml.etree.ElementTree.fromstring(exc.read())
        texts = {_local_name(element): (element.text or "").strip() for element in root.iter()}
    except (OSError, SyntaxError, ValueError):
        return ""
    return ": ".join(texts.get(name, "") for name in ("Code", "Message") if texts.get(name))


def _listing(source, params):
    """Return (the keys, the common prefixes, the next token) of one page of a listing."""
    signer = Signer(load_credentials(), source.region)  # a page signs at its own time
    url = f"{source.endpoint}/{source.bucket}?{_query(params)}"
    root = _xml_of(_request("GET", url, signer.headers("GET", url)), "listing")
    keys = [
        child.text or ""
        for element in root.iter()
        if _local_name(element) == "Contents"
        for child in element
        if _local_name(child) == "Key"
    ]
    prefixes = [
        child.text or ""
        for element in root.iter()
        if _local_name(element) == "CommonPrefixes"
        for child in element
        if _local_name(child) == "Prefix"
    ]
    truncated = _text_of(root, "IsTruncated").lower() == "true"
    return keys, prefixes, _text_of(root, "NextContinuationToken") if truncated else ""


def list_keys(source, prefix=None):
    """Return the keys under the key prefix, sorted, one listing page at a time."""
    prefix = source.prefix if prefix is None else prefix
    keys, token = [], ""
    for _ in range(MAX_PAGES):
        page = {"list-type": "2", "prefix": prefix, "max-keys": str(PAGE_SIZE)}
        if token:
            page["continuation-token"] = token
        page_keys, _, token = _listing(source, page)
        keys += page_keys
        if not token:
            return sorted(keys)
    common.fail("s3_too_many_pages", f"The listing of {source.display()} holds more than {MAX_PAGES} pages of keys.")


def list_folders(source, prefix=None):
    """Return the sub-folders of the prefix, one level deep, sorted.

    The listing takes a delimiter, so that S3 folds the keys into the names of their
    folders and never names a file: a tree of thousands of keys costs a page per folder
    level, not a page per thousand files.
    """
    prefix = source.prefix if prefix is None else prefix
    folders, token = [], ""
    for _ in range(MAX_PAGES):
        page = {"list-type": "2", "prefix": prefix, "delimiter": "/", "max-keys": str(PAGE_SIZE)}
        if token:
            page["continuation-token"] = token
        _, page_folders, token = _listing(source, page)
        folders += page_folders
        if not token:
            return sorted(folder.removeprefix(prefix) for folder in folders if folder != prefix)
    common.fail("s3_too_many_pages", f"The listing of {source.display()} holds more than {MAX_PAGES} pages of folders.")


def _query(params):
    """Return the query string of a listing request, encoded and sorted."""
    return "&".join(
        f"{urllib.parse.quote(key, safe='')}={urllib.parse.quote(value, safe='')}"
        for key, value in sorted(params.items())
    )


def _xml_of(body, what):
    """Return the root of the S3 XML, or fail when the endpoint answered with none."""
    try:
        return xml.etree.ElementTree.fromstring(body)
    except SyntaxError as exc:
        common.fail("s3_endpoint_unreachable", f"The endpoint answered without the {what} of S3: {exc}")


def _text_of(root, name):
    """Return the text of the first element of the name in the S3 XML, or an empty string."""
    for element in root.iter():
        if _local_name(element) == name:
            return element.text or ""
    return ""


def _local_name(element):
    """Return the name of the XML element, with its namespace gone."""
    return element.tag.rsplit("}", 1)[-1]


def discover_runs(source, prefix=None):
    """Return the run ids of the results tree, sorted from the oldest to the newest.

    The runs are the day folders and the time folders, taken as the folders of the
    prefix. The days come in one listing, and the time folders of the days are listed
    in parallel, so a tree of a hundred days costs seconds, not minutes. An error of a
    listing comes back out of the pool and fails the script the usual way.
    """
    prefix = source.prefix if prefix is None else prefix
    days = [day for day in list_folders(source, prefix) if common.DAY_DIR.match(day.rstrip("/"))]
    progress(f"listing the runs of {source.display()}: {len(days)} days of runs...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        times = pool.map(list_folders, [source] * len(days), [prefix + day for day in days])
        runs = [
            f"{day.rstrip('/')}/{time_dir.rstrip('/')}"
            for day, day_times in zip(days, times)
            for time_dir in day_times
            if common.TIME_DIR.match(time_dir.rstrip("/"))
        ]
    progress(f"{len(runs)} runs found.")
    return runs


def resolved_source(options, config, override_dir):
    """Return the S3 source for a script, or None for the local tree.

    Options holds the source options of the script by the names of OPTIONS, config the
    same under the S3_ keys. An explicit local folder of `override_dir` wins over the
    source of the config; an explicit source together with a local folder is an error.

    Without an explicit source, the current one is SOURCE of the config: `s3` reads
    S3_URL, `local` reads RESULTS_DIR. When SOURCE is empty, the one source the config
    holds is the current one; when the config holds both and names no current source,
    the script refuses to pick, and the user says which one to read.
    """
    if options.get("source") or options.get("bucket"):
        if override_dir:
            common.fail("s3_bad_source", "Give either a local folder (--dir) or an S3 source, not both.")
        return resolve_source(options, config)
    if override_dir:
        return None
    source_setting = (config.get(common.SOURCE) or "").strip().lower()
    s3_url = (config.get(common.S3_URL) or "").strip()
    results_dir = (config.get(common.RESULTS_DIR) or "").strip()
    if source_setting and source_setting not in ("local", "s3"):
        common.fail(
            "bad_argument",
            f"SOURCE must be 'local' or 's3', not '{source_setting}'. Set it with /allure-config.",
        )
    if source_setting == "s3":
        if not s3_url:
            common.fail(
                "s3_bad_source", "SOURCE=s3, but S3_URL of the config is empty. Set S3_URL with /allure-config."
            )
        return resolve_source({"source": s3_url}, config)
    if source_setting == "local":
        return None
    if results_dir and s3_url:
        common.fail(
            "source_ambiguous",
            "The config holds both RESULTS_DIR and S3_URL, and SOURCE names no current one. "
            "Say which source to read: pass source= for S3 or dir= for the local tree, "
            "or set SOURCE=local or SOURCE=s3 with /allure-config.",
        )
    if s3_url:
        return resolve_source({"source": s3_url}, config)
    return None


def resolved_runs(options, config, override_dir):
    """Return (the source or None, the run ids, the place they come from, the local base or None).

    The runs come from the S3 source when there is one, else from the local tree: the
    results folder of the config or of `override_dir`, and its run folders. The place
    is what a script shows as the origin of the runs.
    """
    source = resolved_source(options, config, override_dir)
    if source is not None:
        return source, discover_runs(source), source.display(), None
    base = common.results_dir(config, override_dir)
    return None, common.discover_runs(base), override_dir or str(base), base


def cache_root(source):
    """Return the cache folder of the source, and mark it with the source URL."""
    root = Path(tempfile.gettempdir()) / "allure-results-compare" / "cache" / _source_slug(source)
    try:
        root.mkdir(parents=True, exist_ok=True)
        marker = root / "source.txt"
        if not marker.is_file():
            marker.write_text(source.display() + "\n", encoding="utf-8")
    except OSError as exc:
        common.fail("cache_unwritable", f"Cannot use the cache folder {root}: {exc}")
    return root


def _source_slug(source):
    """Return the folder name of the source in the cache: its bucket and prefix, with a hash."""
    text = re.sub(r"[^a-z0-9.-]+", "-", f"{source.bucket}-{source.prefix or 'root'}".lower()).strip("-")
    digest = hashlib.sha256(source.identity().encode("utf-8")).hexdigest()[:10]
    return f"{text[:48]}-{digest}"


def materialize_run(source, run_id, use_published=True):
    """Return the local folder of the Allure results of the run, in the cache.

    The published snapshot of the run comes first: when the run holds snapshot.json,
    the cache receives the snapshot and the email JSON, and no raw file. Without a
    snapshot, the cache receives the raw *-result.json files and the email JSON. With
    use_published off, the published snapshot is ignored, and the raw files come even
    when the run holds one, which is what a caller does after an unusable snapshot.
    This is the path of a comparison; the counts of a listing take materialize_counts,
    which never asks for the raw files. Nothing is downloaded twice: the files stay in
    the cache until the user clears it.
    """
    day, time_dir = run_id.split("/")
    results_dir = cache_root(source) / day / time_dir / "allure-results"
    try:
        results_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        common.fail("cache_unwritable", f"Cannot use the cache folder {results_dir}: {exc}")
    if use_published and (results_dir / SNAPSHOT_FILE).is_file():
        return results_dir
    progress(f"taking the run {run_id} from {source.display()}...")
    key_prefix = f"{source.prefix}{day}/{time_dir}/allure-results/"
    names = [key.removeprefix(key_prefix) for key in list_keys(source, key_prefix) if key.startswith(key_prefix)]
    signer = Signer(load_credentials(), source.region)
    if use_published and SNAPSHOT_FILE in names:
        _download(source, key_prefix + SNAPSHOT_FILE, results_dir / SNAPSHOT_FILE, signer)
        if EMAIL_FILE in names:
            _download(source, key_prefix + EMAIL_FILE, results_dir / EMAIL_FILE, signer)
        return results_dir
    if EMAIL_FILE in names:
        _download(source, key_prefix + EMAIL_FILE, results_dir / EMAIL_FILE, signer)
    wanted = [name for name in names if name.endswith(RESULT_SUFFIX)]
    if not wanted and not (results_dir / EMAIL_FILE).is_file():
        common.fail("s3_not_found", f"The run {run_id} holds no Allure results on {source.display()}.")
    progress(f"downloading {len(wanted)} files of the run {run_id}...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
        downloads = [
            pool.submit(_download, source, key_prefix + name, results_dir / name, signer) for name in sorted(wanted)
        ]
        for download in downloads:
            download.result()
    return results_dir


def materialize_counts(source, run_id):
    """Return the local folder that holds the counts of the run, in the cache.

    The counts of a listing come from the snapshot of the run, else from its email
    JSON, and nothing else: the two small files are taken by their exact keys, so a run
    that holds neither costs no listing at all, and a raw *-result.json file is never
    downloaded for a listing. The files stay in the cache, so a second call takes
    nothing from S3.
    """
    day, time_dir = run_id.split("/")
    results_dir = cache_root(source) / day / time_dir / "allure-results"
    try:
        results_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        common.fail("cache_unwritable", f"Cannot use the cache folder {results_dir}: {exc}")
    if (results_dir / SNAPSHOT_FILE).is_file() or (results_dir / EMAIL_FILE).is_file():
        return results_dir
    key_prefix = f"{source.prefix}{day}/{time_dir}/allure-results/"
    signer = Signer(load_credentials(), source.region)
    for name in (SNAPSHOT_FILE, EMAIL_FILE):
        url = _object_url(source, key_prefix + name)
        body = _request("GET", url, signer.headers("GET", url), missing_ok=True)
        if body is not None:
            _write_cached(results_dir / name, body)
            return results_dir
    return results_dir


def _object_url(source, key):
    """Return the URL of one object of the bucket."""
    return f"{source.endpoint}/{source.bucket}/{urllib.parse.quote(key, safe='/')}"


def _write_cached(destination, body):
    """Write one downloaded file into the cache folder, or fail with cache_unwritable."""
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(body)
    except OSError as exc:
        common.fail("cache_unwritable", f"Cannot write the cached file {destination}: {exc}")


def _download(source, key, destination, signer):
    """Download one object of the bucket into the cache folder."""
    url = _object_url(source, key)
    _write_cached(destination, _request("GET", url, signer.headers("GET", url)))


def write_cache_snapshot(results_dir, snapshot):
    """Write the snapshot of the run into the cache, as the published form of the run."""
    try:
        results_dir.mkdir(parents=True, exist_ok=True)
        path = results_dir / SNAPSHOT_FILE
        path.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except OSError as exc:
        common.fail("cache_unwritable", f"Cannot write the cached snapshot {results_dir / SNAPSHOT_FILE}: {exc}")


def prune_raw_files(results_dir):
    """Delete the raw *-result.json files of the cached run, and return their count."""
    count = 0
    for path in sorted(results_dir.glob(f"*{RESULT_SUFFIX}")):
        try:
            path.unlink()
        except OSError as exc:
            common.fail("cache_unwritable", f"Cannot delete the cached file {path}: {exc}")
        count += 1
    return count

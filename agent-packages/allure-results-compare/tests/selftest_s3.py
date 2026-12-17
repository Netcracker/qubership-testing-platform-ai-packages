"""Self-test of the S3 source of the allure-results-compare package.

Run: python tests/selftest.py (this module is imported there), or this file alone.

A fake S3 endpoint (an HTTP server in a thread) serves a small results tree from
memory. The tests check the parsing of the source, the AWS Signature Version 4
signing against the published vectors of the AWS test suite, the paging of the
listing, the discovery of the runs from the keys, the materialization of a run into
the cache (the raw files, and the published snapshot first), the reuse of the cache,
the absence of raw downloads for a listing, and the errors: a refused request, a
missing bucket, and a run without results.

Requires Python 3.9 or later.
"""

import contextlib
import http.server
import importlib
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.parse
import uuid
from pathlib import Path
from xml.sax.saxutils import escape

sys.dont_write_bytecode = True  # keep __pycache__ out of the package
SKILLS = Path(__file__).resolve().parents[1] / ".apm" / "skills"
sys.path.insert(0, str(SKILLS / "allure-common" / "scripts"))
common = importlib.import_module("allure_common")
s3_source = importlib.import_module("s3_source")

XML_HEAD = '<?xml version="1.0" encoding="UTF-8"?>'
XMLNS = 'xmlns="http://s3.amazonaws.com/doc/2006-03-01/"'
SECRET_KEY = "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY"

ENV_VARS = (
    s3_source.ENV_ACCESS_KEY,
    s3_source.ENV_SECRET_KEY,
    s3_source.ENV_SESSION_TOKEN,
    s3_source.ENV_REGION,
    s3_source.ENV_REGION_FALLBACK,
)

PREFIX = "Results/"
RUN_1 = "2027-01-01/01-00-00"
RUN_2 = "2027-01-02/02-30-00"
RUN_3 = "2027-01-03/03-00-00"
RUN_NONE = "2027-01-04/04-00-00"


def _items_of(store, prefix, delimiter):
    """Return the (item, is_folder) entries of a listing; a delimiter folds the keys into folders."""
    keys = sorted(key for key in store if key.startswith(prefix))
    if not delimiter:
        return [(key, False) for key in keys]
    folders, flat = set(), []
    for key in keys:
        rest = key.removeprefix(prefix)
        cut = rest.find(delimiter)
        if cut == -1:
            flat.append(key)
        else:
            folders.add(prefix + rest[: cut + 1])
    items = [(item, True) for item in sorted(folders) if item != prefix]
    items += [(key, False) for key in flat]
    items.sort()
    return items


def start_s3(store, bucket, page_size=1000, status=200):
    """Start a fake S3 endpoint that serves the store, and return (endpoint, server, handler)."""

    class Handler(http.server.BaseHTTPRequestHandler):
        """One request of the fake S3 endpoint: a listing page or an object."""

        def do_GET(self):  # pylint: disable=invalid-name
            """Serve a listing page or an object of the store, and record the request."""
            parts = urllib.parse.urlparse(self.path)
            query = {
                key: values[0] for key, values in urllib.parse.parse_qs(parts.query, keep_blank_values=True).items()
            }
            headers = {name.lower(): value for name, value in self.headers.items()}
            Handler.requests.append({"path": parts.path, "query": query, "headers": headers})
            if Handler.status != 200:
                self._respond(
                    Handler.status, f"{XML_HEAD}<Error><Code>AccessDenied</Code><Message>refused</Message></Error>"
                )
            elif query.get("list-type") == "2":
                self._list(query)
            else:
                self._object(parts.path)

        def _list(self, query):
            """Return one page of the listing: the keys, or the folders when a delimiter is set."""
            items = _items_of(Handler.store, query.get("prefix", ""), query.get("delimiter"))
            start = int(query["continuation-token"]) if query.get("continuation-token") else 0
            stop = start + Handler.page_size
            page = items[start:stop]
            truncated = stop < len(items)
            contents = "".join(
                f"<Contents><Key>{escape(key)}</Key></Contents>" for key, is_folder in page if not is_folder
            )
            prefixes = "".join(
                f"<CommonPrefixes><Prefix>{escape(item)}</Prefix></CommonPrefixes>"
                for item, is_folder in page
                if is_folder
            )
            marker = f"<NextContinuationToken>{stop}</NextContinuationToken>" if truncated else ""
            body = (
                f"{XML_HEAD}<ListBucketResult {XMLNS}>{contents}{prefixes}"
                f"<IsTruncated>{str(truncated).lower()}</IsTruncated>{marker}</ListBucketResult>"
            )
            self._respond(200, body)

        def _object(self, path):
            """Return the object of the key in the path, or a NoSuchKey error."""
            mark = f"/{Handler.bucket}/"
            key = urllib.parse.unquote(path.removeprefix(mark)) if path.startswith(mark) else ""
            if key in Handler.store:
                self._respond(200, Handler.store[key])
            else:
                self._respond(404, f"{XML_HEAD}<Error><Code>NoSuchKey</Code><Message>no key</Message></Error>")

        def _respond(self, status, body):
            data = body if isinstance(body, bytes) else body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/xml")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass  # keep the test output quiet

    Handler.store = dict(store)
    Handler.bucket = bucket
    Handler.page_size = page_size
    Handler.status = status
    Handler.requests = []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_address[1]}", server, Handler


def make_store():
    """Return the keys and the bodies of a small results tree, the way S3 holds them."""
    results = json.dumps({"name": "Test 01", "fullName": "Tests.Suite.Test 01", "status": "passed"}).encode("utf-8")
    email = json.dumps({"test_results": {"total_count": 2, "passed_count": 2, "pass_rate": 100.0}}).encode("utf-8")
    snapshot = json.dumps({"schema": "run-snapshot/v1", "run_id": RUN_3, "aggregate": {}, "testcases": {}}).encode(
        "utf-8"
    )
    return {
        f"{PREFIX}{RUN_1}/allure-results/alpha-result.json": results,
        f"{PREFIX}{RUN_1}/allure-results/beta-result.json": results,
        f"{PREFIX}{RUN_1}/allure-results/{s3_source.EMAIL_FILE}": email,
        f"{PREFIX}{RUN_2}/allure-results/one-result.json": results,
        f"{PREFIX}{RUN_3}/allure-results/{s3_source.SNAPSHOT_FILE}": snapshot,
        f"{PREFIX}notes.txt": b"not a run",
        f"Other/{RUN_1}/allure-results/x-result.json": results,
    }


class S3Test(unittest.TestCase):
    """The base of the S3 tests: the AWS environment variables hidden."""

    def setUp(self):
        """Hide the AWS variables, so that a test controls the credentials itself."""
        self.saved = {name: os.environ.pop(name, None) for name in ENV_VARS}

    def tearDown(self):
        """Put the AWS variables back."""
        for name, value in self.saved.items():
            if value is not None:
                os.environ[name] = value
            else:
                os.environ.pop(name, None)

    def assert_fails(self, function, *args, **kwargs):
        """Run the failing call, and return the error object that it printed."""
        stderr = io.StringIO()
        with self.assertRaises(SystemExit) as raised, contextlib.redirect_stderr(stderr):
            function(*args, **kwargs)
        self.assertEqual(raised.exception.code, 1)
        return json.loads(stderr.getvalue().strip().splitlines()[-1])


class TestS3Source(S3Test):
    """The parsing of the source, and the credentials."""

    def test_resolves_an_s3_url(self):
        """An s3:// URL gives the bucket and the prefix, with the AWS endpoint and region."""
        source = s3_source.resolve_source({"source": "s3://my-bucket/Results/"}, {})
        self.assertEqual(source.bucket, "my-bucket")
        self.assertEqual(source.prefix, "Results/")
        self.assertEqual(source.region, "us-east-1")
        self.assertEqual(source.endpoint, "https://s3.us-east-1.amazonaws.com")

    def test_resolves_an_https_url(self):
        """An https:// URL is path-style: the bucket and the prefix come from its path."""
        source = s3_source.resolve_source({"source": "http://127.0.0.1:9000/my-bucket/Runs"}, {})
        self.assertEqual(source.bucket, "my-bucket")
        self.assertEqual(source.prefix, "Runs/")
        self.assertEqual(source.endpoint, "http://127.0.0.1:9000")

    def test_the_options_win_over_the_config(self):
        """An option replaces its config key, and the config fills what the options leave."""
        config = {common.S3_URL: "s3://cfg-bucket/cfg/", common.S3_REGION: "eu-west-1"}
        source = s3_source.resolve_source({"bucket": "arg-bucket", "region": "ap-south-1"}, config)
        self.assertEqual(source.bucket, "arg-bucket")
        self.assertEqual(source.region, "ap-south-1")
        self.assertEqual(source.endpoint, "https://s3.ap-south-1.amazonaws.com")
        source = s3_source.resolve_source({}, config)
        self.assertEqual(source.bucket, "cfg-bucket")
        self.assertEqual(source.prefix, "cfg/")
        self.assertEqual(source.region, "eu-west-1")

    def test_a_region_comes_from_the_environment(self):
        """Without a region in the options or the config, the environment names it."""
        os.environ[s3_source.ENV_REGION] = "eu-central-1"
        source = s3_source.resolve_source({"bucket": "my-bucket"}, {})
        self.assertEqual(source.region, "eu-central-1")

    def test_fails_on_an_unsupported_scheme(self):
        """A source URL of another scheme is an error."""
        error = self.assert_fails(s3_source.resolve_source, {"source": "ftp://bucket/x/"}, {})
        self.assertEqual(error["error"], "s3_bad_source")

    def test_a_lone_access_key_is_an_error(self):
        """An access key without the secret key is an error, not an unsigned request."""
        os.environ[s3_source.ENV_ACCESS_KEY] = "AKIDEXAMPLE"
        error = self.assert_fails(s3_source.load_credentials)
        self.assertEqual(error["error"], "s3_bad_source")

    def test_credentials_come_from_the_file(self):
        """Without the environment, the credentials file next to the config holds the pair."""
        here = Path.cwd()
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        self.addCleanup(os.chdir, here)
        os.chdir(folder)
        path = Path(folder) / common.CONFIG_DIR / s3_source.CREDENTIALS_FILE
        path.parent.mkdir()
        path.write_text(json.dumps({"access_key": "file-ak", "secret_key": "file-sk"}), encoding="utf-8")
        credentials = s3_source.load_credentials()
        self.assertEqual(credentials["access_key"], "file-ak")
        self.assertEqual(credentials["secret_key"], "file-sk")
        self.assertEqual(credentials.get("session_token"), "")

    def test_credentials_file_accepts_the_aws_names(self):
        """A file that names the keys the way the environment names them holds the pair too."""
        here = Path.cwd()
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        self.addCleanup(os.chdir, here)
        os.chdir(folder)
        path = Path(folder) / common.CONFIG_DIR / s3_source.CREDENTIALS_FILE
        path.parent.mkdir()
        path.write_text(
            json.dumps({"AWS_ACCESS_KEY_ID": "aws-ak", "AWS_SECRET_ACCESS_KEY": "aws-sk"}), encoding="utf-8"
        )
        credentials = s3_source.load_credentials()
        self.assertEqual(credentials["access_key"], "aws-ak")
        self.assertEqual(credentials["secret_key"], "aws-sk")

    def test_without_credentials_the_credentials_are_none(self):
        """No environment and no file means unsigned requests, and None comes back."""
        self.assertIsNone(s3_source.load_credentials())


class TestS3Signing(S3Test):
    """The signing of the requests, against the vectors of the AWS test suite."""

    def sign(self, url):
        """Return the Authorization header of the GET of the URL, in the suite setting."""
        credentials = {"access_key": "AKIDEXAMPLE", "secret_key": SECRET_KEY}
        signer = s3_source.Signer(credentials, "us-east-1", amz_date="20150830T123600Z")
        return signer.headers("GET", url, service="service")["Authorization"]

    def test_signs_the_get_vanilla_vector_of_aws(self):
        """The GET without a query signs to the published Authorization of get-vanilla."""
        expected = (
            "AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/20150830/us-east-1/service/aws4_request, "
            "SignedHeaders=host;x-amz-date, "
            "Signature=5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31"
        )
        self.assertEqual(self.sign("https://example.amazonaws.com/"), expected)

    def test_signs_the_sorted_query_vector_of_aws(self):
        """The canonical query sorts its parameters, as get-vanilla-query-order-key-case wants."""
        expected = (
            "AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/20150830/us-east-1/service/aws4_request, "
            "SignedHeaders=host;x-amz-date, "
            "Signature=b97d918cfa904a5beff61c982a1b6f458b799221646efd99d3219ec94cdf2500"
        )
        self.assertEqual(self.sign("https://example.amazonaws.com/?Param2=value2&Param1=value1"), expected)

    def test_the_session_token_is_a_signed_header(self):
        """A session token goes into x-amz-security-token and into the signed headers."""
        credentials = {"access_key": "AKIDEXAMPLE", "secret_key": SECRET_KEY, "session_token": "TOKEN"}
        signer = s3_source.Signer(credentials, "us-east-1", amz_date="20150830T123600Z")
        headers = signer.headers("GET", "https://example.amazonaws.com/", service="service")
        self.assertEqual(headers["x-amz-security-token"], "TOKEN")
        self.assertIn("SignedHeaders=host;x-amz-date;x-amz-security-token", headers["Authorization"])


class TestS3Server(S3Test):
    """The listing and the cache, against a fake S3 endpoint."""

    def setUp(self):
        """Start the fake S3 endpoint with a small results tree."""
        super().setUp()
        self.bucket = f"bucket-{uuid.uuid4().hex[:8]}"
        self.endpoint, self.server, self.handler = start_s3(make_store(), bucket=self.bucket)
        self.source = s3_source.S3Source(self.bucket, PREFIX, self.endpoint, "us-east-1")
        self.addCleanup(self.server.shutdown)

    def tearDown(self):
        """Remove the cache folder of the source, and the AWS variables."""
        shutil.rmtree(s3_source.cache_root(self.source), ignore_errors=True)
        super().tearDown()

    def test_lists_the_keys_page_by_page(self):
        """A listing walks the pages of the endpoint, one continuation token after another."""
        endpoint, _, handler = start_s3(make_store(), bucket=self.bucket, page_size=3)
        source = s3_source.S3Source(self.bucket, PREFIX, endpoint, "us-east-1")
        keys = s3_source.list_keys(source)
        self.assertEqual(len(keys), 6)
        self.assertEqual([request["query"]["continuation-token"] for request in handler.requests[1:]], ["3"])
        self.assertEqual(keys[0], f"{PREFIX}{RUN_1}/allure-results/alpha-result.json")

    def test_discovers_the_runs(self):
        """The runs come from the keys under the prefix, sorted, without the stray keys."""
        self.assertEqual(
            s3_source.discover_runs(self.source),
            ["2027-01-01/01-00-00", "2027-01-02/02-30-00", "2027-01-03/03-00-00"],
        )

    def test_discovers_many_runs_in_parallel(self):
        """Thirty days of runs come out sorted, listed against a server that takes concurrent requests."""
        store = {}
        for day in range(1, 31):
            store[f"{PREFIX}2027-01-{day:02d}/09-00-00/allure-results/one-result.json"] = b"{}"
        endpoint, server, _ = start_s3(store, bucket=self.bucket)
        self.addCleanup(server.shutdown)
        source = s3_source.S3Source(self.bucket, PREFIX, endpoint, "us-east-1")
        self.assertEqual(
            s3_source.discover_runs(source),
            [f"2027-01-{day:02d}/09-00-00" for day in range(1, 31)],
        )

    def test_materializes_the_raw_files(self):
        """A run without a snapshot puts its raw files and its email JSON into the cache."""
        directory = s3_source.materialize_run(self.source, RUN_1)
        names = sorted(path.name for path in directory.iterdir())
        self.assertEqual(names, ["alpha-result.json", "beta-result.json", s3_source.EMAIL_FILE])
        self.assertFalse((directory / s3_source.SNAPSHOT_FILE).is_file())

    def test_materializes_the_published_snapshot(self):
        """A run with a published snapshot takes the snapshot alone: no raw file leaves S3."""
        directory = s3_source.materialize_run(self.source, RUN_3)
        self.assertEqual(sorted(path.name for path in directory.iterdir()), [s3_source.SNAPSHOT_FILE])
        self.assertFalse(any(request["path"].endswith(s3_source.RESULT_SUFFIX) for request in self.handler.requests))

    def test_a_cached_snapshot_stops_the_downloads(self):
        """A second materialization of the same run downloads nothing again."""
        s3_source.materialize_run(self.source, RUN_3)
        after_first = len(self.handler.requests)
        directory = s3_source.materialize_run(self.source, RUN_3)
        self.assertEqual(len(self.handler.requests), after_first)
        self.assertTrue((directory / s3_source.SNAPSHOT_FILE).is_file())

    def test_the_counts_cost_two_direct_gets(self):
        """The counts of a listing come from the two exact keys, with no listing and no raw file."""
        directory = s3_source.materialize_counts(self.source, RUN_1)
        self.assertEqual(sorted(path.name for path in directory.iterdir()), [s3_source.EMAIL_FILE])
        self.assertFalse(any("list-type" in request["query"] for request in self.handler.requests))
        self.assertFalse(any(request["path"].endswith(s3_source.RESULT_SUFFIX) for request in self.handler.requests))
        directory = s3_source.materialize_counts(self.source, RUN_2)
        self.assertEqual(list(directory.iterdir()), [])
        self.assertEqual(len(self.handler.requests), 4)  # two runs, at most two GETs each
        after = len(self.handler.requests)
        s3_source.materialize_counts(self.source, RUN_1)
        self.assertEqual(len(self.handler.requests), after)  # the cached file stops the requests

    def test_prunes_the_raw_files(self):
        """After the snapshot is written, the pruning leaves the snapshot and the email JSON."""
        directory = s3_source.materialize_run(self.source, RUN_1)
        s3_source.write_cache_snapshot(directory, {"schema": "run-snapshot/v1", "run_id": RUN_1})
        self.assertEqual(s3_source.prune_raw_files(directory), 2)
        names = sorted(path.name for path in directory.iterdir())
        self.assertEqual(names, [s3_source.EMAIL_FILE, s3_source.SNAPSHOT_FILE])

    def test_fails_when_s3_refuses_the_request(self):
        """A 403 of the endpoint is an access error."""
        endpoint, _, _ = start_s3(make_store(), bucket=self.bucket, status=403)
        source = s3_source.S3Source(self.bucket, PREFIX, endpoint, "us-east-1")
        error = self.assert_fails(s3_source.discover_runs, source)
        self.assertEqual(error["error"], "s3_access_denied")

    def test_fails_when_s3_has_no_bucket(self):
        """A 404 of the endpoint is a not-found error."""
        endpoint, _, _ = start_s3(make_store(), bucket=self.bucket, status=404)
        source = s3_source.S3Source(self.bucket, PREFIX, endpoint, "us-east-1")
        error = self.assert_fails(s3_source.discover_runs, source)
        self.assertEqual(error["error"], "s3_not_found")

    def test_fails_when_a_run_has_no_results(self):
        """A run whose folder holds nothing is a not-found error."""
        error = self.assert_fails(s3_source.materialize_run, self.source, RUN_NONE)
        self.assertEqual(error["error"], "s3_not_found")

    def test_without_credentials_the_requests_go_unsigned(self):
        """Without credentials the requests carry no Authorization header, and a public bucket works."""
        directory = s3_source.materialize_run(self.source, RUN_1)
        self.assertTrue((directory / "alpha-result.json").is_file())
        self.assertFalse(any("authorization" in request["headers"] for request in self.handler.requests))

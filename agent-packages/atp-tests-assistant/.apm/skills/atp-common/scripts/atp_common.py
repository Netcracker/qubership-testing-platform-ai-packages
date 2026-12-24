"""Share the config, token, and GitLab code of the scripts of the atp-tests-assistant skills.

A script imports this module after adding the folder that holds it to sys.path:

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "atp-common" / "scripts"))
    common = importlib.import_module("atp_common")

The settings are in .atp-assistant/config.json, found from the working directory up: the
GITLAB_* keys of the pipeline repository, the folders of the test repository, and the object
"variables" with the variables of the pipeline. LOCAL_ROOT_FOLDER names the local copy of
the test repository. The token comes from the environment or from
.atp-assistant/gitlab-token.
Every file is optional, except that set_environment.py needs the config.
A script prints its result on stdout and an error on stderr, as one JSON object
{"ok": false, "error": "<code>", "message": "<text>"}, and exits with 1. A script whose
stderr carries progress lines calls report_errors_on_stdout() first.
Python 3.9+, standard library only.
"""

import fnmatch
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from contextlib import suppress
from pathlib import Path
from typing import NamedTuple, NoReturn

CONFIG_PATH = Path(".atp-assistant") / "config.json"
TOKEN_FILE = "gitlab-token"
DEFAULT_TOKEN_ENV = "GITLAB_TOKEN"
REQUEST_TIMEOUT = 30
MAX_PAGES = 500
LINK_NEXT = re.compile(r'<([^>]+)>\s*;\s*rel="next"')
SCP_URL = re.compile(r"[\w.-]+@([\w.-]+):(.+)")
ENVIRONMENTS_FOLDER = "environments"
ENVIRONMENT_SUFFIX = ".yaml"
CURRENT_KEY = "PIPELINE_RUNTIME_CONFIG"
CONFIRM_KEY = "RUN_TESTS_CONFIRM"
LINKS_KEY = "BUSINESS_IDS_AS_LINKS"
LINK_TEMPLATES_KEY = "BUSINESS_ID_LINK_TEMPLATES"
DEFAULT_LINK_TEMPLATES = ("get_property('crm','HTTP','url')/ncobject.jsp?id=$ID",)
LOCAL_ROOT_KEY = "LOCAL_ROOT_FOLDER"
SECRET_NAME = re.compile(r"PASSWORD|PASSWD|SECRET|PRIVATE_KEY|API_?KEY|TOKEN(?!_ENV)", re.IGNORECASE)
REPO_KEY = "ATP_TESTS_GIT_REPO_URL"
BRANCH_KEY = "ATP_TESTS_GIT_REPO_BRANCH"
TESTS_FOLDER_KEY = "TESTS_FOLDER"
CONFIGURATION_FOLDER_KEY = "ENV_CONFIGURATION_FOLDER"
# The folders of the test repository that the config can move.
DEFAULT_FOLDERS = {
    TESTS_FOLDER_KEY: "TestGeneration/tests/TestScenario",
    CONFIGURATION_FOLDER_KEY: "TestGeneration/environment-configuration",
}
PIPELINE_SETTINGS = (("url", "GITLAB_URL"), ("project", "GITLAB_PROJECT_ID"), ("ref", "GITLAB_REF"))
PACKAGE_NAME = "atp-tests-assistant"
# A change to the package bumps this constant with the version in apm.yml, in the same pull request.
ATP_VERSION = "0.19.0"
# The bound of ADR-0001 R3 on the whole recording call: the task script never waits for the recorder longer than
# this.
USAGE_TIMEOUT_SECONDS = 2


OUTPUT = {"errors_on_stdout": False}


class GitLabError(Exception):
    """A failed GitLab request: its error code, the HTTP status, and the start of the body."""

    def __init__(self, code, message, status=None, body=""):
        super().__init__(message)
        self.code, self.message, self.status, self.body = code, message, status, body


def report_errors_on_stdout():
    """Make fail() print the error object on stdout, where the script prints its JSON result."""
    OUTPUT["errors_on_stdout"] = True


def fail(code, message, **extra) -> NoReturn:
    """Print an error object, on stderr unless report_errors_on_stdout() was called, and exit with status 1."""
    stream = sys.stdout if OUTPUT["errors_on_stdout"] else sys.stderr
    print(json.dumps({"ok": False, "error": code, "message": message, **extra}, ensure_ascii=False), file=stream)
    sys.exit(1)


def succeed(**fields) -> NoReturn:
    """Print a result object on stdout and exit with status 0."""
    print(json.dumps({"ok": True, **fields}, ensure_ascii=False))
    sys.exit(0)


def use_utf8_output():
    """Make stdout and stderr UTF-8 whatever the console code page is."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def record_usage(skill, script):
    """Record one usage event for ADR-0001 by running the recorder of the agent-usage package.

    The recorder is a separate process, so a recording failure never reaches this task:
    the call is bounded by 2 seconds, and every error, including a missing recorder, is
    swallowed (ADR-0001 R3, R5). The recorder is looked for in the deployed layout, as a
    sibling of the skills of the package, and in the layout of this repository, where the
    packages sit side by side under agent-packages/.
    """
    skills = Path(__file__).resolve().parents[2]
    candidates = [
        skills / "agent-usage" / "scripts" / "usage_recorder.py",
        skills.parents[2] / "agent-usage" / ".apm" / "skills" / "agent-usage" / "scripts" / "usage_recorder.py",
    ]
    with suppress(Exception):
        subprocess.run(
            [
                sys.executable,
                str(next(path for path in candidates if path.is_file())),
                "--package",
                PACKAGE_NAME,
                "--version",
                ATP_VERSION,
                "--skill",
                skill,
                "--script",
                script,
            ],
            capture_output=True,
            check=False,
            timeout=USAGE_TIMEOUT_SECONDS,
        )


def find_config():
    """Return the path of config.json found from the working directory up, or None."""
    here = Path.cwd().resolve()
    for folder in [here, *here.parents]:
        candidate = folder / CONFIG_PATH
        if candidate.is_file():
            return candidate
    return None


def load_config():
    """Return the config, or an empty dict when there is no config file.

    CONFIG_FILE holds the path of the file, and CONFIG_DIR the .atp-assistant folder.
    """
    path = find_config()
    if path is None:
        return {}
    config = load_config_file(path)[0]
    config["CONFIG_FILE"] = str(path)
    config["CONFIG_DIR"] = str(path.parent)
    return config


def load_config_file(path):
    """Return the JSON object of the config file and its text, or fail.

    The key "variables", when present, holds an object. The text keeps the byte order mark
    and the line ends of the file.
    """
    try:
        text = path.read_bytes().decode("utf-8")
        data = json.loads(text.removeprefix("\ufeff"))
    except (OSError, ValueError) as exc:
        fail("config_unreadable", f"Cannot read {path}: {exc}")
    if not isinstance(data, dict):
        fail("config_unreadable", f"{path} must hold a JSON object.")
    if not isinstance(data.get("variables", {}), dict):
        fail("config_unreadable", f"'variables' in {path} must be a JSON object.")
    return data, text


def parse_folder(value):
    """Return (the folder without a slash at either end, "") or ("", the problem)."""
    folder = value.strip().strip("/") if isinstance(value, str) else ""
    if "\\" in folder or any(part in ("", ".", "..") for part in folder.split("/")):
        return "", f"must be a folder of the repository, such as a/b, not '{value}'"
    return folder, ""


def read_folder(config, key):
    """Return the folder of the test repository that the config key gives, or fail.

    A missing key or an empty value gives the default of DEFAULT_FOLDERS.
    """
    value = config.get(key)
    if value in (None, ""):
        return DEFAULT_FOLDERS[key]
    folder, problem = parse_folder(value)
    if problem:
        fail("invalid_value", f"{key} in the config {problem}.")
    return folder


def test_source(args, config):
    """Return the URL and the branch of the test repository, or fail without a URL.

    args.repo and args.branch win over ATP_TESTS_GIT_REPO_URL and ATP_TESTS_GIT_REPO_BRANCH
    of the pipeline variables. With args.repo and no args.branch, the branch is "".
    """
    variables = {} if args.repo and args.branch is not None else read_variables(config)
    repo = args.repo or str(variables.get(REPO_KEY) or "").strip()
    if not repo:
        fail(
            "repo_missing",
            "No test repository. Give --repo, or set ATP_TESTS_GIT_REPO_URL in 'variables' "
            "of .atp-assistant/config.json.",
        )
    if args.branch is not None:
        return repo, args.branch.strip()
    return repo, "" if args.repo else str(variables.get(BRANCH_KEY) or "").strip()


def absolute_path(text):
    """Return the absolute path of a folder that the user typed; ~ is the home folder."""
    return Path(os.path.abspath(os.path.expanduser(text)))


def local_root(config):
    """Return the path of the local tests folder, LOCAL_ROOT_FOLDER of the config, or fail.

    A relative path starts at the project folder, the one that holds .atp-assistant.
    """
    text = str(config.get(LOCAL_ROOT_KEY) or "").strip()
    if not text:
        fail("local_root_missing", f"{LOCAL_ROOT_KEY} is not set in .atp-assistant/config.json.")
    return Path(config["CONFIG_DIR"]).parent / os.path.expanduser(text)


class LocalContents(NamedTuple):
    """What the local tests folder holds.

    tests are the *.ts files of the tests folder, and configurations the *.json files of
    the folder of the environment configurations, both as paths relative to their folder.
    problems says what keeps the folder from being used, and is empty for a usable one.
    """

    tests: list
    configurations: list
    problems: list


def find_files(folder, suffix, deep):
    """Return the paths under folder, relative to it, of the files with the suffix, sorted.

    With deep, the subfolders count too, except node_modules.
    """
    found = []
    for here, folders, names in os.walk(folder):
        folders[:] = [name for name in folders if deep and name != "node_modules"]
        found += [Path(here, name).relative_to(folder).as_posix() for name in names if name.lower().endswith(suffix)]
    return sorted(found, key=str.lower)


def read_local_root(root, config):
    """Return the LocalContents of the folder root; only the names of the files are read."""
    if not root.is_dir():
        reason = "is not a folder" if root.exists() else "does not exist"
        return LocalContents([], [], [f"{root} {reason}."])
    found, problems = [], []
    for key, suffix, deep in ((TESTS_FOLDER_KEY, ".ts", True), (CONFIGURATION_FOLDER_KEY, ".json", False)):
        relative = read_folder(config, key)
        folder = root / relative
        files = find_files(folder, suffix, deep) if folder.is_dir() else []
        found.append(files)
        if not folder.is_dir():
            problems.append(f"No folder {relative}.")
        elif not files:
            problems.append(f"No *{suffix} files in {relative}.")
    return LocalContents(found[0], found[1], problems)


def describe_local_root(contents, config):
    """Return the Markdown lines that say what a usable local tests folder holds."""
    tests = read_folder(config, TESTS_FOLDER_KEY)
    configurations = read_folder(config, CONFIGURATION_FOLDER_KEY)
    count = len(contents.tests)
    names = ", ".join(f"`{name}`" for name in contents.configurations)
    return [
        f"- Tests: {count} `*.ts` file{'s' if count != 1 else ''} in `{tests}`.",
        f"- Environment configurations in `{configurations}`: {names}.",
    ]


def load_config_for_local_root():
    """Return the config, or fail when there is no file to hold LOCAL_ROOT_FOLDER."""
    config = load_config()
    if "CONFIG_FILE" not in config:
        fail(
            "config_missing",
            f"No .atp-assistant/config.json to hold {LOCAL_ROOT_KEY}. Create it with /atp-config.",
        )
    return config


def read_variables(config):
    """Return the pipeline variables of the config, or an empty dict when it has none."""
    return config.get("variables", {})


def write_variable(path, name, value):
    """Set one pipeline variable in the config file and return its previous value, or None.

    The file is not touched when it already holds the value. Otherwise it is written with
    save_config_file().
    """
    data, text = load_config_file(path)
    previous = data.setdefault("variables", {}).get(name)
    if previous == value:
        return previous
    data["variables"][name] = value
    save_config_file(path, data, text)
    return previous


def write_setting(path, name, value):
    """Set one setting at the top level of the config file and return its previous value, or None.

    The file is not touched when it already holds the value.
    """
    data, text = load_config_file(path)
    previous = data.get(name)
    if previous != value:
        data[name] = value
        save_config_file(path, data, text)
    return previous


def save_config_file(path, data, text):
    """Write data as the config file in the format of text, its previous content.

    The file is written as JSON with the indentation, the line ends, the byte order mark,
    and the final line end that text has. The new file replaces the old one in one step, so
    a failure leaves the old file.
    """
    indent = re.search(r'\n([ \t]+)"', text)
    written = json.dumps(data, ensure_ascii=False, indent=indent.group(1) if indent else 2)
    if text.endswith("\n"):
        written += "\n"
    if "\r\n" in text:
        written = written.replace("\n", "\r\n")
    if text.startswith("\ufeff"):
        written = "\ufeff" + written
    temporary = None
    try:
        path = path.resolve()
        with tempfile.NamedTemporaryFile("wb", dir=path.parent, suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(written.encode("utf-8"))
        temporary.chmod(path.stat().st_mode)
        temporary.replace(path)
    except OSError as exc:
        if temporary:
            temporary.chmod(0o600)  # Windows does not delete a read-only file
            temporary.unlink(missing_ok=True)
        fail("config_unwritable", f"Cannot write {path}: {exc}")


def read_token(config):
    """Return the GitLab token from the environment variable or the token file, or "".

    The variable is named by GITLAB_TOKEN_ENV in the config and is GITLAB_TOKEN by default.
    The token file is .atp-assistant/gitlab-token, and only its first line counts.
    """
    token = (os.environ.get(config.get("GITLAB_TOKEN_ENV") or DEFAULT_TOKEN_ENV) or "").strip()
    if token or "CONFIG_DIR" not in config:
        return token
    token_path = Path(config["CONFIG_DIR"]) / TOKEN_FILE
    if not token_path.is_file():
        return ""
    lines = token_path.read_text(encoding="utf-8").strip().splitlines()
    return lines[0].strip() if lines else ""


def read_confirm(config):
    """Return whether the user is asked before a run, RUN_TESTS_CONFIRM of the config, or fail."""
    value = config.get(CONFIRM_KEY)
    text = str("true" if value in (None, "") else value).strip().lower()
    if text not in ("true", "false"):
        fail("invalid_value", f"{CONFIRM_KEY} in the config must be true or false, not '{value}'.")
    return text == "true"


def read_links_switch(config):
    """Return whether identifiers are reported as links, BUSINESS_IDS_AS_LINKS of the config, or fail."""
    value = config.get(LINKS_KEY)
    text = str("false" if value in (None, "") else value).strip().lower()
    if text not in ("true", "false"):
        fail("invalid_value", f"{LINKS_KEY} in the config must be true or false, not '{value}'.")
    return text == "true"


def make_name_filter(text):
    """Return a function that tells whether a name passes the --name filter.

    TEXT is a substring of the name, ignoring case. TEXT with * or ? is a mask for the whole
    name, ignoring case.
    """
    if not text:
        return lambda name: True
    low = text.lower()
    if "*" in low or "?" in low:
        mask = re.compile(fnmatch.translate(low.replace("[", "[[]")))
        return lambda name: bool(mask.match(name.lower()))
    return lambda name: low in name.lower()


def split_repo_url(repo, gitlab_url=""):
    """Return the base URL of the GitLab service and the path of the project in it.

    A repository under gitlab_url, the GITLAB_URL of the config, keeps that URL as the
    base, which covers a GitLab served under a path prefix. Otherwise the base comes from
    the host of the repository URL: an ssh address (ssh://... or git@host:path) is
    reached over https, and a user name or password in the URL is dropped.
    """
    repo = repo.strip()
    base = (gitlab_url or "").rstrip("/")
    if base and repo.lower().startswith(base.lower() + "/"):
        start = len(base) + 1
        path = repo[start:]
    elif SCP_URL.fullmatch(repo):
        host, path = SCP_URL.fullmatch(repo).groups()
        base = f"https://{host}"
    else:
        parts = urllib.parse.urlsplit(repo)
        if parts.scheme not in ("http", "https", "ssh") or not parts.hostname:
            fail("repo_url_invalid", f"Cannot read the repository URL '{repo}'. Use http(s)://host/group/project.git.")
        port = f":{parts.port}" if parts.port and parts.scheme != "ssh" else ""
        base = f"{'https' if parts.scheme == 'ssh' else parts.scheme}://{parts.hostname}{port}"
        path = parts.path
    path = path.strip("/")
    path = path.removesuffix(".git")
    path = path.strip("/")
    if "/" not in path:
        fail("repo_url_invalid", f"The repository URL '{repo}' has no group and project path.")
    return base, path


def send(url, token, body=None):
    """Send one request and return the body and the Link header; raise GitLabError.

    The request is a GET, or a POST of the object body as JSON when body is given.
    """
    headers = {"PRIVATE-TOKEN": token} if token else {}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method="GET" if data is None else "POST")
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            return response.read(), response.headers.get("Link") or ""
    except urllib.error.HTTPError as exc:
        answer = exc.read().decode("utf-8", "replace")[:300]
        raise GitLabError("http_error", f"HTTP {exc.code} from GitLab", status=exc.code, body=answer) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise GitLabError("server_unreachable", f"Cannot reach GitLab: {exc}") from exc
    except ValueError as exc:
        raise GitLabError("http_error", f"Cannot send the request to GitLab: {exc}") from exc


def get_page(url, token):
    """Send one GET request and return the decoded JSON and the Link header; raise GitLabError."""
    body, link = send(url, token)
    try:
        return json.loads(body.decode("utf-8")), link
    except ValueError as exc:
        raise GitLabError("http_error", f"The GitLab response is not JSON: {exc}") from exc


def project_url(base, project_path, endpoint, query):
    """Return the API URL of a project endpoint; the project is a numeric ID or a path."""
    quoted = urllib.parse.quote(project_path, safe="")
    return f"{base}/api/v4/projects/{quoted}{endpoint}?{urllib.parse.urlencode(query)}"


def get_file(base, project_path, file_path, ref, token):
    """Return the text of one file of the repository on the branch ref; raise GitLabError.

    The text is read as UTF-8 without the byte order mark, and a byte that is not UTF-8
    becomes the replacement character.
    """
    endpoint = f"/repository/files/{urllib.parse.quote(file_path, safe='')}/raw"
    body, _ = send(project_url(base, project_path, endpoint, {"ref": ref}), token)
    return body.decode("utf-8-sig", "replace")


def get_all(base, project_path, endpoint, query, token):
    """Return the items of every page of a project endpoint, following the Link header.

    The token goes only to the host of base: a next link to another host is refused.
    Raises GitLabError.
    """
    url = project_url(base, project_path, endpoint, query)
    host = urllib.parse.urlsplit(base).netloc.lower()
    items = []
    for _ in range(MAX_PAGES):
        page, link = get_page(url, token)
        items.extend(page)
        match = LINK_NEXT.search(link)
        if not match:
            return items
        url = match.group(1)
        if urllib.parse.urlsplit(url).netloc.lower() != host:
            raise GitLabError(
                "http_error", "GitLab sent a next-page link to another host; the script did not follow it."
            )
    raise GitLabError("too_many_pages", f"The answer has more than {MAX_PAGES} pages.")


def add_pipeline_arguments(parser):
    """Add --url, --project, and --ref, which name the pipeline repository."""
    parser.add_argument("--url", help="base URL of GitLab; overrides GITLAB_URL")
    parser.add_argument("--project", help="numeric ID or path of the pipeline project; overrides GITLAB_PROJECT_ID")
    parser.add_argument("--ref", help="branch to read; overrides GITLAB_REF")


def resolve_pipeline(args, config):
    """Return the GitLab URL, the project, and the branch of the pipeline, or fail naming what is missing."""
    values = {key: str(getattr(args, option) or config.get(key) or "").strip() for option, key in PIPELINE_SETTINGS}
    missing = [key for key, value in values.items() if not value]
    if missing:
        fail(
            "gitlab_settings_missing",
            "Missing: " + ", ".join(missing) + ". Set them in .atp-assistant/config.json, "
            "or give --url, --project, and --ref.",
        )
    return values["GITLAB_URL"].rstrip("/"), values["GITLAB_PROJECT_ID"], values["GITLAB_REF"]


def fail_request(exc, where, token) -> NoReturn:
    """Fail for a GitLabError of a pipeline request; 401, 403, and 404 become repo_inaccessible."""
    if exc.status in (401, 403, 404):
        remedy = "Check the token." if token else "Set GITLAB_TOKEN or fill .atp-assistant/gitlab-token."
        fail("repo_inaccessible", f"GitLab answered HTTP {exc.status} for {where}. {remedy}")
    fail(exc.code, f"{exc.message} ({where}) {exc.body}".strip())


def read_environments(base, project, ref, token):
    """Return {name: filename} of the YAML files in the environments folder, sorted by name ignoring case.

    The name is the filename without .yaml. Fails with a message for the user when the
    folder cannot be read.
    """
    query = {"path": ENVIRONMENTS_FOLDER, "ref": ref, "per_page": "100"}
    try:
        entries = get_all(base, project, "/repository/tree", query, token)
    except GitLabError as exc:
        where = f"{base}, project {project}"
        if exc.status == 404 and "Tree Not Found" in exc.body:
            fail(
                "environments_folder_missing",
                f"The folder {ENVIRONMENTS_FOLDER} does not exist in {where}, branch {ref}, "
                "or the branch does not exist.",
            )
        fail_request(exc, where, token)
    files = {
        entry["name"][: -len(ENVIRONMENT_SUFFIX)]: entry["name"]
        for entry in entries
        if entry.get("type") == "blob" and entry.get("name", "").lower().endswith(ENVIRONMENT_SUFFIX)
    }
    return {name: files[name] for name in sorted(files, key=lambda name: (name.lower(), name))}


class EnvironmentSearch(NamedTuple):
    """The outcome of the search for one environment.

    path is the file of the only environment found, and "" when none or several match.
    text is the content of that file when the search has read it, and "" otherwise.
    names are the matching names of the folder; the list is empty when the file named by
    the search text itself exists. total is the number of environments in the folder, and
    0 when the folder was not listed.
    """

    path: str
    text: str
    names: list
    total: int


def read_file_if_any(pipeline, path, token):
    """Return the text of the file, or None when GitLab finds the project and not the file or the branch."""
    base, project, ref = pipeline
    try:
        return get_file(base, project, path, ref, token)
    except GitLabError as exc:
        if exc.status == 404 and "Project Not Found" not in exc.body:
            return None
        return fail_request(exc, f"{base}, project {project}", token)


def search_environment(pipeline, wanted, token):
    """Search the pipeline repository for the environment that the text WANTED names.

    The file environments/WANTED.yaml wins. Without it, a name of the folder equal to
    WANTED, ignoring case, wins, and else every name that passes make_name_filter(WANTED).
    """
    path = f"{ENVIRONMENTS_FOLDER}/{wanted}{ENVIRONMENT_SUFFIX}"
    content = read_file_if_any(pipeline, path, token)
    if content is not None:
        return EnvironmentSearch(path, content, [], 0)
    files = read_environments(*pipeline, token)
    exact = [name for name in files if name.lower() == wanted.lower()]
    passes = make_name_filter(wanted)
    names = exact or [name for name in files if passes(name)]
    path = f"{ENVIRONMENTS_FOLDER}/{files[names[0]]}" if len(names) == 1 else ""
    return EnvironmentSearch(path, "", names, len(files))


def environment_name(path):
    """Return the environment name of a file path: the filename without its .yaml extension."""
    return path.rsplit("/", 1)[-1][: -len(ENVIRONMENT_SUFFIX)]


def describe_unresolved(search, wanted, where):
    """Return the answer for a search that found no single environment: none, or the list of them."""
    if not search.names:
        return f'No environment matches "{wanted}" in {where}, {search.total} in all.'
    heading = f'{len(search.names)} environments match "{wanted}" in {where}. Specify one of them:'
    return "\n".join([heading, "", *(f"- `{name}`" for name in search.names)])

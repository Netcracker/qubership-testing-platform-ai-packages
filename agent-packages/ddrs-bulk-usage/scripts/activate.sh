#!/usr/bin/env bash
# Idempotent activation: editable pip install of tools/compose + compose-root.json.
# Run manually from the test repository root; APM does not run package scripts on install.

set -euo pipefail

PACKAGE_NAME="ddrs-bulk-usage"
MARKER_DIR=".workplace/activated"
META_DIR=".workplace/${PACKAGE_NAME}"
MARKER_FILE="${MARKER_DIR}/${PACKAGE_NAME}.marker"
COMPOSE_ROOT_JSON="${META_DIR}/compose-root.json"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PACKAGE_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
COMPOSE_DIR="${PACKAGE_ROOT}/tools/compose"
PROJECT_ROOT="$(pwd)"

mkdir -p "${MARKER_DIR}" "${META_DIR}"

read_installed_version() {
  if [[ -f "${COMPOSE_ROOT_JSON}" ]]; then
    python -c "
import json, pathlib
p = pathlib.Path('${COMPOSE_ROOT_JSON}')
print(json.loads(p.read_text(encoding='utf-8')).get('installed_version', ''))
" 2>/dev/null || true
  fi
}

current_version() {
  python -c "
import pathlib, re, sys
text = pathlib.Path('${COMPOSE_DIR}/pyproject.toml').read_text(encoding='utf-8')
match = re.search(r'(?m)^version\s*=\s*\"([^\"]+)\"', text)
if not match:
    sys.exit('no version = \"...\" line in pyproject.toml')
print(match.group(1))
"
}

INSTALLED="$(read_installed_version)"
CURRENT="$(current_version)"

if [[ -f "${MARKER_FILE}" && -n "${INSTALLED}" && "${INSTALLED}" == "${CURRENT}" ]]; then
  exit 0
fi

if ! python -m pip install -e "${COMPOSE_DIR}" >/dev/null; then
  echo "ddrs-bulk-usage activate: pip install -e tools/compose failed" >&2
  exit 1
fi

python -c "
import json, pathlib
payload = {
    'package_root': pathlib.Path('${PACKAGE_ROOT}').resolve().as_posix(),
    'project_root': pathlib.Path('${PROJECT_ROOT}').resolve().as_posix(),
    'compose_editable': pathlib.Path('${COMPOSE_DIR}').resolve().as_posix(),
    'installed_version': '${CURRENT}',
}
path = pathlib.Path('${COMPOSE_ROOT_JSON}')
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8')
"

date -u +"%Y-%m-%dT%H:%M:%SZ" > "${MARKER_FILE}"
echo "ddrs-bulk-usage: installed ddrs_compose ${CURRENT} (editable); metadata -> ${COMPOSE_ROOT_JSON}"
exit 0
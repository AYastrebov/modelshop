#!/usr/bin/env bash
# Bring an existing folder of models into a running modelshop. Run it on the server,
# in the modelshop directory (the one with compose.yaml and .env).
#   deploy/import_project.sh <folder> <slug> [title]
# The folder is copied, not moved. Models are expected under <folder>/out/ (stl, 3mf, step);
# everything else is kept as it is. A project.yaml is created unless the folder has one.
set -euo pipefail

SRC="${1:?usage: deploy/import_project.sh <folder> <slug> [title]}"
SLUG="${2:?slug: lowercase letters, digits and '-'}"
TITLE="${3:-$SLUG}"
cd "$(dirname "$0")/.."

env_value() { grep "^$1=" .env | cut -d= -f2-; }
DATA="$(env_value MODELSHOP_DATA)"; DATA="${DATA:-./projects}"
DEST="$DATA/$SLUG"
[ -e "$DEST" ] && { echo "$DEST already exists; refusing to overwrite"; exit 1; }

mkdir -p "$DEST"
tar -C "$SRC" --exclude .venv --exclude __pycache__ --exclude .git --exclude .DS_Store -cf - . \
  | tar -C "$DEST" -xf -
if [ ! -f "$DEST/project.yaml" ]; then
  printf 'title: "%s"\ndescription: ""\ntags: []\nstatus: draft\n' "$TITLE" > "$DEST/project.yaml"
fi

# measure the models, render a cover if the project has no image, commit the sources
docker compose exec -T app python - "$SLUG" "$(env_value MODELSHOP_TOKEN)" <<'PY'
import json, sys, urllib.parse, urllib.request
slug, token = sys.argv[1:3]
url = f"http://127.0.0.1:8090/api/projects/{slug}/index?" + urllib.parse.urlencode({"commit": "Import existing project"})
request = urllib.request.Request(url, method="POST", headers={"Authorization": f"Bearer {token}"})
result = json.load(urllib.request.urlopen(request, timeout=900))
project = result["project"]
print(f"{slug}: {project['model_count']} models, cover {project['cover']}, commit {result['commit']}")
PY

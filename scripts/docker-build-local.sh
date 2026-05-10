#!/usr/bin/env sh
set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
repo_root=$(CDPATH= cd -- "$script_dir/.." && pwd)
docker_config="${DOCKER_CONFIG:-$repo_root/.docker-local}"

mkdir -p "$docker_config"
if [ ! -f "$docker_config/config.json" ]; then
  printf '{}\n' > "$docker_config/config.json"
fi

DOCKER_CONFIG="$docker_config" docker build -t devin-superset-remediator "$repo_root"

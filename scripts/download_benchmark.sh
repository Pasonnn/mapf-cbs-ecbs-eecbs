#!/usr/bin/env bash
# Download MovingAI MAPF maps and random scenarios into data/.
#
#   scripts/download_benchmark.sh [MAP_NAME ...]
#
# Without arguments it fetches the default map set below. The two archives are
# downloaded once into data/downloads/ and only the requested files are extracted:
#   data/maps/<map>.map
#   data/scens/<map>-random-<id>.scen   (ids 1..25)
set -euo pipefail

DEFAULT_MAPS=(empty-32-32 random-32-32-20 den312d warehouse-10-20-10-2-1)
BASE_URL="https://movingai.com/benchmarks/mapf"

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
data_dir="${DATA_DIR:-$repo_root/data}"
maps=("$@")
if [ ${#maps[@]} -eq 0 ]; then
  maps=("${DEFAULT_MAPS[@]}")
fi

mkdir -p "$data_dir/downloads" "$data_dir/maps" "$data_dir/scens"

download() {  # download <archive name>, skipped when already present
  local target="$data_dir/downloads/$1"
  if [ ! -s "$target" ]; then
    echo "Downloading $1"
    curl -fsSL --retry 3 -o "$target.part" "$BASE_URL/$1"
    mv "$target.part" "$target"
  fi
}

download mapf-map.zip
download mapf-scen-random.zip

for map in "${maps[@]}"; do
  echo "Extracting $map"
  if ! unzip -joq "$data_dir/downloads/mapf-map.zip" "$map.map" -d "$data_dir/maps"; then
    echo "error: map '$map' is not in mapf-map.zip" >&2
    exit 1
  fi
  unzip -joq "$data_dir/downloads/mapf-scen-random.zip" \
    "scen-random/$map-random-*.scen" -d "$data_dir/scens"
  count=$(find "$data_dir/scens" -name "$map-random-*.scen" | wc -l)
  echo "  $data_dir/maps/$map.map, $count scenarios"
done

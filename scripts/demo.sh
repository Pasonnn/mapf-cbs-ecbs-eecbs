#!/usr/bin/env bash
# With no arguments: the two-agent swap and timeout. Otherwise: a custom replay.
set -euo pipefail
root=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
format=gif
args=()
for arg in "$@"; do
  case $arg in
    -h|--help)
      cat <<'EOF'
Usage:
  scripts/demo.sh                       Compare all solvers on the corridor.
  scripts/demo.sh --map MAP --scen SCEN --agents K --algo SOLVER [options]

Custom runs accept --w, --timeout, --seed and the EECBS switches.
Add --video for MP4 instead of GIF; it needs FFmpeg on PATH.
Outputs are managed by the demo. Use mapf.cli directly to set --out or --paths.
EOF
      exit 0 ;;
    --video) format=mp4 ;;
    --out|--out=*|--paths|--paths=*)
      printf 'The demo manages --out and --paths; use mapf.cli to set them.\n' >&2
      exit 2 ;;
    *) args+=("$arg") ;;
  esac
done

mkdir -p "$root/results"
if (( $# )); then
  if [[ $format == mp4 ]] && ! command -v ffmpeg >/dev/null; then
    printf 'MP4 export needs FFmpeg on PATH. Omit --video to save a GIF.\n' >&2
    exit 2
  fi
  out=$(mktemp -d "$root/results/demo.XXXXXX")
  uv run --project "$root" --locked --extra visual python -m mapf.cli \
    --timeout 10 "${args[@]}" --out "$out/run.csv" --paths "$out/paths.json" >/dev/null || {
    status=$?
    rmdir "$out" 2>/dev/null || printf 'Demo files: %s\n' "$out"
    exit "$status"
  }
  printf 'Demo files: %s\n' "$out"
  MPLBACKEND=Agg uv run --project "$root" --locked --extra visual python - "$out" "$format" <<'PY'
import csv
import sys
from pathlib import Path

out = Path(sys.argv[1])
with (out / "run.csv").open(newline="") as file:
    row = next(csv.DictReader(file))
if row["solved"] == "0":
    print(f"No path found in {row['runtime_s']} s (limit {row['timeout_s']} s). See run.csv.")
    sys.exit(0)

from mapf.visualization import main

title = (
    f"{row['algo'].upper()} | {row['k']} agents | w={row['w']} | "
    f"SOC {row['soc']} | CT expanded {row['ct_expanded']}"
)
print(f"{row['map']}, {row['scen']}: {title}", flush=True)
replay = out / f"replay.{sys.argv[2]}"
main([str(out / "paths.json"), "--title", f"{row['map']}\n{title}", "--save", str(replay)])
print(f"Replay: {replay}")
PY
  exit 0
fi

cd "$root"
out=$(mktemp -d "$root/results/demo.XXXXXX")
for algo in cbs ecbs eecbs; do
  options=()
  if [[ $algo == eecbs ]]; then options=(--prioritize-conflicts --bypass --wdg); fi
  uv run --locked --extra visual python -m mapf.cli \
    --map tests/data/corridor_niche_5x2.map --scen tests/data/corridor_niche_5x2.scen \
    --agents 2 \
    --algo "$algo" --w 1.2 --timeout 10 --seed 0 --out "$out/solved.csv" \
    --paths "$out/$algo.json" "${options[@]}" >/dev/null
  MPLBACKEND=Agg uv run --locked --extra visual python -m mapf.visualization \
    "$out/$algo.json" --save "$out/$algo.gif"
done

# Same endpoints, no side pocket: expect no solution within the short budget.
uv run --locked python -m mapf.cli \
  --map tests/data/corridor_5x1.map --scen tests/data/corridor_5x1.scen --agents 2 \
  --algo cbs --timeout 0.3 --seed 0 --out "$out/timeout.csv" >/dev/null

printf '\nPassing-pocket case\n'
awk -F, 'NR == 1 {
  printf "%-7s %4s %7s %5s %5s %9s %11s\n", "SOLVER", "w", "SOLVED", "SOC", "LB", "MAKESPAN", "CT EXPANDED"
} NR > 1 {
  printf "%-7s %4s %7s %5s %5s %9s %11s\n", $4, $5, $6, $8, $9, $16, $12
}' "$out/solved.csv"
printf '\nNo-pocket case (0.3 s budget):\n'
awk -F, 'NR == 2 {print "CBS solved=" $6 ", runtime=" $7 " s"}' "$out/timeout.csv"
printf '\nDemo files: %s\n' "${out#"$PWD/"}"

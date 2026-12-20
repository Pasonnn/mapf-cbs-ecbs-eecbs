#!/usr/bin/env bash
# Run the same two-agent swap on CBS, ECBS and EECBS. No benchmark download needed.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
mkdir -p results
out=$(mktemp -d "$PWD/results/demo.XXXXXX")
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

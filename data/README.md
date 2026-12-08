# Benchmark data

MovingAI MAPF benchmark maps and scenarios (<https://movingai.com/benchmarks/mapf.html>).
Everything in this directory except this README is git-ignored.

Download the default map set with:

```bash
scripts/download_benchmark.sh                 # empty-32-32, random-32-32-20, den312d,
                                              # warehouse-10-20-10-2-1
scripts/download_benchmark.sh room-32-32-4    # or any list of MovingAI map names
```

Layout after downloading:

- `data/maps/<map>.map`
- `data/scens/<map>-random-<id>.scen` (ids 1..25)
- `data/downloads/` (the original zip archives)

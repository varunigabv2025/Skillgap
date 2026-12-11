# Performance baselines

The CI smoke harness starts a fresh FastAPI process against its temporary PostgreSQL service and records the first readiness time as a single cold-start observation. It then makes bounded, serial requests for profile reads, assessment writes, predictions, comparisons, skill-gap analysis, recommendations, roadmap generation/revision, and explainability metadata. Browser checks record navigation timing and route transition duration. The production bundle byte count is collected from the build output.

The smoke workload is synthetic and low concurrency. Percentiles are reported with sample counts; p99 is intentionally omitted unless an operation has at least 100 successful samples. Throughput and failure rates describe only this bounded CI run. No arbitrary latency threshold is asserted before repeated baselines are reviewed. These figures are not production capacity claims.

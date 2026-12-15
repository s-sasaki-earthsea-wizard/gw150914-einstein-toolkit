# GW150914 Einstein Toolkit Simulation

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/lang-English-blue?style=for-the-badge" alt="English"></a>
  <a href="readme/README.ja.md"><img src="https://img.shields.io/badge/lang-日本語-lightgrey?style=for-the-badge" alt="日本語"></a>
</p>

[![License: GPL-2.0-or-later](https://img.shields.io/badge/license-GPL--2.0--or--later-blue.svg)](LICENSE)

A numerical-relativity reproduction of the gravitational-wave event
**GW150914** (binary black-hole merger) using the Einstein Toolkit.

## Overview

This project re-runs GW150914 — the first gravitational wave directly
detected by LIGO on 2015-09-14 09:51 UTC — with the
[Einstein Toolkit](https://einsteintoolkit.org/).

- **Event**: 36 + 29 solar-mass binary black-hole merger → 62 solar-mass
  remnant (3 solar masses radiated as gravitational waves)
- **Discovery paper**: [Phys. Rev. Lett. 116, 061102](http://dx.doi.org/10.1103/PhysRevLett.116.061102)
- **LIGO open data**: <https://losc.ligo.org/events/GW150914/>
- **Reference upstream gallery**:
  <https://einsteintoolkit.org/gallery/bbh/index.html>

### Scope

This is a hobby reproduction, not original research. The goal is to
**replay a famous gravitational-wave event** end-to-end on a workstation,
and accept the following compromises:

- Resolution dropped from the gallery default `N=28` to `N=16`
  (sacrifices accuracy; aims for qualitative reproduction of orbits and
  waveform).
- All builds and runs happen inside Docker so the host environment stays
  clean.

## Physical parameters

| Quantity | Value |
| --- | --- |
| Initial separation D | 10 M |
| Mass ratio q = m₁/m₂ | 36/29 ≈ 1.24 |
| Spin χ₁ | 0.31 |
| Spin χ₂ | -0.46 |

### Expected results from the upstream gallery

| Quantity | Value |
| --- | --- |
| Number of orbits | 6 |
| Time to merger | 899 M |
| Final BH mass | 0.95 M |
| Final BH spin (dimensionless) | 0.69 |

## Development environment

- OS: Linux (Ubuntu-family assumed)
- Container: Docker (image is built from source on top of Ubuntu 20.04)
- Einstein Toolkit: **Kruskal release (`ET_2025_05`)** built from source
- MPI: **MPICH** (matches the upstream `jupyter-et` configuration)

## Prerequisites

- Linux host (e.g. Ubuntu 24.04)
- Docker 29.x or newer + Docker Compose v2 or newer
- 16 CPU cores / 93 GiB RAM / **150 GB+ free SSD** recommended
  (image is about 16 GB; build intermediates and run output add up)
- Host user belongs to the `docker` group (so `docker` works without `sudo`)

## Installation

### 1. Configure environment

```bash
# Copy .env.example to .env and tune (output dir, UID, etc.)
cp .env.example .env
$EDITOR .env
```

Main settings:

| Variable | Meaning | Default |
| --- | --- | --- |
| `SIM_OUTPUT_DIR` | Simulation diagnostic output directory (local SSD recommended) | `${HOME}/gw150914-output` |
| `SIM_CHECKPOINT_DIR` | Checkpoint output directory (Phase 3c+; local SSD recommended) | `${HOME}/gw150914-checkpoints` |
| `JUPYTER_PORT` | Port exposed for Jupyter Lab | `8888` |
| `CONTAINER_CPUSET` | Physical CPU cores to pin the container to | `0-15` |
| `CONTAINER_MEM_LIMIT` | Container memory limit | `80g` |
| `CONTAINER_SHM_SIZE` | Shared memory (used by MPICH) | `4gb` |
| `USER_UID` / `USER_GID` | UID/GID of the in-container `etuser` (match the host) | `1000` / `1000` |
| `MAKE_PARALLEL` | `make -j` parallelism for the Cactus build | `8` |

### 2. Build the Docker image

⚠️ **The first build takes about 20 minutes on a 16-core machine**
(measured with `MAKE_PARALLEL=8`), because the Einstein Toolkit Kruskal
release is built from source, including AMReX, ADIOS2 and the other
auxiliary libraries. A slow network makes it longer; if a download
step fails, run the build again.

```bash
make docker-build      # host UID/GID is detected automatically
```

`make docker-rebuild` does a no-cache rebuild.

### 3. Start the container

```bash
make docker-up      # background start
make docker-token   # print the Jupyter Lab URL with token
```

Other management commands:

```bash
make docker-shell   # bash inside the container
make docker-logs    # follow logs
make docker-check   # verify mpirun / sim / cactus_sim / required thorns
make docker-down    # stop and remove
make help           # list all targets
```

## Usage

### Fetching parameter files

The official Einstein Toolkit parfiles are **not** committed to this
repository (we respect the upstream copyright). Pull them from Bitbucket:

```bash
# GW150914 itself (used by Phase 3b/3c)
make fetch-parfile    # download upstream rpar + sha256 sidecar verification
make verify-parfile   # re-check the sha256 of an already-fetched file

# qc0-mclachlan (used by Phase 3a feasibility — equal-mass, spinless light BBH)
make fetch-qc0        # download qc0-mclachlan.par + sha256 verification
make verify-qc0       # re-check the sha256 of an already-fetched file
```

### qc0-mclachlan smoke run (Phase 3a)

Before changing the GW150914 grid (Phase 3b), validate that the Einstein
Toolkit itself runs end-to-end with the qc0-mclachlan.par
(equal-mass, spinless light BBH):

```bash
make qc0-smoke-parfile  # apply overrides to produce a smoke parfile
make run-qc0-smoke      # run with np=SIM_MPI_PROCS × OMP=SIM_OMP_THREADS
```

- Parallelism is controlled by `SIM_MPI_PROCS` / `SIM_OMP_THREADS` in
  `.env` (recommended values and rationale are in `.env.example`).
- Smoke terminates at `cctk_itlast=10`; wall time on a 16-core host is
  about 30 minutes.
- Output goes to `${SIM_OUTPUT_DIR}/qc0-mclachlan-smoke/`, logs to `_logs/`.

### GW150914 N=16 feasibility run (Phase 3b-ii)

The upstream rpar has its grid structure hard-wired to `N=28`, so running
at `N=16` requires expanding `Coordinates::sphere_inner_radius` (see
Issue #9 and the Phase 3b-ii notes in CLAUDE.md):

```bash
# defaults: SIM_N16_INNER_RADIUS=77.14 (rounded up to 85.66 M = 10 x 8.566 M)
#           SIM_N16_MAXRLS=unset (uses the rpar's original value of 9)
make run-gw150914-n16-feasibility \
    SIM_MPI_PROCS=1 SIM_OMP_THREADS=16 SIM_ITLAST=16
```

Measurements (np=1 × OMP=16, 16 evolve iterations):
- wall time 4m27s, peak memory 21 GiB, 1.84 sec/iter
  (short evolve, includes AMR ramp-up)
- A 30-minute timeout (`SIM_RUN_TIMEOUT`) guards against OOM hangs
  (a 297-minute hang was observed in Phase 3b-i).

### GW150914 checkpoint validation (Phase 3c-1)

Confirm checkpoint write/restart works before committing to long runs:

```bash
# write check (clean start; both walltime=0.5h and on_terminate paths)
make run-gw150914-n16-checkpoint-test \
    SIM_MPI_PROCS=1 SIM_OMP_THREADS=16 SIM_CKPT_MODE=write
# → ~1 hour, output under ${SIM_CHECKPOINT_DIR}/checkpoint-test/

# restart check (recover=auto loads the latest checkpoint)
make run-gw150914-n16-checkpoint-test \
    SIM_MPI_PROCS=1 SIM_OMP_THREADS=16 SIM_CKPT_MODE=restart
# → ~9 minutes (TwoPunctures is skipped)
```

Measurements:
- write run: 1h03m, peak 25.7 GiB, 3 checkpoint events (iter 1956/3972/4000)
- restart run: 8m41s, peak 26.3 GiB, recovered from it_4000 → evolved to it_4500
- **Steady-state sec/iter = 0.89** (revised down from the earlier 1.84 estimate)
- **POSIX lock issue did not reappear at np=1**
  (see [HDF5 Checkpoint POSIX Lock Issue](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/wiki/HDF5-Checkpoint-POSIX-Lock-Issue))

Production-stage wall-time estimates (based on 0.89 sec/iter):

| Stage | evolve | iter | wall time |
| --- | --- | --- | --- |
| A | 100 M | 26,500 | 6.6 hours |
| B | 1000 M (merger + ringdown) | 265,000 | 2.7 days |
| C | 1700 M (full upstream coverage) | 451,000 | 4.7 days |

### Tests

Tests are split into two layers, separated by pytest markers:

| Level | Marker | Scope | Time | Dependency |
| --- | --- | --- | --- | --- |
| 1 | `smoke` | Pure-Python tests for the rpar → par generation pipeline | < 1 s | Python only |
| 2 | `short` | Run cactus_sim through the TwoPunctures initial-data stage | ~7 min | Docker + Cactus |

```bash
make test-host-smoke  # Level 1 on the host python3 (no Docker needed)
make test-smoke       # Level 1 inside the container
make test-short       # Level 1+2 inside the container
make test-all         # everything
```

### Phase 3c-2/3/4 staged production run

Production is split into three physical-time stages (0 → 100 / 1000 /
1700 M). After each stage finishes, results are compared against the
Zenodo N=28 reference for a go/no-go decision
([Issue #3](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/3)).

```bash
# Stage A: 0 → 100 M (clean start, ~6.6 h)
make run-gw150914-n16-stage-a

# Stage B: 100 → 1000 M (continues from Stage A's checkpoint, ~2.7 d cumulative)
make run-gw150914-n16-stage-b

# Stage C: 1000 → 1700 M (continues from Stage B's checkpoint, ~27.9 h)
make run-gw150914-n16-stage-c
```

#### Resuming after an interruption

If a run is interrupted (walltime, OOM, manual kill), use **`resume-*`,
not `run-*`**. `run-*` is for cross-stage continuity and passes
`--continue-from`, so it would restart from the previous stage's final
checkpoint instead of from the interruption point (an actual incident
during Phase 3c-3).

```bash
# Example: Stage B was interrupted → resume from the latest checkpoint of the same stage
make resume-gw150914-n16-stage-b
```

`resume-*` invokes the parfile generator without `--continue-from`, so
`IO::recover_dir` points to the same `checkpoint_dir` as the writer.
With `IO::recover = "autoprobe"`, the simulation auto-recovers from the
latest checkpoint under `${SIM_CHECKPOINT_DIR}/<stage>/`.

#### Double-launch prevention

`run-*` / `resume-*` start with a pre-check that aborts if another
`cactus_sim` is already running inside the container (a defense against
the Phase 3c-3 incident in which `nohup make ... &` was issued twice and
two simulations ran concurrently). To intentionally clear a stale
process:

```bash
docker exec gw150914-et pkill -KILL -f cactus_sim
```

### Phase 4: analysis and visualisation

After each stage completes, you can compare against the Zenodo N=28
reference
([Issue #4](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/4)).
The Stage C comparison concatenates Stage A+B+C and doubles as the
full-simulation comparison.

```bash
# Stage A comparison (snapshot at t=100 M)
make compare-stage-a

# Stage B comparison (t=1000 M, merger + early ringdown)
make compare-stage-b

# Stage C comparison (t=1700 M, full inspiral + merger + ringdown + ψ4 peak)
# = full-simulation comparison via Stage A+B+C concatenation
make compare-stage-c
```

Each target writes a pass/fail JSON plus 5–9 overlay plots to
`reports/stage_{a,b,c}/`. Docker-free host variants
(`compare-stage-{a,b,c}-host`) are also available.
Every plot carries the credit for the N=28 data and the commit it was
drawn at.

The Stage A and Stage B plots in [`docs/images/phase4/`](docs/images/phase4/)
and [`docs/img/phase4/`](docs/img/phase4/) come from the stage-split run,
whose output no longer exists, so they cannot be redrawn.
`make phase4-figures` adds the N=28 credit as a footer below each of
them, without changing the plot itself.

### Phase 6: comparison with LIGO observations

Compares the simulation with the LIGO observation of GW150914
([Issue #27](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/27)):
(A) q, χ_eff, M_f/M and χ_f against the GWTC-1 medians and 90% credible
intervals, and (B) the NR waveform fitted in time, amplitude and phase to
the whitened H1/L1 strain and to the PRL Fig. 1 data.
The amplitude match is a fit, not a prediction.

```bash
# Optional: keep heavy data on another disk (e.g. a NAS); run before fetching
make data-links DATA_STORE=/path/to/store

make fetch-gwosc                                  # GWOSC strain, PRL Fig. 1 data, event JSON
make fetch-zenodo-n28 && make extract-zenodo-n28  # Zenodo N=28 reference

make compare-ligo-n28-host                        # N=28 only (pipeline check)
make compare-ligo-host SIM_N16_LIGO_DIRS=<N=16 run dir(s)>
```

Outputs go to `reports/ligo/`: `ligo_comparison.json`, `parameters.md`
and four plots. `make ligo-figures` copies the plots and the table to
[`docs/figures/phase6/`](docs/figures/phase6/), which is versioned.

### Publishing the N=16 dataset on Zenodo

The diagnostic output of the N=16 full run is published on Zenodo as a
low-resolution companion to the official N=28 record
([Issue #29](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/29)):
[doi:10.5281/zenodo.25245718](https://doi.org/10.5281/zenodo.25245718) (version 1.0.0, packaged at the tag [`dataset-n16-v1.0.0`](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/tree/dataset-n16-v1.0.0)).
[doi:10.5281/zenodo.25245717](https://doi.org/10.5281/zenodo.25245717) always resolves to the latest version.
The dataset card, the Zenodo metadata and the run facts live in
[`zenodo/gw150914-n16-v1/`](zenodo/gw150914-n16-v1/).

The upload has three files: `GW150914_16.tar.xz`, plus `README.md` and
`SHA256SUMS` at the top level.
The archive holds the run's ASCII and HDF5 diagnostics (horizons,
punctures, quasi-local measures, ψ4 multipoles, constraints, memory),
the `cactus_sim` stdout, the container memory log, the N=28 and LIGO
comparison reports and `PROVENANCE.json`.
It leaves out the rpar and the generated `.par`, the Formaline source
archives, checkpoints and 2D slices.

```bash
make zenodo-package        # rebuild the comparison reports, then dist/zenodo/gw150914-n16-v1/
make zenodo-package-check  # rebuild elsewhere and compare byte for byte
make zenodo-draft          # create or update a draft on the Zenodo sandbox; checks every md5
make zenodo-status         # show the draft, whether it matches the package, and the tar.xz sha256

# after the sandbox rehearsal
make zenodo-draft ZENODO_ENV=production
make zenodo-publish ZENODO_ENV=production CONFIRM=<deposition id> ARCHIVE_SHA256=<reviewed sha256>
                           # issues the DOI; cannot be undone
```

- The package is byte-reproducible. `make zenodo-package` refuses a
  working tree with uncommitted changes, and reports made at another
  revision (`ALLOW_DIRTY=1` skips this for rehearsals only).
- Tokens are read from `~/.config/zenodo/sandbox-token` and
  `~/.config/zenodo/token`, which must not be readable by group or others.
  The script never prints them.
- The draft's id is kept in `dist/zenodo/state/`, so running
  `make zenodo-draft` again updates the same draft instead of creating a new one.
- Before any request, every command checks the local `SHA256SUMS` against the
  two files, that the README inside the archive is the one next to it,
  that `metadata.json` and `description.html` are the versions at the commit
  the package was built from, and that the state file belongs to `ZENODO_ENV`.
- `zenodo-draft`, `zenodo-status` and `zenodo-publish` compare the draft's
  files and metadata with the package. Metadata keys set only on the server
  (for example contributors added in the web form) count as a mismatch.
- `zenodo-publish` also needs the sha256 of the reviewed archive, and refuses
  a package built with uncommitted changes or with reports from another revision.
- `make zenodo-reports` builds into a temporary directory and replaces only
  `n28-comparison/` and `ligo-comparison/` once every report file is there;
  if the replacement fails halfway, the old ones are put back.
- The archive is byte-identical when rebuilt with the same Python and xz library.
- The metadata links to the tag `dataset-n16-v1.0.0` of this repository.
- Zenodo sets the publication date to the day the draft was created
  ([Zenodo help](https://help.zenodo.org/docs/deposit/describe-records/publication-date/)),
  so create the production draft on the day it is published.

## Project status

| Phase | Topic | Status |
| --- | --- | --- |
| 0 | Project bootstrap and documentation | ✅ Done |
| 1 | Docker environment ([#1](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/1)) | ✅ Done |
| 2 | GW150914 parfile fetch + test foundation ([#2](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/2)) | ✅ Done |
| 3a | qc0-mclachlan ET feasibility ([#10](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/10)) | ✅ Done |
| 3b-i | N=28 memory/time feasibility | ✅ Done (np=1 OMP=16, 50 GiB / ~16-day projection) |
| 3b-ii | N=16 rpar grid modification ([#9](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/9)) | ✅ Done (sphere_inner_radius enlargement, 1.84 sec/iter, 21 GiB peak, ~5.7-day ringdown projection) |
| 3c-1 | Checkpoint write/restart validation ([#3](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/3)) | ✅ Done (no POSIX lock at np=1; both walltime + terminate paths + recover succeed; steady state 0.89 sec/iter) |
| 3c-2 | Stage A run (0 → 100 M, 6.6h) ([#3](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/3)) | ✅ Done (6h51m, 100.013 M, peak 26.91 GiB) |
| 3c-3 | Stage B run (100 → 1000 M, +2.7 d) ([#21](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/21)) | ✅ Done (49h39m, 1000.01 M, peak 28.76 GiB) |
| 3c-4 | Stage C run (1000 → 1700 M, +27.9 h) ([#3](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/3)) | ✅ Done (27h54m, 1700.01 M, peak 22.79 GiB) |
| 4 | Orbit/waveform extraction + Zenodo N=28 comparison ([#4](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/4)) | ✅ Done (Stage A/B/C all overall_pass=True; ψ4 peak amplitude -1.79% / peak time -0.28 M) |
| 5 | 3D visualisation (optional, [#5](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/5)) | Not started |
| 6 | Comparison with LIGO observations ([#27](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/27)) | ✅ Done (N=16 full run 0 → 1700 M in one launch, 84h42m; χ_eff and χ_f within LIGO's 90% intervals; fit R² 0.75 / 0.72 against the PRL Fig. 1 data, same as N=28) |
| - | Zenodo dataset of the N=16 run ([#29](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/29)) | ✅ Published (version 1.0.0, [doi:10.5281/zenodo.25245718](https://doi.org/10.5281/zenodo.25245718)) |

## References

- Einstein Toolkit BBH Gallery: <https://einsteintoolkit.org/gallery/bbh/index.html>
- `docs/Binary Black Hole.pdf`: PDF copy of the page above (gitignored)
- LIGO discovery paper: [Phys. Rev. Lett. 116, 061102](http://dx.doi.org/10.1103/PhysRevLett.116.061102)
- LIGO data analysis paper: <http://arxiv.org/abs/1602.03840>
- GW150914 parameter file:
  <https://bitbucket.org/einsteintoolkit/einsteinexamples/raw/master/par/GW150914/GW150914.rpar>
- **Zenodo official N=28 diagnostic data** (Phase 4 comparison reference):
  <https://doi.org/10.5281/zenodo.155394>

## Data credits

- **GWOSC** (Phase 6): strain data, PRL 116, 061102 Fig. 1 data and GWTC-1
  parameter estimates for GW150914, obtained from the
  [Gravitational Wave Open Science Center](https://gwosc.org/events/GW150914/)
  under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  The data are used unmodified; the plots in `reports/ligo/` show
  whitened or band-passed versions made by this repository's scripts.
  Reference: R. Abbott et al. (LIGO Scientific Collaboration and Virgo
  Collaboration), "Open data from the first and second observing runs of
  Advanced LIGO and Advanced Virgo", SoftwareX 13 (2021) 100658,
  <https://doi.org/10.1016/j.softx.2021.100658>.
  Acknowledgement, as requested by GWOSC
  (<https://gwosc.org/acknowledgement/>):

> This research has made use of data or software obtained from the
> Gravitational Wave Open Science Center (gwosc.org), a service of
> the LIGO Scientific Collaboration, the Virgo Collaboration, and
> KAGRA. This material is based upon work supported by NSF's LIGO
> Laboratory which is a major facility fully funded by the National
> Science Foundation, as well as the Science and Technology
> Facilities Council (STFC) of the United Kingdom, the
> Max-Planck-Society (MPS), and the State of Niedersachsen/Germany
> for support of the construction of Advanced LIGO and construction
> and operation of the GEO600 detector. Additional support for Advanced
> LIGO was provided by the Australian Research Council. Virgo is funded,
> through the European Gravitational Observatory (EGO), by the French
> Centre National de Recherche Scientifique (CNRS), the Italian Istituto
> Nazionale di Fisica Nucleare (INFN) and the Dutch Nikhef, with
> contributions by institutions from Belgium, Germany, Greece,
> Hungary, Ireland, Japan, Monaco, Poland, Portugal, Spain. KAGRA
> is supported by Ministry of Education, Culture, Sports, Science
> and Technology (MEXT), Japan Society for the Promotion of Science
> (JSPS) in Japan; National Research Foundation (NRF) and Ministry
> of Science and ICT (MSIT) in Korea; Academia Sinica (AS) and
> National Science and Technology Council (NSTC) in Taiwan.

- **Zenodo N=28 reference** (Phase 4, 6): B. Wardell, I. Hinder and
  E. Bentivegna, "Simulation of GW150914 binary black hole merger using
  the Einstein Toolkit", <https://doi.org/10.5281/zenodo.155394>,
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  The data files are not modified. The comparison plots (Phase 4, 6) show them,
  and the strain computed from their ψ4, next to this project's run.

## License

This repository — the parfile generators, Docker setup, Makefiles, tests
and analysis scripts authored here — is licensed under the
[GNU General Public License v2.0 or later](LICENSE)
(`SPDX-License-Identifier: GPL-2.0-or-later`).

The Einstein Toolkit itself is **not redistributed** by this repository.
The Dockerfile fetches it from the upstream Bitbucket repositories at
build time, and ET is governed by its own license terms (mostly GPL/LGPL
on the individual thorns); see <https://einsteintoolkit.org> for details.
The official `GW150914.rpar` parameter file is likewise fetched at run
time and is not committed here.

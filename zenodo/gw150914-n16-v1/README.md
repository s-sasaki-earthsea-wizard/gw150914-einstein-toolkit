# GW150914 with the Einstein Toolkit: a low-resolution (N=16) run on one 16-core machine

Dataset version 1.0.0.

## What this is

This dataset holds the diagnostic output of one Einstein Toolkit simulation of the binary black hole merger GW150914.
It uses the parameter file of the Einstein Toolkit gallery example, run at resolution N=16 instead of the official N=28.
The run went from t = 0 to 1700 M in a single launch on one 16-core machine: 84 h 42 min of wall time and 29.71 GiB of peak memory.

It is meant as a worked example with measured costs, for anyone who wants to try GW150914 on their own computer.
It can also serve as a second resolution next to the official N=28 data ([doi:10.5281/zenodo.155394](https://doi.org/10.5281/zenodo.155394)).

This is a low-resolution reproduction.
Two resolutions are not enough to estimate a convergence order, and no accuracy is claimed beyond the comparisons reported below.

## How this run differs from the official simulation

The parameter file is the gallery's `GW150914.rpar` ([Bitbucket, commit `aef5165`](https://bitbucket.org/einsteintoolkit/einsteinexamples/src/aef516562cb5bf0726b826614e2b152f02d8cffb/par/GW150914/GW150914.rpar), sha256 `b2340b0ef8ad5f87646fd18a9acf48bcbdac40a4276cdaac384e8b557f1b0e75`), with these changes:

| Parameter | rpar | This run | Effect |
| --- | --- | --- | --- |
| `N` (rpar placeholder) | 28 in the official run | 16 | resolution |
| `Coordinates::sphere_inner_radius` | 51.40 M (computed by the rpar) | 85.66 M | grid layout |
| `IOScalar::outScalar_vars` / `outScalar_reductions` | memory only | adds the Hamiltonian and momentum constraints, with `norm2` and `norm_inf` | output only |
| `IO::checkpoint_dir`, `IO::recover_dir`, other `IO::checkpoint_*` | `../checkpoints`; the others at their defaults | `../checkpoints/gw150914-n16-stage-c`; every 2 h of wall time, keep 2 | none (the run was never restarted) |

With the official `sphere_inner_radius`, the run aborts at N=16.
At this resolution the buffer zones of the refined Carpet levels reach the boundary between the Cartesian patch and the spherical patches, and Interpolate2 stops the run.
The inner patch was therefore enlarged to a target of 77.14 M and rounded up, the way the rpar rounds its own value, to a multiple of 4 h0 = 8.566 M, giving 85.66 M.
(The Coordinates thorn itself requires only a multiple of h0/2 = 1.07 M.)
So this is not the official parameter file simply run at N=16.

`PROVENANCE.json` lists every change and the values of the rpar placeholders.

## The run

| Item | Value |
| --- | --- |
| Einstein Toolkit | ET_2025_05 ("Martin D. Kruskal", [doi:10.5281/zenodo.15520463](https://doi.org/10.5281/zenodo.15520463)), Cactus 4.18.0 |
| Build | Docker image based on `ubuntu:20.04`, gcc / gfortran 10.5.0; git commit of every checked-out repository in `PROVENANCE.json` |
| Parallelism | MPICH 3.3.2, 1 MPI process × 16 OpenMP threads |
| Machine | Intel Core Ultra 9 285H (16 cores, 1 thread per core); container limited to 80 GiB of memory |
| Evolution | t = 0 → 1700.013 M, stopped by `cctk_final_time`; one launch, no checkpoint restart |
| Wall time | 84 h 42 min, including the TwoPunctures initial data |
| Peak memory | 29.71 GiB (container memory from `docker stats`, sampled about every 31 s) |
| Run dates | 2026-12-11 21:29 UTC → 2026-12-15 10:12 UTC |
| Launched from | this repository at commit `ede3e94`, with `make resume-gw150914-n16-stage-c` |

The gallery reports 128 MPI processes for the official N=28 run ([gallery page](https://einsteintoolkit.org/gallery/bbh/index.html)).
On this machine, in N=28 tests that computed only the initial data, the 2- and 4-process configurations reached the 80 GiB limit, and the 1-process, 16-thread test completed with a 43 GiB peak.
This run kept 1 process × 16 threads.

## Contents

```text
GW150914_16/
  README.md              this file
  PROVENANCE.json        run, build and packaging details; parameter changes; repository commits
  SHA256SUMS             sha256 of every other file in this directory
  output/                files written by the simulation, unmodified
  reports/               comparisons with the official N=28 data and with LIGO observations
```

### `output/`

| File | Content |
| --- | --- |
| `BH_diagnostics.ah1.gp`, `BH_diagnostics.ah2.gp` | Apparent horizons of the two black holes (AHFinderDirect); from t = 936.7 M on, both follow the common horizon (see Known limitations) |
| `BH_diagnostics.ah3.gp` | Common apparent horizon, from its first detection at t = 925.145 M |
| `quasilocalmeasures-qlm_scalars..asc` | Quasi-local mass and spin of the horizons (QuasiLocalMeasures) |
| `puncturetracker-pt_loc..asc` | Puncture positions |
| `mp_psi4.h5` | Weyl scalar ψ4 decomposed into spin-weighted spherical harmonics (Multipole): l = 0–8, all m, at r = 100, 115, 136, 167, 214, 300 and 500 M; each dataset has columns t, Re, Im |
| `ml_admconstraints-ml_ham.*.asc`, `ml_admconstraints-ml_mom.*.asc` | Hamiltonian and momentum constraint violation: minimum, maximum, average, norm2, norm_inf |
| `systemstatistics-process_memory_mb.*.asc` | Process memory reported by Cactus |
| `carpet-grid.asc`, `carpet-timing..asc` | Grid structure and timing reported by Carpet |
| `TwoPunctures.bbh` | Initial-data metadata (masses, momenta, spins, ADM energy and angular momentum) |
| `GW150914_16.out` | Standard output and standard error of `cactus_sim` |
| `container-memory.log` | `docker stats` samples: Unix time, memory usage, limit, percentage |

Column descriptions are in the header of each ASCII file.
Units are geometric with M = m1 + m2 = 1.
In the LIGO comparison below, M corresponds to a detector-frame total mass of 72.16 M☉, so 1 M ≈ 0.355 ms.

Files that also exist in the official N=28 record keep the same names.
The N=28 record has no constraint output, and its common-horizon file `BH_diagnostics.ah3.gp` appears only in the later restart segments.

### `reports/`

| File | Content |
| --- | --- |
| `n28-comparison/pass_fail.json`, `n28-comparison/plots/*.png` | This run against the official N=28 data: orbit, horizons, ψ4 |
| `ligo-comparison/ligo_comparison.json`, `ligo-comparison/plots/*.png` | This run and the N=28 data against GWTC-1 parameters and LIGO strain |

Each plot and JSON names the repository revision that produced it.
Input paths in the JSON that pointed to this run's output directory on the build machine were replaced with `GW150914_16/output`; `PROVENANCE.json` records the replacement.
The comparison tool is called `compare_stage_c` and its JSON says `"stage": "C"` because it was first written for a run split into stages; here it is applied to the single full run.

## Results

### Against the official N=28 data

| Quantity | N=16 (this run) | N=28 (official) | Difference | Tolerance |
| --- | ---: | ---: | ---: | ---: |
| Merger time (common horizon found) | 925.145 M | 898.712 M | +2.94 % | ±5 % |
| Final mass M_f | 0.9518 | 0.9527 | −0.10 % | ±2 % |
| Final spin χ_f | 0.6930 | 0.6877 | +0.0054 | ±0.02 |
| Orbits before merger (from t = 0) | 6.26 | 6.12 | +0.15 | ±0.5 |
| Peak \|ψ4₂₂\| at r = 100 M | 7.21 × 10⁻⁴ | 7.34 × 10⁻⁴ | −1.79 % | ±10 % |
| ψ4₂₂ peak time after merger | 113.72 M | 113.99 M | −0.28 M | ±20 M |

M_f and χ_f are taken 50 M after the merger.
Over 50–500 M after the merger they drift by 0.004 % (M_f) and 0.0005 (χ_f).
The gallery quotes 6 orbits, a merger at 899 M, M_f = 0.95 and χ_f = 0.69.
The tolerances are this project's choice, not community standards.

### Against LIGO observations

| Quantity | LIGO (GWTC-1, 90 % interval) | N=16 | N=28 |
| --- | ---: | ---: | ---: |
| χ_eff | −0.01 (+0.12 / −0.13) | −0.034 | −0.034 |
| χ_f | 0.69 (+0.05 / −0.04) | 0.693 | 0.688 |
| M_f / M | 0.953 (ratio of medians) | 0.9518 | 0.9527 |
| q | 1.16 (ratio of medians) | 1.24 | 1.24 |

q and χ_eff are inputs, set by the initial data, and are the same in both runs.
M_f and χ_f are measured on the common horizon 50 M after the merger.

The (2, ±2) modes of the strain at r = 500 M, obtained from ψ4 by fixed-frequency integration without extrapolation, were fitted to the data of each detector in time, amplitude and phase.

| Fit R² | N=16 H1 | N=16 L1 | N=28 H1 | N=28 L1 |
| --- | ---: | ---: | ---: | ---: |
| Whitened strain | 0.58 | 0.46 | 0.58 | 0.46 |
| PRL 116, 061102 Fig. 1 data (35–350 Hz) | 0.75 | 0.72 | 0.75 | 0.72 |

The amplitude is fitted, not predicted.
R² is 1 − Σ(data − model)² / Σ data² over the fit window, without subtracting the mean.
The window is −0.20 to +0.05 s from GPS 1126259462.4 for the whitened strain, and 0.25 to 0.46 s on the time axis of the Fig. 1 data, whose zero is GPS 1126259462.0.
Each template is referenced to its own strain-amplitude peak before time, amplitude and phase are fitted independently in each detector.
The fitted R² values of N=16 and N=28 agree to two decimal places.
Whether the data could distinguish the two waveforms was not studied.

## Known limitations

- The resolution is low. The merger comes 2.94 % later than in the N=28 run.
- From t = 1200 M to 1700 M, \|ψ4₂₂\| at r = 100 M stops decaying in both runs and fluctuates around a late-time level. Its median over 100 M windows is 3–5 × 10⁻⁷ in this run (single samples up to 1.3 × 10⁻⁶) and 4–6 × 10⁻⁸ in the N=28 run, 6–11 times lower (`reports/n28-comparison/plots/psi4_22_amplitude.png`). The cause has not been investigated.
- ψ4 is extracted at finite radii and not extrapolated to infinity.
- The common horizon is searched for only from iteration 212515 (t ≈ 800 M) and first found at 925.145 M. At that time `ah1` and `ah2` are still the individual horizons, with centroids 0.44 M and 0.59 M from that of `ah3`. From t = 936.709 M on, at every output time shared with `ah3`, their centroids agree with it to 1.5 × 10⁻⁶ M and their irreducible masses to 1.4 × 10⁻⁷ M, so `ah1` and `ah2` no longer describe the individual black holes.
- At two samples about 5 M after the merger (t = 929.963 M and 930.927 M), the angular momentum `qlm_spin[2]` of the common horizon in `quasilocalmeasures-qlm_scalars..asc` has the opposite sign, so χ = J/M² is −0.694 and −0.689 there (`reports/n28-comparison/plots/chi_common.png`). Its magnitude, the horizon mass and the coordinate-based spin `qlm_coordspinz[2]` (+0.630 and +0.629) follow the neighbouring samples, whose χ is +0.685 and +0.686. χ_f is taken 50 M after the merger (t = 975.145 M) and does not use these samples. The N=28 data have no such samples. The cause has not been investigated.
- Between the merger and t = 1700 M, the centroid of the common horizon moves by 2.83 M in this run, against 0.31 M in the N=28 run. The cause has not been investigated.
- The peak memory comes from samples about 31 s apart, so shorter peaks may be missed.
- No convergence study. This dataset compares two runs that differ in resolution, in the size of the inner patch and in software version (Cactus 4.18.0 here, 4.3.0 in the N=28 run); such a pair cannot give a convergence order.

## Not included

| Item | Why | Where to get it |
| --- | --- | --- |
| `GW150914.rpar` and the generated `.par` | The rpar carries a copyright notice but no licence grant, and the `.par` is derived from it | Bitbucket link above; regenerate with the repository below |
| `formaline-jar.*` (Cactus build and run metadata) | It contains the full text of the `.par` | The relevant fields are in `PROVENANCE.json` |
| `cactus-source/` (Einstein Toolkit source archives written by Formaline) | Redistribution falls under the licence of each thorn | The Einstein Toolkit release above |
| 2D slices (`alpha`, `phi`, `trK`, `Psi4r`, `Psi4i`; about 8 GB) and grid coordinates | Size | Possibly in a later version |
| Checkpoints | Size (15 GB each), deleted after the run | — |

## How to reproduce

Code: <https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit>, tag `dataset-n16-v1.0.0`.

To run the simulation again:

```bash
make docker-build                     # build the Einstein Toolkit image (about 20 min on 16 cores);
                                      # also creates the output and checkpoint directories on the host
make docker-up
make fetch-parfile                    # fetch GW150914.rpar and check its sha256
make resume-gw150914-n16-stage-c      # N=16, 0 -> 1700 M; starts from initial data when no checkpoint exists
```

The run in this dataset was started with the last command, with no checkpoint present.
A new run writes to `gw150914-n16-stage-c/` in the output directory, and its logs go to `_logs/` with the start time in their names.

To compare a run with the N=28 data and with LIGO:

```bash
make fetch-zenodo-n28 extract-zenodo-n28 fetch-gwosc
make zenodo-reports ZENODO_RUN_DIR="$HOME/gw150914-output/gw150914-n16-stage-c" ZENODO_REPORT_DIR=reports/n16-rerun
```

Set `ZENODO_RUN_DIR` to the individual run directory under `SIM_OUTPUT_DIR`, such as `$HOME/gw150914-output/gw150914-n16-stage-c`.
`zenodo-reports` writes into a temporary directory and, once every report file is there, replaces only `n28-comparison/` and `ligo-comparison/` in `ZENODO_REPORT_DIR`.

`make zenodo-package` rebuilds this package; its defaults are this run's output directory and logs.
Packaging another run also needs that run's logs and its own `run-info.json`.
The archive is byte-identical when rebuilt with the same Python and xz library (`PROVENANCE.json` records the Python version).
See the repository README for details.

## How to cite

Please cite this dataset by its DOI on the Zenodo record.

The authors of the parameter file ask:

> We ask that if you make use of the parameter file or the example data, then please cite
> Simulation of GW150914 binary black hole merger using the Einstein Toolkit - https://doi.org/10.5281/zenodo.155394
> as well as the Einstein Toolkit, the Llama multi-block infrastructure, the Carpet mesh-refinement driver, the apparent horizon finder AHFinderDirect, the TwoPunctures initial data code, QuasiLocalMeasures, Cactus, and the McLachlan spacetime evolution code, the Kranc code generation package, and the Simulation Factory.

For the Einstein Toolkit release used here, cite [doi:10.5281/zenodo.15520463](https://doi.org/10.5281/zenodo.15520463); see also <https://einsteintoolkit.org/citation.html>.

## Licence and credits

This dataset is released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The comparison reports include values and curves derived from other people's data, used under CC BY 4.0 and credited in each plot:

- Official N=28 data: B. Wardell, I. Hinder, E. Bentivegna, "Simulation of GW150914 binary black hole merger using the Einstein Toolkit", Zenodo, [doi:10.5281/zenodo.155394](https://doi.org/10.5281/zenodo.155394).
- LIGO strain, the PRL 116, 061102 Fig. 1 data release and the GWTC-1 parameter estimates, from the [Gravitational Wave Open Science Center](https://gwosc.org/events/GW150914/). Reference: R. Abbott et al. (LIGO Scientific Collaboration and Virgo Collaboration), "Open data from the first and second observing runs of Advanced LIGO and Advanced Virgo", SoftwareX 13 (2021) 100658, [doi:10.1016/j.softx.2021.100658](https://doi.org/10.1016/j.softx.2021.100658).
- The observation and the parameter estimates are published in B. P. Abbott et al., "Observation of Gravitational Waves from a Binary Black Hole Merger", Phys. Rev. Lett. 116, 061102 (2016), [doi:10.1103/PhysRevLett.116.061102](https://doi.org/10.1103/PhysRevLett.116.061102), and "GWTC-1: A Gravitational-Wave Transient Catalog of Compact Binary Mergers Observed by LIGO and Virgo during the First and Second Observing Runs", Phys. Rev. X 9, 031040 (2019), [doi:10.1103/PhysRevX.9.031040](https://doi.org/10.1103/PhysRevX.9.031040).

Acknowledgement, as requested by GWOSC:

> This research has made use of data or software obtained from the Gravitational Wave Open Science Center (gwosc.org), a service of the LIGO Scientific Collaboration, the Virgo Collaboration, and KAGRA. This material is based upon work supported by NSF's LIGO Laboratory which is a major facility fully funded by the National Science Foundation, as well as the Science and Technology Facilities Council (STFC) of the United Kingdom, the Max-Planck-Society (MPS), and the State of Niedersachsen/Germany for support of the construction of Advanced LIGO and construction and operation of the GEO600 detector. Additional support for Advanced LIGO was provided by the Australian Research Council. Virgo is funded, through the European Gravitational Observatory (EGO), by the French Centre National de Recherche Scientifique (CNRS), the Italian Istituto Nazionale di Fisica Nucleare (INFN) and the Dutch Nikhef, with contributions by institutions from Belgium, Germany, Greece, Hungary, Ireland, Japan, Monaco, Poland, Portugal, Spain. KAGRA is supported by Ministry of Education, Culture, Sports, Science and Technology (MEXT), Japan Society for the Promotion of Science (JSPS) in Japan; National Research Foundation (NRF) and Ministry of Science and ICT (MSIT) in Korea; Academia Sinica (AS) and National Science and Technology Council (NSTC) in Taiwan.

The Einstein Toolkit itself is not redistributed here; its thorns carry their own licences.

This description and the packaging scripts were prepared with AI assistance.

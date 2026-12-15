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

The parameter file is the gallery's `GW150914.rpar` ([Bitbucket, commit `aef5165`](https://bitbucket.org/einsteintoolkit/einsteinexamples/src/aef516562cb5bf0726b826614e2b152f02d8cffb/par/GW150914/GW150914.rpar), sha256 `b2340b0e…0e75`), with these changes:

| Parameter | rpar | This run | Effect |
| --- | --- | --- | --- |
| `N` (rpar placeholder) | 28 in the official run | 16 | resolution |
| `Coordinates::sphere_inner_radius` | 51.40 M (computed by the rpar) | 85.66 M | grid layout |
| `IOScalar::outScalar_vars` / `outScalar_reductions` | memory only | adds the Hamiltonian and momentum constraints, with `norm2` and `norm_inf` | output only |
| `IO::checkpoint_*` | defaults | every 2 h of wall time, keep 2 | none (the run was never restarted) |

With the official `sphere_inner_radius`, the run aborts at N=16.
At this resolution the buffer zones of the refined Carpet levels reach the boundary between the Cartesian patch and the spherical patches, and Interpolate2 stops the run.
The inner patch was therefore enlarged to a target of 77.14 M, rounded up to the next multiple of the rpar grid step (4 h0 = 8.566 M) as the Coordinates thorn requires, giving 85.66 M.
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

The gallery reports 128 MPI processes for the official N=28 run ([gallery page](https://einsteintoolkit.org/gallery/bbh/index.html)).
On this machine, test runs at N=28 with 2 or 4 MPI processes hit the 80 GiB limit while computing the initial data, and 1 process × 16 threads did not (43 GiB).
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
| `BH_diagnostics.ah1.gp`, `BH_diagnostics.ah2.gp` | Apparent horizons of the two black holes (AHFinderDirect); after the merger both follow the common horizon (see Known limitations) |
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
In the LIGO comparison below, M corresponds to a detector-frame total mass of 72.2 M☉, so 1 M ≈ 0.356 ms.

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

The (2, ±2) modes of the strain at r = 500 M, obtained from ψ4 by fixed-frequency integration without extrapolation, were fitted to the data of each detector in time, amplitude and phase.

| Fit R² | N=16 H1 | N=16 L1 | N=28 H1 | N=28 L1 |
| --- | ---: | ---: | ---: | ---: |
| Whitened strain | 0.58 | 0.46 | 0.58 | 0.46 |
| PRL 116, 061102 Fig. 1 data (35–350 Hz) | 0.75 | 0.72 | 0.75 | 0.72 |

The amplitude is fitted, not predicted.
At this level of comparison, N=16 and N=28 cannot be told apart.

## Known limitations

- The resolution is low. The merger comes 2.94 % later than in the N=28 run.
- After the ringdown, \|ψ4₂₂\| at r = 100 M levels off around 10⁻⁶ in this run, while in the N=28 run it keeps falling below 10⁻⁷ (`reports/n28-comparison/plots/psi4_22_amplitude.png`). The cause has not been investigated.
- ψ4 is extracted at finite radii and not extrapolated to infinity.
- After the merger, the finders for the two individual horizons converge to the common horizon, so from then on `ah1` and `ah2` repeat `ah3`. The common horizon is searched for only from iteration 212515 (t ≈ 800 M) and first found at 925.145 M.
- Between the merger and t = 1700 M, the centroid of the common horizon moves by 2.83 M in this run, against 0.31 M in the N=28 run. The cause has not been investigated.
- The peak memory comes from samples about 31 s apart, so shorter peaks may be missed.
- No convergence study: only two resolutions exist.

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

```bash
make docker-build                     # build the Einstein Toolkit image (about 20 min on 16 cores)
make docker-up
make fetch-parfile                    # fetch GW150914.rpar and check its sha256
make resume-gw150914-n16-stage-c      # N=16, 0 -> 1700 M; starts from initial data when no checkpoint exists
```

The run in this dataset was started with the last command, with no checkpoint present.
The comparisons and this package are produced with `make zenodo-reports` and `make zenodo-package`.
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
>
> The LIGO Laboratory is supported by the National Science Foundation and operated jointly by Caltech and MIT. Any opinions, findings and conclusions or recommendations expressed in this material do not necessarily reflect the views of the National Science Foundation.

The Einstein Toolkit itself is not redistributed here; its thorns carry their own licences.

This description and the packaging scripts were prepared with AI assistance.

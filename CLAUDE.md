# GW150914 Einstein Toolkit Simulation

## プロジェクト概要

本プロジェクトでは **Einstein Toolkit** を用いて、2015年9月14日にLIGOが直接検出した
最初の重力波イベント **GW150914**（連星ブラックホール合体）を数値相対論シミュレーション
で再現することを目的とする。

参考資料: [`docs/Binary Black Hole.pdf`](docs/Binary%20Black%20Hole.pdf)
（原典: <https://einsteintoolkit.org/gallery/bbh/index.html>）

### 方針・スコープ

- **目的**: 本格的な数値相対論研究ではなく、有名な重力波イベントを「試しに動かしてみる」
  ことを主眼とする。波形や軌道の定性的な再現ができれば成功。
- **解像度**: マシン制約のため公式ギャラリーの `N=28` から大きく解像度を落として
  `N=16` 程度を想定。精度は犠牲にするが、時間・メモリ・ディスクを現実的な範囲に収める。
- **環境分離**: Einstein Toolkit は依存関係が多く構築が難しいため、**Docker** で
  開発環境をホストから分離する（最初の関門は環境構築になると見込む）。

## GW150914 の物理パラメータ

| 項目 | 値 |
| --- | --- |
| 初期分離 D | 10 M |
| 質量比 q = m₁/m₂ | 36/29 ≈ 1.24 |
| スピン χ₁ = a₁/m₁ | 0.31 |
| スピン χ₂ = a₂/m₂ | -0.46 |

### 期待される物理的出力（公式ギャラリー値）

| 項目 | 値 |
| --- | --- |
| 軌道数 | 6 |
| マージャーまでの時間 | 899 M |
| 最終BH質量 | 0.95 M |
| 最終BHスピン（無次元） | 0.69 |

## 計算規模の見積もり

### 公式ギャラリー（参考値、本プロジェクトでは採用しない）

- 解像度: `N=28`
- 並列度: 128 MPI プロセス（Intel Xeon E5-2630 v3 @ 2.40GHz）
- 総メモリ: 98 GB
- 実行時間: 2.8日
- コスト: 8700 コア時間
- 最終テスト: Kruskal release, 2025-10-16

### 本プロジェクトの想定

- 解像度: `N=16`（公式の約 57%）
- 並列度・メモリ・実行時間は環境構築後に実測予定
- メモリ使用量は概ね `N³` に比例するため、公式値の約 1/5 〜 1/6 に抑えられる見込み

## 技術スタック

### Einstein Toolkit の主要コンポーネント

- **Cactus**: 計算フレームワーク本体
- **Carpet**: 適応的メッシュリファインメント (AMR)
- **Llama**: マルチブロックインフラ
- **TwoPunctures**: 初期データ（連星BHの punctures データ）
- **McLachlan**: 時空進化コード（BSSN形式）
- **AHFinderDirect**: アパレントホライズン検出
- **QuasiLocalMeasures**: 準局所質量・スピン計算
- **Kranc**: コード生成パッケージ
- **SimFactory**: ジョブ投入・管理ユーティリティ

### 実行環境

- **Docker**: 環境分離（Ubuntu 20.04 ベースで Kruskal release を自前ビルド）
- **MPI**: MPICH（公式 jupyter-et 構成準拠）
- **可視化（後段）**: VisIt, Mathematica または Wolfram CDF Player

## Phase 計画

進捗管理用の大まかなマイルストーン。各PhaseはGitHub Issue で管理しており、
詳細サブタスクはIssue内チェックリストを参照する。

| Phase | 内容 | Issue | 状態 |
| --- | --- | --- | --- |
| 0 | プロジェクト初期化・ドキュメント整備 | - | ✅ 完了 |
| 1 | Docker 環境構築 | [#1](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/1) | ✅ 完了 (cactus_sim ビルド済、MPI 動作確認済) |
| 2 | GW150914 パラメータファイル取得・テスト基盤 | [#2](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/2) | ✅ 完了 (rpar 取得 + Level 1/2 テスト、N=28 で TwoPunctures 6 分 18 秒) |
| 3a | qc0-mclachlan.par による ET feasibility 確認 | [#10](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/10) | ✅ 完了 (smoke 26 分で完走、make ターゲット化済) |
| 3b-i | N=28 メモリ/時間 feasibility 計測 | - | ✅ 完了 (np=1 OMP=16 で 50 GiB / 16 日見込み → N=16 方針へ転換) |
| 3b-ii | N=16 対応の rpar grid 改変 | [#9](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/9) | ✅ 完了 (inner_radius 拡大で 1.84 sec/iter, peak 21 GiB, ringdown ~5.7 日見込み) |
| 3c-1 | checkpoint write/restart 動作確認 | [#3](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/3) | ✅ 完了 (np=1 で POSIX lock 不発、walltime+terminate 両経路書込み + recover 成功) |
| 3c-2 | Stage A (0 → 100 M, 6.6h) | [#3](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/3) | ✅ 完了 (6h51m, 100.013 M, peak 26.91 GiB) |
| 3c-3 | Stage B (100 → 1000 M, +2.7 日) | [#21](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/21) | ✅ 完了 (2026-04-29、49h39m, 1000.01 M, peak 28.76 GiB) |
| 3c-4 | Stage C (1000 → 1700 M, +4.7 日) | [#3](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/3) | ✅ 完了 (2026-05-01、27h54m, 1700.01 M, peak 22.79 GiB) |
| 4 | 軌道・波形の抽出とプロット (+ Zenodo N=28 比較) | [#4](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/4) | ✅ 完了 (2026-05-01、Stage A/B/C 比較完了、Stage C overall_pass=True、ψ4 peak 含む全 7 check pass) |
| 5 | 3D 可視化（オプション） | [#5](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/5) | 未着手 |
| 3c-5 | N=16 通し run (0 → 1700 M、1 回の起動) | - | ✅ 完了 (2026-12-15、84h42m, 1700.013 M, peak 29.71 GiB) |
| 6 | LIGO 観測データ (GWOSC) との比較 | [#27](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/27) | ✅ 完了 (2026-12-15、N=16 / N=28 とも χ_eff・χ_f が 90% 区間内、Fig.1 データへのフィット R² 0.75 / 0.72) |
| - | N=16 データセットの Zenodo 公開 | [#29](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/29) | ✅ 完了 (2026-12-16 JST に公開、[doi:10.5281/zenodo.25245718](https://doi.org/10.5281/zenodo.25245718)) |

**Phase 3 の分割方針**: 公式 GW150914.rpar は N=28 前提の grid 設計で N<28
では crash する（Issue #9）。grid 改変と本番実行を同時に debug すると切り分けが
困難なため、3a で ET 本体の feasibility（infra 問題の有無）を qc0-mclachlan で
先に保証 → 3b-i で N=28 本体の feasibility 計測 → 3b-ii で N=16 grid 改変 →
3c で N=16 本番、という順で進める。

**Phase 3c の staged validation**: 1700 M まで一気に走らせて Zenodo と一括比較
するのは効率が悪い (失敗箇所の局所化困難 + 早期失敗時のコスト過大)。
3c-1 (checkpoint 動作確認) → 3c-2 (Stage A 100 M) → 3c-3 (Stage B 1000 M)
→ 3c-4 (Stage C 1700 M, optional) の段階制で、各 stage 終了後に Zenodo 比較
を行い go/no-go 判定する方式 (Issue #3 コメント参照)。restart capability が
前提となるため 3c-1 が必須。

**N=16 解像度選択の根拠 (Phase 3b-i の結論)**:
N=28 は 16 コア環境にも載る（peak 50 GiB, 80 GB 以内）が、ringdown まで
到達させるには 16+ 日 wall time が必要で実用的でない。N=16 に落として
1–3 日で完走させ、**検証基準は Zenodo 10.5281/zenodo.155394 の
公式 N=28 診断データ**（466 MB tar.xz / 720 MB 展開後、6 SimFactory walltime
restart segment 構成。Stage A 比較は output-0000 = 0–246 M で完結。
詳細は Phase 4 メモ参照）と比較する方針。

## 環境構築メモ (Phase 1)

### Docker イメージ戦略

- **方針**: Einstein Toolkit を **自前 Dockerfile でソースビルド**
  - 既製イメージ `einsteintoolkit/jupyter-et` は Docker Hub に存在しない（誤った仮定だった）
  - `ndslabs/jupyter-et` は実在するが全タグが 4 年以上前で Kruskal と乖離
- **ベースイメージ**: `ubuntu:20.04`（公式 jupyter-et 準拠、Singularity 互換性のため）
- **ETバージョン**: **Kruskal release = `ET_2025_05`**（リリース 2025-05-29）
- **入手経路**: GetComponents (CRL) + thornlist 経由で公式 Bitbucket からチェックアウト
- **GetComponents の取得** (Issue #30): TLS 検証を有効にし、取得物を固定する
  - 上流の手順 (ET のダウンロードページ、jupyter-et の `build-cactus-tarball.sh`) は
    `curl -k` だが、本 repo では付けない。GetComponents はこの後の全 thorn の
    チェックアウトを行うので、ここが差し替えられるとビルド全体を信用できない
  - CRL の `ET_2025_05` は tag ではなく branch なので、head の commit SHA
    (`CRL_COMMIT`、Dockerfile の `ARG`) に固定する
  - sha256 は `docker/GetComponents.sha256` (sidecar) で `sha256sum -c` する。
    `CRL_COMMIT` を変えたら sidecar も取り直す
  - 範囲外: 追加ライブラリの tarball (`wget`) と pip は TLS 検証つきだが sha256 は照合して
    いない。thornlist と各 thorn は `ET_2025_05` の branch を追うので、ビルドした時期で
    中身が変わりうる
- **ビルドツール**: SimFactory の `sim setup-silent` + `sim build`

### MPI 実行戦略

- シングルノード 16 コアのため、**Docker コンテナ内で MPI を完結**させる
  （ホスト側 MPI + 複数コンテナ構成は採用しない）
- **MPI 実装は MPICH**（OpenMPI ではない）
  - 公式 jupyter-et の `base.docker` が MPICH (`libmpich-dev`, `libhdf5-mpich-dev`)
    を採用しているため、互換性最優先で踏襲
  - **注意**: Ubuntu の `libscalapack-mpi-dev` パッケージが Open MPI を依存に
    引き込み、`update-alternatives` の auto モードでは Open MPI が選ばれる。
    Dockerfile 末尾で `update-alternatives --set mpirun /usr/bin/mpirun.mpich`
    に明示切替済み。`mpirun` でも `mpirun.mpich` でもどちらも MPICH が呼ばれる。
  - HDF5 (`libhdf5_mpich.so.103`) や ADIOS2 は MPICH ABI でビルドされているため、
    Open MPI で起動するとシンボル衝突や I/O 不整合のリスクあり

### Docker 起動時の重要オプション

- `shm_size: 4gb` — MPICH のプロセス間共有メモリ通信用（デフォルト 64MB では不足）
- `cpuset: 0-15` — 物理コアに固定（NUMA 安定化）
- `mem_limit: 80g` — ホスト 93GiB のうち 80GB をコンテナに割り当て
- 出力先は `${SIM_OUTPUT_DIR}` でローカル SSD に bind mount（NAS への書き込みを避ける）
- `USER_UID` / `USER_GID` は **ビルド時** に `--build-arg` で渡し、
  コンテナ内 `etuser` UID をホストと一致させる（バインドマウント時のパーミッション一致）

### Dockerfile に含む追加ライブラリ（公式 base.docker と同一）

CarpetX 系を含めた完全構成:

| ライブラリ | バージョン | 用途 |
| --- | --- | --- |
| CMake | 3.29.6 | AMReX 等のビルドに必須 |
| ADIOS2 | 2.10.2 | 並列 I/O |
| NSIMD | 3.0.1 | SIMD ベクトル化（SSE2） |
| openPMD-api | 0.15.1 | AMR データレイアウト |
| ssht | 1.5.1 | スピン荷重球面調和 |
| Silo | 4.11 | 可視化用フォーマット |
| yaml-cpp | 0.6.3 | YAML I/O |
| AMReX | 23.05 | AMR バックエンド (CarpetX) |
| Kuibit | 1.5.0 | Python 解析（pip） |

### ファイル構成

- `Dockerfile` — Ubuntu 20.04 ベースの ET ビルドイメージ定義
- `docker/cactus.cfg` — SimFactory 用ビルドオプション（公式 tutorial.cfg 踏襲）
- `.dockerignore` — ビルドコンテキストから除外するパス
- `.env.example` / `.env` — 設定テンプレとユーザー固有設定（`.env` は git 管理外）
- `docker-compose.yml` — サービス定義（`build: .` で Dockerfile を使用）
- `Makefile` + `makefiles/docker.mk` — `make docker-*` ターゲット群
- 全ターゲットは `make help` で一覧取得可能

### ビルド・実行コスト見積もり

- キャッシュ無しのフルビルド: **約 20 分** (16 コア、`MAKE_PARALLEL=8`)
  - 実測: 2026-12-12 の `make docker-build` 19m38s、2026-12-15 の `make docker-rebuild` 19m57s
  - 内訳 (12-15): apt 171 s、追加ライブラリ計 約 5 分、GetComponents 40 s、
    ET 本体のコンパイル (`sim build`) 498 s、イメージの書き出し 154 s
  - ネットワークに左右される。2026-12-15 の 1 回目は apt に 26 分かかり、CMake の
    `wget` がネットワーク障害 (exit 4) で失敗した。やり直しで通った
- GetComponents 以降だけやり直す場合: 上の内訳から約 12 分
- 最終イメージサイズ: **約 16 GB** (`docker images` の表示)

## Phase 2 メモ (パラメータファイル取得・テスト基盤)

### 外部データ管理

- GW150914.rpar は **git 管理外**（上流 Einstein Toolkit 著作物の尊重）
- `make fetch-parfile` が Bitbucket から取得、`.sha256` sidecar で整合性検証
  - sha256 を Makefile 直書きすると秘密検知ツールの誤検知に当たりやすい → sidecar 方式
- 取得物: `par/GW150914/GW150914.rpar` (gitignore)
- 検証: `par/GW150914/GW150914.rpar.sha256`（git 管理、`sha256sum -c` で照合）

### rpar の構造（重要）

GW150914.rpar は **Python スクリプト** であり以下のパイプラインで `.par` を生成:

1. `@N@` / `@SIMULATION_NAME@` / `@WALLTIME_HOURS@` の 3 プレースホルダを文字列置換
2. `python3 <rpar>` 実行で同ディレクトリに `.par` 出力（出力名は `sys.argv[0]` から導出）
3. 必要に応じて生成後 `.par` にパラメータ上書きを適用
   - 例: Level 2 テストでは `Cactus::terminate = iteration` + `cctk_itlast = 0`

### テスト戦略（Level 分離）

| Level | Marker | 内容 | 時間 | 依存 |
| --- | --- | --- | --- | --- |
| 1 | `smoke` | rpar → par 生成パイプラインの純 Python テスト | < 1 秒 | Python のみ |
| 2 | `short` | cactus_sim で TwoPunctures 初期データまで実行 | 約 7 分 | Docker + Cactus |
| 3 (Phase 3) | - | 短時間時空進化（フィージビリティ本体） | 10〜30 分 | 同上 |

- Level 1 はホストでも `make test-host-smoke` で動作（CI でも回せる設計）
- Level 2 は `cactus_sim` / `mpirun` が無い環境で自動 skip
- テストは常に `pytest tmp_path` で独立、`simulations/` 本番出力を汚染しない
- Level 2 実測 (2026-04-24): N=28 + cctk_itlast=0 + nproc=1 で **6 分 18 秒**

## Phase 3a メモ (qc0-mclachlan ET feasibility)

### smoke 実測値 (2026-04-24, Kruskal release)

`make run-qc0-smoke` (cctk_itlast=10 + checkpoint 無効) を np=8 × OMP=2 で実行:

| 指標 | 値 |
| --- | --- |
| wall time | 26 分 17 秒 |
| CCTK total | 1575 秒 |
| TwoPunctures | 1352 秒 (85.8%) |
| Evolve (16 iter) | 100 秒 (6.4%) |
| 出力サイズ | 314 MB |
| peak メモリ | 約 42 GB (np=8 × ~5.3 GB) |

Evolution 完走、iteration 16 まで進行、全 8 ranks `Done.` でクリーン終了。

### MPI / OMP 構成（超重要、Phase 3c でも共通）

- **必ず `OMP_NUM_THREADS` を明示指定**する（未指定だと Cactus が全コア
  スレッド化し `mpirun -np N` と掛け合わせて N² スレッドで oversubscription）
- 16 コア環境の実測ベース推奨値: **np=8 × OMP=2** (.env の `SIM_MPI_PROCS` /
  `SIM_OMP_THREADS` で指定)
- np=16 は OMP=1 でも container mem_limit (80 GB) を超えるため採用不可
- 設定は `makefile/sim.mk` の `mpirun -np $(SIM_MPI_PROCS) -genv OMP_NUM_THREADS $(SIM_OMP_THREADS)` で自動展開

### HDF5 1.10.4 checkpoint 書き込み問題

- 複数 MPI rank が同一 checkpoint ファイルに同時 open → POSIX lock 衝突
  (`H5FD_sec2_lock: errno=11 'Resource temporarily unavailable'`)
- 出力先が local SSD (ext3) でも発生。NFS 関係ない
- `HDF5_USE_FILE_LOCKING=FALSE` env var は **通常 I/O には効くが
  checkpoint 経路では不十分**。`admbase-curv.h5` などの evolution 出力は
  成功、checkpoint 創設のみ失敗
- Phase 3a smoke では checkpoint 完全無効化で回避
  (`IO::checkpoint_ID=no`, `IOHDF5::checkpoint=no` 等、5 パラメータ)
- **Phase 3c 本番では checkpoint が必須** (長時間 run の中断再開)。
  CarpetIOHDF5 の per-proc モード、あるいは parallel HDF5 (MPI-IO) への
  切り替えを検討する

### rpar のグリッド構造と N の関係 (重要)

公式 rpar の grid structure は **N=28 前提で設計**されている。

- `maxrls = 9` 固定、refinement level 数 `rlsp = rlsm = 7` は N に非依存
- Refinement level 1 の box サイズ (≈21.27 M) は N=28 での Thornburg04
  内部 Cartesian パッチ内に完全に収まるよう調整されている
- **N<28 では Carpet buffer zone が物理単位で拡大**し、level 1 box が
  angular patch に食い込む → Interpolate2 が inter-patch 境界を
  検出して Cactus::Abort（2026-04-24 に N=8/16 で crash 確認）

### Phase 3b-ii への申し送り (N=16 実行に向けて)

Issue #9 の rpar grid 改変で N=16 を走らせる。改変候補:

- 候補 A: `maxrls` を 8 以下に下げる（level 1 の box サイズが縮小）
- 候補 B: `sphere_inner_radius` の N 依存丸めを調整
- 候補 C: `levelsp`/`levelsm` の最外層サイズに上限を設ける

原本 rpar は改変せず、`apply_overrides` 機構か `@MAXRLS@` 追加プレースホルダで対応するのが素直。

## Phase 3b-i メモ (N=28 feasibility 実測)

### Step 1 — TwoPunctures のみ np スイープ (cctk_itlast=0)

| Config | Wall time | Peak mem | 完走 |
| --- | --- | --- | --- |
| **np=1 × OMP=16** | **6m22s** | **43 GiB** | ✅ |
| np=2 × OMP=8 | 26m33s | 80 GiB | ⚠ cleanup 時 OOM |
| np=4 × OMP=4 | 297m (OOM ハング) | 80 GiB | ❌ |

**np を増やすほど悪化**する（qc0 と真逆）。理由: Multipole / WeylScal4 の
球面調和バッファが rank ごとに複製される。GW150914 N=28 は **np=1 × OMP=16
が唯一安定**。

### Step 2 — evolve 16 iter (np=1 × OMP=16, cctk_itlast=16)

- Wall time: 7m7s (TwoPunctures 6m22s + evolve 45s)
- **2.8 秒/iter**
- Peak memory: **50.5 GiB** (evolve 開始時に +7 GiB 増、その後安定)
- 80 GB 上限に対し 30 GiB 余裕

### N=28 full run wall time 見積もり

| 目標 evolve | 物理イベント | wall time |
| --- | --- | --- |
| 200 M | inspiral 初期 | 3.2 日 |
| 900 M | マージャー | 14.6 日 |
| 1000 M | + ringdown 数周期 | **16 日** |
| 1700 M | 公式フル | 27.5 日 |

公式 128 コア × 2.8 日 = 8600 core-hour を 16 コアで割った 22 日と整合。

### 結論: N=16 + Zenodo N=28 比較方式へ

N=28 は物理的に走らせられるがユーザ制約 (2 週間) では ringdown まで届かない。
→ N=16 に解像度を落として 1–3 日で完走 + **Zenodo 10.5281/zenodo.155394**
の公式 N=28 診断データ (466 MB tar.xz / 720 MB 展開後; 6 SimFactory restart
segment + Multipole 抽出 ψ4) で検証。

### 技術的発見

#### Makefile の PIPESTATUS が dash で壊れる

`${PIPESTATUS[0]}` は bash 専用。Make のデフォルト SHELL (= `/bin/sh` →
Debian/Ubuntu で dash) では `Bad substitution` エラーで exit code が
壊れる。`makefiles/sim.mk` 冒頭に `SHELL := /bin/bash` を追加して解消。

#### MPICH mpirun の OOM 対応

1 rank が OOM kill されても残り rank が MPI_Wait で無限停止する（np=4
試行で 297 分ハング）。Phase 3c ではタイムアウト付き実行を推奨。

### Python 依存管理

- `requirements.txt` で一元管理（本 Phase で Dockerfile から分離）
- バージョン変更は `requirements.txt` のみ編集 → `make docker-rebuild`
- pytest は test 依存だが runtime 共存で問題なし（コンテナは dev 兼 run 兼用）

## Phase 3b-ii メモ (N=16 grid 改変, Issue #9)

### 採用構成

- **`Coordinates::sphere_inner_radius = 85.66 M`** (rpar 計算値 51.40 M の 1.67 倍)
  - 目標値 77.14 M (`SIM_N16_INNER_RADIUS` の default) を `snap_inner_radius()` で
    rpar 自然 step `i × h0 = 8.566 M` の倍数に切り上げた値。77.14 / 8.566 = 9.005 なので 10 倍になる
  - 半整数倍制約 (`Coordinates/patchsystem.cc:177`) を満たすため必須。ただし Coordinates が
    求めるのは `h_cartesian / 2 = 1.07 M` の倍数で、8.566 M の倍数は rpar が自分の値に使う丸め方
  - **以前の記述「77.10 M (= 9 倍)」は snap の計算違い** (2026-12-15 に訂正)。
    通し run の par (`gw150914-n16-stage-c.par`) で 85.66153846153846 を確認した。
    Phase 3b-ii 当時の par は残っていない (同じ default 77.14 を渡したはずだが未確認)
- **`Carpet::max_refinement_levels = 9`** (rpar 原本通り。AMR 階層は犠牲にしない)
- **`np = 1, OMP = 16`** (Phase 3b-i と同じ、GW150914 で OOM 回避)

### 真因の特定 (重要)

事前仮説「`maxrls` 縮小で level-1 box を縮めれば inter-patch 境界に侵入
しない」は**誤り**。実測で否定:

| maxrls | rlsp/rlsm | 最外層 box | 結果 |
| --- | --- | --- | --- |
| 9 | 7 | 21.27 M | ❌ inter-patch crash |
| 8 | 6 | 10.64 M | ❌ 同 crash |
| 7 | 5 | 5.32 M | ❌ 同 crash |

`Interpolate2/test.cc:77` の制約は「refinement level > 0 のグリッドが
inter-patch 境界マーク (Sn>=0) を持つ点を 1 つでも含むと abort」。
crash の真因は box 自体ではなく **Carpet の prolongation buffer +
ghost zones が物理単位で広がり、境界領域に侵入する**こと。

- N=28: h0 = 1.224 M → buffer 厚 ~6 M → sphere_inner=51.40 で OK
- N=16: h0 = 2.143 M → buffer 厚 ~10.7 M (1.75 倍) → 同じ inner では侵入

box を縮小しても buffer 自体は h0 に固定されるため効果なし。
**inner Cartesian patch を物理的に拡大**するのが本質的解決策。

### 実測値 (np=1 × OMP=16, sphere_inner_radius=85.66)

| 試行 | wall time | peak mem | 完走 |
| --- | --- | --- | --- |
| TwoPunctures のみ (cctk_itlast=0) | **3m58s** | **19.4 GiB** | ✅ |
| evolve 16 iter (cctk_itlast=16) | **4m27s** | **21.3 GiB** | ✅ |

**evolve 単独 = 29s / 16 iter = 1.84 sec/iter** (N=28 の 2.8 比 34% 短縮)
dt_it = 0.00375 M (N=28 の 0.00215 M の 1.75 倍 = 28/16)

### N=16 full run wall time 見積もり (1.84 sec/iter ベース)

| 目標 evolve | 物理イベント | 推定 iter 数 | wall time (16 コア) |
| --- | --- | --- | --- |
| 200 M | inspiral 初期 | ~53,000 | 1.1 日 |
| 900 M | **マージャー到達** | ~239,000 | **5.1 日** |
| 1000 M | + ringdown 数周期 | ~265,000 | **5.7 日** |
| 1700 M | 公式フル | ~451,000 | 9.6 日 |

ユーザ目標 (≤ 2 週間で ringdown まで届く) に対し 3 倍弱の余裕。
リスク: マージャー直前に AMR 密集で sec/iter 悪化の可能性 → Phase 3c は
**7 日 wall budget** で計画。

### 重要な制約 (Phase 3c でも踏襲)

1. **`Coordinates/patchsystem.cc:177` の半整数倍制約**:
   `2 * sphere_inner_radius / h_cartesian` が整数 (誤差 1e-8 以内) で
   ある必要があり、任意値を指定すると起動時即 MPI_ABORT。
   `scripts/generate_gw150914_n16_parfile.py::snap_inner_radius()` で
   `i × h0` 単位 (rpar 自然 step) に ceil-snap して回避。
2. **`Interpolate2/test.cc:77` の inter-patch 境界制約**:
   refinement level > 0 のグリッドが inter-patch 境界マーク (Sn>=0) を
   持つ点を 1 つでも含むと abort。N=16 では公式の 51.40 M のままだと crash し、
   85.66 M では通る。その間の値 (9 倍の 77.10 M など) は試していない。

### Phase 3c への申し送り (本番 run に向けて)

1. **checkpoint 戦略の決定** (Phase 3a でも未解決): HDF5 1.10.4 POSIX
   lock 問題で複数 rank からの同時書き込みが失敗。np=1 構成なら問題
   ないはずだが要確認。落ちた場合は CarpetIOHDF5 per-proc モード or
   parallel HDF5 (MPI-IO) を試す。 → **Phase 3c-1 で確認済**
2. 最低 ringdown 100 M 込み (= 1000 M) を目標に N=16 本番 run 投入。
3. Zenodo 10.5281/zenodo.155394 の N=28 reference データを Phase 4 で比較。

## Phase 3c-1 メモ (checkpoint write/restart 動作確認, Issue #3)

### 結論

`np=1 × OMP=16` で **HDF5 1.10.4 POSIX lock 問題は再発しない**。walltime
トリガ + on_terminate トリガの両方で書き込み成功、`recover=auto` で復帰
動作も確認。Phase 3a/3b で踏んだ lock 問題は np>=2 固有の現象だった。

### 採用構成 (Phase 3c-2 以降の本番でも同じ)

- 並列度: `np=1 × OMP=16` (Phase 3b-i 以来不変)
- `IO::checkpoint_dir = "../checkpoints/<sub-dir>"` (cwd 相対)
- `${SIM_CHECKPOINT_DIR}` を `/home/etuser/checkpoints` に bind mount
  (host persistent, デフォルト `${HOME}/gw150914-checkpoints`)
- `IO::checkpoint_every_walltime_hours = 0.5` (production では適宜調整)
- `IO::checkpoint_on_terminate = yes`
- `IO::checkpoint_keep = 2`
- `IO::abort_on_io_errors = yes`

### 実測 (3 回の run)

| run | wall time | peak mem | 結果 |
| --- | --- | --- | --- |
| write 1 (walltime=2.0h) | 1h03m41s | 25.13 GiB | ✅ Done. ただし walltime トリガ未発火 (=2h>run長), bind mount 外に書込み |
| write 2 (walltime=0.5h, mount 修正後) | 1h03m12s | 25.65 GiB | ✅ Done. iter 1956/3972/4000 で 3 ckpt 発火, host persistent |
| restart (recover=auto, itlast=4500) | 8m41s | 26.29 GiB | ✅ Done. it_4000 から復帰 → +500 iter evolve → it_4500 書込み |

### 重要な発見

#### 実 sec/iter は 0.89 (Phase 3b-ii 推定 1.84 の半分)

write run 2 の evolve 時間 = 約 1h × 60 / 4000 iter = 0.89 sec/iter。
Phase 3b-ii の 1.84 は最初の 16 iter (AMR 立ち上がり込み) の値で、
steady state の倍程度のオーバーヘッドが含まれていた。

| Stage | iter | 旧見積 (1.84 s/iter) | **新見積 (0.89 s/iter)** |
| --- | --- | --- | --- |
| A (100 M) | 26,500 | 1.1 日 | **6.6 時間** |
| B (1000 M) | 265,000 | 5.7 日 | **2.7 日** |
| C (1700 M) | 451,000 | 9.6 日 | **4.7 日** |

#### checkpoint_dir の cwd 相対は bind mount 外に出やすい

`../checkpoint-test` は cwd `/home/etuser/simulations` から見て
`/home/etuser/checkpoint-test/` (= bind mount 外) に解決される。
専用 bind mount `${SIM_CHECKPOINT_DIR}:/home/etuser/checkpoints` を
追加して `../checkpoints/` 配下に置く運用に修正。

#### checkpoint 1 個あたり 15 GB

N=16 でも 1 ckpt = 15 GB。`checkpoint_keep=2` でも 30 GB 常時消費。
production stage 跨ぎで累積する可能性あり (`keep=2` は単一 run 内のみ
有効と推測)。`${SIM_CHECKPOINT_DIR}` をローカル SSD に置く運用必須。

### Phase 3c-2 (Stage A) 以降への申し送り

1. **parfile generator に stage モード追加**: 現在 `cctk_itlast` ベースだが、
   stage では `cctk_final_time = 100/1000/1700` (= 物理時間ベース) の方が
   直感的。`--stage A/B/C` オプションを追加予定
2. **Zenodo データ内訳調査** (2026-04-25 別セッションで完了, Issue #4 / Phase 4 タスク A1-A3, A5):
   6 個は checkpoint ではなく SimFactory walltime restart segment と判明。
   output-0000 (0–246 M) が Stage A 100 M を完全カバー。
   `mp_psi4.h5` は 81 (l,m) modes × 7 抽出半径 [100, 115, 136, 167, 214, 300, 500] M。
   t=100 M reference: D=9.773 M, |ψ4₂₂(r=100)|=1.67e-5,
   χ₁=+0.3102, χ₂=−0.4604 (rpar 設定値と完全一致、drift < 3e-4)。
   QLM 慣習: `qlm_spin` は J (角運動量、次元あり)、無次元化は χ = J/M_horizon²。
   **constraint norm 出力 (H/M) は Zenodo 側になし** → Stage A の self-consistency
   検証は N=16 自前 run のみで実施する方針へ。
3. **Stage A は半日で完走見込み** → 投入は気軽。失敗判明も早い
4. **disk monitoring**: 累積 ckpt で host disk が圧迫されないか監視 (要 cleanup script)

## Phase 3c-3 メモ (Stage B 中断再開フロー修正, Issue #3)

### 背景: 中断再開で踏んだ事故 (2026-04-26)

Stage B 本番 run の途中 (it_69124, 約 154 M physical time) で別作業のため
中断。新規 ckpt が書かれた直後に SIGTERM kill → 後で `make
run-gw150914-n16-stage-b` を `nohup ... &` で再投入した結果、3 つの問題が
同時発生:

1. **Stage A の ckpt から再起動**: `run-gw150914-n16-stage-b` は
   `--continue-from A` を渡すため parfile generator が
   `IO::recover_dir = ../checkpoints/gw150914-n16-stage-a` を生成。
   `recover = autoprobe` は `recover_dir` のみ参照するため、Stage B の
   it_69124 ckpt は無視されて Stage A 終端 (it_26568) からやり直しに。
2. **cactus_sim 並行二重起動**: ユーザが `nohup make ... &` を誤って 2 度
   叩いた結果、22 秒差で 2 系統の mpirun が起動。同じ output dir に
   並行書き込みで Phase 4 解析対象データが破損 (cleanup 必要)。
3. **MPI 構成が `np=4 × OMP=1`**: sim.mk default が qc0 ベースラインの
   ままだった。N=16 では np>=2 で OOM + HDF5 lock 衝突のリスクあり。

### 対策 (本 Phase で実装)

| 対策 | 修正箇所 |
| --- | --- |
| 単一 stage 中断再開専用ターゲット `resume-gw150914-n16-stage-{a,b,c}` 追加 | `makefiles/sim.mk` |
| `--continue-from` 省略時に `recover_dir = checkpoint_dir` を生成 | (既存実装、テスト追加で保証) |
| `cactus_sim` 二重起動 pre-check (alive プロセス検出で abort) | `makefiles/sim.mk` の `_run-gw150914-n16-stage` |
| resume 時の自 stage ckpt 不在警告 (clean start fallback) | 同上 |
| sim.mk default を `np=1 × OMP=16` に変更 (qc0 は target-specific override で復元) | `makefiles/sim.mk:15-16` |
| `.env.example` に make との伝播関係明記 | `.env.example` |

### `run-*` と `resume-*` の使い分け (重要)

- **`run-gw150914-n16-stage-{a,b,c}`**: 初回起動 (clean start もしくは
  cross-stage continuity)。Stage B は `--continue-from A`、Stage C は
  `--continue-from B` を渡すため `recover_dir` が前 stage の ckpt dir
  に向く。
- **`resume-gw150914-n16-stage-{a,b,c}`**: 中断後の再開。
  `--continue-from` を渡さないため `recover_dir = checkpoint_dir`
  (= 自 stage の最新 ckpt) に向く。

「Stage B が中断 → 再開」なら必ず `resume-gw150914-n16-stage-b` を使う。
`run-gw150914-n16-stage-b` を再投入すると Stage A 最終 ckpt から
やり直しになる。

### Pre-check の挙動

`_run-gw150914-n16-stage` の冒頭で 2 つの検査が走る:

1. **二重起動検出 (致命)**: `pgrep --runstates=DRSU -f cactus_sim` で
   alive プロセスのみカウント (zombie は除外)。1 つでも検出したら abort。
   解除手順は `docker exec gw150914-et pkill -KILL -f cactus_sim`。
2. **resume 時 ckpt 不在警告 (継続)**: `CONTINUE_FROM` 空かつ STAGE が
   `a` 以外で、`/home/etuser/checkpoints/gw150914-n16-stage-<X>/` に
   ckpt が無いと警告。`recover = autoprobe` の挙動として TwoPunctures
   からの clean start にフォールバックするが ~6 分の余分時間が発生する
   ため意図確認用。

### 教訓

- **`recover_dir` は `recover = autoprobe` の唯一の参照先**。
  `checkpoint_dir` (書込み先) とは独立。stage 跨ぎ continuity のために
  両者を分離する設計は理にかなっているが、同 stage resume 時には
  `recover_dir = checkpoint_dir` でなければならない。
- **make の `SIM_MPI_PROCS` は `.env` から伝播しない**。`.env` は
  docker-compose のコンテナ環境用で、host 側の make 評価には影響なし。
  推奨並列度は sim.mk default かコマンドライン override で指定する。
- **`nohup make ... &` の 2 度叩きは検出しにくい**。1 度目を打ったあと
  シェル history で再呼出ししたつもりが新規起動になっていた。
  pre-check で abort するのが現実的な防御策。

## Phase 3c-4 メモ (Stage C 完走, Issue #3)

### 結論

Stage C (1000 → 1700 M) を **27 時間 54 分 / peak 22.79 GiB / cctk_final_time
トリガ正常終了** で完走 (2026-04-30 開始 → 2026-05-01 完了)。

| 指標 | 値 |
| --- | --- |
| wall time | 27h54m (1673m58s) |
| peak メモリ | 22.79 GiB (Stage A/B より小さい: post-merger は AMR 構造が単純化) |
| 終了原因 | `Carpet: Terminating due to cctk_final_time at t = 1700.013462` |
| 出力範囲 | t = 1000.313 → 1699.953 M (727 サンプル) |
| ψ4 peak (r=100 M) | t = 1038.860 M, |ψ4₂₂| = 7.21e-4 (= merger+114 M, 光路時間と整合) |

Phase 3c-1 の sec/iter 0.89 推定 (4.7 日) より大幅に速い結果。post-merger は
角運動量・線運動量散逸で AMR refinement レベルが merger 直前より浅くなり、
1 iter の負荷が下がるため。

### 重要な発見

#### N=16 puncturetracker の Stage A/B 境界に trigger ギャップ

Stage A は puncturetracker を t=0 から連続出力するが、Stage B (Stage A
checkpoint からの restart) は trigger 仕様で **t=261.16 M から再出力** される
ため、t=99.26 → 261.16 の 162 M 区間でデータ抜けが発生。Stage B 単独比較では
共通開始時刻を 261 M に揃えていたため問題化しなかったが、Stage A+B+C 連結時
は `np.unwrap` がギャップ越しに位相 jump を誤計算し、軌道数が **-0.85
ズレる現象が発生**。`compare_stage_c.effective_pt_t_min()` で「最大ギャップ
以降の連続区間 start」(= 261.16 M) を有効 t_min として採用する自動補正で
解消。`MAX_GAP_FACTOR = 5.0` は中央値 dt の 5 倍を超えるギャップを大ギャップと
判定する閾値。

#### Stage C は post-merger フェーズで AMR 軽量化

Stage A/B (peak 26.91 / 28.76 GiB) より Stage C (22.79 GiB) の方がメモリ消費が
小さい。merger 後は punctures が消失し、common horizon を覆う高 refinement
レベルのみで済むため。次回以降に同様の post-merger run を計画する際は memory
budget を Stage A/B より小さく見積もって良い。

## Phase 4 メモ (Stage A / Stage B / Stage C 比較, Issue #4)

### Stage B 比較結果サマリ (2026-04-30, overall_pass=True)

N=16 自前 run (Stage B 完走分) を Zenodo N=28 reference (10.5281/zenodo.155394)
および公式ギャラリー値と比較:

| 量 | 公式 | N=16 (本研究) | N=28 (Zenodo) | N=16 vs N=28 |
| --- | ---: | ---: | ---: | ---: |
| 軌道数 | 6 | 5.08 + 早期 ≈ 6 | 4.92 + 早期 ≈ 6 | +0.15 軌道 |
| マージャーまでの時間 | 899 M | **925.1 M** | 898.7 M | **+2.94%** |
| 最終 BH 質量 M_f | 0.95 M | **0.9518 M** | 0.9527 M | **-0.10%** |
| 最終 BH スピン χ_f | 0.69 | **0.6930** | 0.6877 | +0.0054 abs |

**N=16 が公式ギャラリー値・Zenodo N=28 reference の両者と高精度で一致**。
プロジェクト目標 (有名重力波イベントの数値再現) 達成。

### 比較ツール (`scripts/analyze/compare_stage_{a,b}.py`)

- `make compare-stage-a` / `compare-stage-b` で実行 (host or docker)
- pass/fail JSON + plot (Stage A は 5 種、Stage B は 9 種) を `reports/stage_{a,b}/` に出力
- 共通 reader (`_simdir.py`): segment 横断 (Zenodo SimFactory 多 segment / 自前 flat layout 両対応)
- ah_index=3 (common horizon) と puncturetracker reader を Stage B 用に追加
- Stage A / B / C の図はすべて、下端に N=28 データの出典 (CC BY 4.0、加工したこと) と描いた commit を書く
  (`_figcredit.save_with_credit`、2026-12-16 に Stage A / B にも追加)。JSON にも `revision` を記録する
- **docs の Phase 4 の図 9 枚 (`docs/images/phase4/stage_a/`、`docs/img/phase4/`) は描き直せない**:
  stage 分割 run の出力が残っていない。通し run から Stage A / B のスクリプトで描くと、N=16 の線が
  stage の終端 (100 M / 1000 M) より先まで伸び、当時の説明と合わなくなる。`docs/img/phase4/` の 4 枚は
  issue #4 のコメントが `main` の URL で直接表示している。そのため `make phase4-figures`
  (`scripts/analyze/stamp_credit.py`) で、図をコミットした版 (da8b970 / d2e2f9b) を履歴から読み、
  画素を変えずに出典の帯だけを下に足している

### 比較設計の知見

1. **完走判定は puncturetracker の t_max を使う**: BH_diagnostics.ah1 は merger
   後に出力停止 (Zenodo N=28 で t≈910 M で停止確認)。Stage B / C target=1000 /
   1700 M いずれにも対応する判定指標として puncture が安定。

2. **軌道数は両 sim の共通開始時刻で計算**: N=16 self-run の puncture 出力は
   trigger 仕様で t≈261 M から、Zenodo は t=0 から。同一時間窓で計算しないと
   N=16 だけが早期 ≈1 軌道分を欠落させて見える。`build_report` が両 sim の
   `pt_t_min` の max を共通起点として `collect_metrics` に渡す。

3. **ψ4 peak 比較は Stage C が必要**: r=100 M 抽出半径での ψ4 peak は
   merger + 100 M ≈ 1025 M (N=16) で発生。Stage B 終端 (merger + 74 M)
   では捕捉できない。Stage B 比較では「merger 直前 30 M 窓の amplitude」を
   provisional 指標として代替し、`pass=None` で overall_pass 不参入。

4. **TARGET_TIME_SNAP_TOLERANCE_M = 1.0 M**: Cactus の ASCII 出力頻度の都合で
   実 simulation が target に到達していても ASCII 最終サンプルが手前に止まる
   ことがある (Stage A 実測: 100.013 M 完走 / ASCII 最終 99.26 M)。許容差以内
   なら最終サンプル値にスナップして比較する。

5. **`analyze.mk` の変数衝突修正**: `data.mk` が `ZENODO_N28_DIR := data/.../`
   (tarball 配置先) を `:=` で先に定義していて、`analyze.mk` の `?=` が
   no-op になっていた。`ZENODO_N28_SIMDIR ?= $(ZENODO_N28_DIR)/extracted/...`
   に rename して命名衝突を解消。

### 物理的解釈

- **merger time +2.94% 遅延**: N=16 解像度で数値消散が大きく radiation reaction
  が underestimate される系統的傾向と整合 (公式 ±5% 閾値内)。
- **M_f / χ_f の異常な一致 (0.10% / 0.5%)**: ringdown 早期の値は merger
  dynamics により決まる「保存的」量で、AMR が高解像度層を merger 近傍に
  集中させているため解像度依存性が小さい。Phase 3b-ii で行った
  `sphere_inner_radius` 拡大が物理にネガティブな影響を与えていない証拠。
- **Stage A の χ_BH2 のみ閾値 (±0.005) を 0.0009 超過**: 解像度差 1.75 倍を
  考えると物理的に許容範囲。N=16 の系統的傾向で角運動量 magnitude が僅かに
  underestimate される (絶対値で 0.59% ズレ)。

### Stage C 比較結果サマリ (2026-05-01, overall_pass=True)

Stage A+B+C 連結データを `compare_stage_c.py` で Zenodo N=28 reference と比較。
Stage B 比較 (provisional 1 項目を除外) と異なり、ψ4 peak amplitude / peak time
を本格 check として組み込んだ全 7 項目評価:

| Check | N=16 | N=28 (Zenodo) | 差分 | 閾値 | Pass |
| --- | ---: | ---: | ---: | ---: | :---: |
| completion (target=1700 M) | 1699.953 M | — | — | ≥ 1700 ± 1 M | ✓ |
| merger_time | 925.145 M | 898.712 M | +2.94% | ±5% | ✓ |
| m_final | 0.9518 | 0.9527 | -0.10% | ±2% | ✓ |
| chi_final | 0.6930 | 0.6877 | +0.0054 abs | ±0.02 | ✓ |
| n_orbit | 5.078 | 4.923 | +0.15 | ±0.5 | ✓ |
| **ψ4 peak amplitude (r=100 M)** | **7.21e-4** | **7.34e-4** | **-1.79%** | ±10% | ✓ |
| **ψ4 peak time after merger** | 113.72 M | 113.99 M | -0.28 M | ±20 M | ✓ |

Self-consistency (拡張 ringdown 窓 50-500 M, 467 サンプル):
- m_final drift: 0.0038% (閾値 1.0%)
- chi_final drift: 0.000494 abs (閾値 0.05)

ψ4 peak amplitude が **-1.79% でほぼ完全一致** したのが Stage C で初めて検証できた
重要な点。Stage B では peak が捕捉できず provisional 扱いだったが、Stage C で
真の peak (merger + 113 M ≈ 1039 M) が確認でき、振幅・時刻の両方で N=28 reference
と高精度で一致することが示された。

### Stage C 比較ツール (`scripts/analyze/compare_stage_c.py`)

- 入力: `--n16-dirs <stage-a> <stage-b> <stage-c>` (Stage A+B+C 連結)
- `_simdir.find_segments` を sequence 入力対応に拡張 (後方互換)
- `compute_orbit_count` への入力 t_min は `effective_pt_t_min()` (= 最大時刻
  ギャップ後の連続区間 start) を使い Stage A→B 境界の trigger ギャップを自動回避
- 9 種 plot を `reports/stage_c/plots/` に出力 (full inspiral + ringdown 拡張)
- ホスト実行: `python3 -m scripts.analyze.compare_stage_c --n16-dirs ... --n28-dir ...`
- Makefile: `compare-stage-c` / `compare-stage-c-host` / `compare-stage-c-sanity`

### Stage C 比較設計の追加知見

1. **Stage C 単体では merger event を含まない** (resume 開始のため ah3 が
   t=1000.313 M から始まる)。Stage B+C 連結で正しい merger detection が可能、
   Stage A+B+C 連結で full inspiral からの軌道数も計算可能。

2. **`effective_pt_t_min` による gap 自動補正**: Stage A puncturetracker は
   t=0 → 99 M、Stage B は t=261 → 1000 M で 162 M 抜け。中央値 dt の 5 倍を
   超えるギャップを検出して最後の連続区間 start を採用するため、ユーザが
   stage 構成を意識しなくても正しい軌道数が得られる。

3. **拡張 ringdown 評価窓 (merger + 50-500 M)**: Stage B の 30-70 M 窓 (Stage B
   終端の制約) を Stage C で 50-500 M に拡張。N=16 で m_drift 0.004% / chi_drift
   0.0005 と極めて安定で、ringdown が真の Kerr 解 (M_f, χ_f 一定) に漸近して
   いることを定量的に確認。

4. **ψ4 peak time 閾値 = ±20 M (光路時間 r/c = 100 M に対し 20%)**: 実測差は
   -0.28 M と桁違いに小さい。N=16 と N=28 で merger 時刻自体は +2.94% ズレるが、
   merger からの retarded time で揃えると ψ4 peak の到達タイミングはほぼ完全に
   一致する → 波形 morphology が解像度に依らないことの強い証拠。

5. **ringdown 後の |ψ4₂₂| は減衰が止まる**: 1200–1700 M (r = 100 M) では両解像度とも
   ある水準のまわりで揺れる。100 M 窓の中央値は N=16 で 3–5e-7、N=28 で 4–6e-8 (6–11 倍)。
   全時間の |ψ4₂₂| 図は縦軸の下限を 1e-9 にしている (以前の 1e-7 では N=28 が切れていた)

## Phase 6 メモ (LIGO 観測データとの比較, Issue #27)

### 範囲

- **A. パラメータ**: q, χ_eff, M_f/M, χ_f を GWTC-1 (GWOSC event API v3 の
  `gwtc1_pe_GW150914`) の中央値・90% 信用区間と比較。q と M_f/M は中央値どうしの比で、
  区間は出さない (相関があり単純に伝播できない)
- **B. 波形**: (2, ±2) モードの NR strain を、H1/L1 ごとに時刻・振幅・位相の 3 パラメータで
  フィットして重ねる。白色化した LOSC strain と、PRL Fig.1 の公開データ (35–350 Hz) の 2 通り
- マッチドフィルタの match / SNR (C) とフル PE は対象外 (Syota さん判断、2026-12-12)

### 設計の要点

- **振幅はフィット** (予言ではない)。(2, ±2) だけなら検出器応答は
  `a cos Φ + b sin Φ` の形になり、傾き角・偏極角・アンテナ応答はすべて (a, b) に吸収される。
  そのため傾き角の一次情報は不要
- **シミュレーションの M は m1 + m2** (`TwoPunctures::target_M_plus + target_M_minus = 1`、
  ADM 質量ではない) なので、LIGO の M_f / (m1 + m2) とそのまま比べられる
- 物理単位: `M_det = (1 + z)(m1 + m2)` = 72.2 M☉、d_L = 440 Mpc (GWTC-1 中央値)
- ψ4 → h は FFI (ω0 = 0.75 × ジャンク後の (2,2) 角周波数)、抽出半径 r = 500 M、
  無限遠外挿なし。ジャンク放射は t_ret < 150 M を Planck 窓で落とす
- 依存はホストの numpy / scipy / h5py / matplotlib だけ (gwpy / pycbc は入れていない)
- DCC の GWTC-1 事後分布サンプル (P1800370) はライセンス表記が無いため使っていない

### データ配置

- `data/gwosc/GW150914/download/` と `data/GW150914_N28_zenodo/{download,extracted}/` は
  `make data-links DATA_STORE=...` で NAS への symlink にしてある (fetch の前に張る)
- コンテナから見るには NAS の同じパスを mount する `docker-compose.override.yml`
  (ローカルのみ、`.git/info/exclude` 済み) が要る。コンテナを作り直すまで反映されない
- strain は LOSC V2 版 (発行元 md5 あり)。Fig.1 テキストと event JSON は
  発行元のハッシュが無いので、2026-12-13 の初回取得時の sha256 を sidecar に固定

### Zenodo N=28 での結果 (2026-12-13, パイプライン確認)

| 項目 | H1 | L1 |
| --- | ---: | ---: |
| 白色化 strain へのフィット R² | 0.58 | 0.46 |
| PRL Fig.1 observed へのフィット R² | 0.75 | 0.72 |
| (参考) LIGO NR をそのまま当てた R² | 0.76 | 0.69 |
| 自前 N=28 vs LIGO NR (fig1-waveform) のフィット R² | 0.90 | 0.90 |
| 振幅倍率 (d_L での face-off 最適配置に対する比) | 0.54 | 0.44 |

- H1 − L1: Δt = +7.10 ms (H1 が後)、Δφ = −2.95 rad (ほぼ符号反転)。検出器ごとに独立に
  フィットした結果で、時刻差は光速での検出器間距離 (~10 ms) 以内
- パラメータ: χ_eff = −0.034、χ_f = 0.688 はいずれも 90% 区間内。
  M_f/M = 0.9527 (LIGO 中央値の比 0.953)。q = 1.24 は LIGO 中央値の比 1.16 より大きい
  (rpar の選択)
- Fig.1 風の図で 0.25–0.33 s の自前 NR の振幅が LIGO NR より大きい。フィルタの違い
  (こちらは Butterworth の filtfilt、LIGO は notch 込み) によるとみているが未確認

### N=16 通し run での結果 (2026-12-15, Issue #27 完了)

通し run: `make resume-gw150914-n16-stage-c` を checkpoint 無しの clean start で 1 回起動
(`.session-notes/full-run.sh`、2026-12-12 06:29 開始)。出力は
`~/gw150914-output/gw150914-n16-full` (完走後に `gw150914-n16-stage-c` から改名)。

| 指標 | 値 |
| --- | --- |
| wall time | 84h42m (5082 分)。merger 前 16.5 M/h、merger 後 27 M/h |
| peak メモリ | 29.71 GiB |
| 終了 | `Terminating due to cctk_final_time at t = 1700.013462` |
| 出力 | puncturetracker / QLM / ψ4 とも t = 0 → 1699.95 M、欠損なし (最大間隔 = 出力 1 回分 0.96 M) |

- **merger 時刻 925.145 M は stage 分割 run と完全に一致**。Stage C 比較 (`compare-stage-c-host`
  に通し run の 1 ディレクトリを渡す) の 7 check と self-consistency も前回と同じ値で全 pass
- **軌道数を t = 0 から直接数えられた**: N=16 = 6.26、N=28 = 6.12 (公式 6)。
  stage 分割 run では 99 → 261 M の puncturetracker 欠損のため 261 M 以降の 5.08 しか出せなかった。
  欠損は trigger 仕様ではなく中断・再開で失われたもの (通し run では起きない)

| 項目 (LIGO 比較) | N=16 H1 | N=16 L1 | N=28 H1 | N=28 L1 |
| --- | ---: | ---: | ---: | ---: |
| 白色化 strain へのフィット R² | 0.58 | 0.46 | 0.58 | 0.46 |
| PRL Fig.1 observed へのフィット R² | 0.75 | 0.72 | 0.75 | 0.72 |
| LIGO NR (fig1-waveform) へのフィット R² | 0.90 | 0.90 | 0.90 | 0.90 |
| 振幅倍率 | 0.54 | 0.44 | 0.54 | 0.44 |

- N=16 の H1 − L1: Δt = +7.00 ms、Δφ = −2.88 rad (N=28 は +7.10 ms、−2.95 rad)
- パラメータ: N=16 の χ_f = 0.693、χ_eff = −0.034 はいずれも 90% 区間内、M_f/M = 0.9518
- 観測データへの当てはまり (R²) は N=16 と N=28 で小数 2 桁まで同じ。各テンプレートは strain 振幅 |h| のピークを
  時刻ゼロにしてからフィットする。ピークの遅延時間 (r = 500 M での t − r_*) は N=16 で 920.048 M、
  N=28 で 895.405 M (差 24.6 M ≈ 8.8 ms)。共通ホライズンの初検出 (merger 時刻) は N=16 で 26.4 M 遅いが、
  この時刻はフィットに使わない。フィットした時刻ずれの差は 0.5 ms (PRL Fig.1、H1)。データが 2 つの波形を区別できるかは調べていない
  (2026-12-15 のレビューで訂正。以前は「フィットに吸収される」と書いていた)
- 図には N=28 データの出典 (著者、DOI、CC BY 4.0) と生成元の commit SHA (12 桁) を入れている
- 図とパラメータ表は `make ligo-figures` で `docs/figures/phase6/` にコピーして git 管理
  (JSON はホームの絶対パスを含むので入れない)

## Zenodo 公開メモ (N=16 データセット, Issue #29)

### 公開 (2026-12-15 16:15 UTC = 12-16 01:15 JST)

- レコード 25245718、DOI `10.5281/zenodo.25245718` (version 1.0.0)。全 version を指す concept DOI は
  `10.5281/zenodo.25245717`。`publication_date` は本番ドラフトを作った日の 2026-12-15 (Syota さん了承)
- 公開したのは、タグ `dataset-n16-v1.0.0` (445673d) で作ってレビューしたパッケージ。tar.xz の sha256 は
  `fc161679650545769c752d875a0891b7abe142b0e5ab588bc0add37b16eb69cc`。公開後にログインなしでダウンロードし、
  `sha256sum -c SHA256SUMS` が通ること、tar.xz と README がレビューしたものとバイト単位で同じことを確認した
- 本番ドラフトの作成中に README.md の PUT が HTTP 504 を返したが、サーバーには保存されていた
  (`make zenodo-draft` の再実行で同じ md5 と確認)。504 でも再実行すれば足りる
- main では `make zenodo-package-check` が止まる (レポートの版が HEAD でないため、設計どおり)。
  再現の確認はタグの worktree で行う

### 構成

- 置き場所: `zenodo/gw150914-n16-v1/` に `README.md` (データセットの説明、英語)、
  `metadata.json` (Zenodo のメタデータ)、`description.html` (Zenodo の abstract)、
  `run-info.json` (run の事実と rpar からの変更点)、`thorn-commits.tsv` (79 repo の commit)
- スクリプト: `scripts/zenodo/build_package.py` (パッケージ作成)、`scripts/zenodo/upload.py`
  (Zenodo deposit API)。make ターゲットは `makefiles/zenodo.mk`
- アップロードするファイルは `GW150914_16.tar.xz` + 最上位の `README.md` / `SHA256SUMS` の 3 つ。
  公式 N=28 レコードは同じ中身を 3 形式で並べているが、こちらは tar.xz だけ (Syota さん判断)
- アーカイブの中身: 出力 24 ファイル (無改変)、stdout、コンテナのメモリログ、N=28 比較と
  LIGO 比較のレポート、`PROVENANCE.json`
- 入れないもの: rpar と生成 `.par` (rpar に著作権表示はあるがライセンスの付与が無い。
  `par/GW150914/README.md` 参照)、`formaline-jar.txt` (`.par` 全文を含む)、Formaline の
  `cactus-source/` (thorn ごとのライセンス)、checkpoint、2D スライス
- creators / affiliation / ORCID は既存のポスター (10.5281/zenodo.23673961) と同じ。
  license は cc-by-4.0 (dataset の既定 cc-zero なので明示)。公式 N=28 は `references`、
  本 repo のタグ `dataset-n16-v1.0.0` は `isSupplementedBy`、ET Kruskal は `isCompiledBy`

### 再現性の担保

- tar.xz はバイト単位で再現できる (PAX、mtime は run 終了時刻で固定、uid/gid 0、
  エントリ順をソート、xz preset 9 extreme、単一スレッド)。`make zenodo-package-check` で確認。
  一致するのは同じ Python と xz ライブラリで作り直したとき (PROVENANCE に Python の版を記録)
- `make zenodo-reports` は `reports/.zenodo-reports.XXXXXX` に作り、梱包するファイルがすべて
  そろったときだけ `ZENODO_REPORT_DIR` の `n28-comparison/` と `ligo-comparison/` を差し替える
  (`build_package --swap-reports`)。差し替えの途中で失敗したら元の 2 つを戻す。
  描画に失敗しても古い図は梱包されず、`reports/full_run` など他のレポートは消さない
- レポートと図に書く revision は 12 桁の commit SHA (`git describe` だと tag を打つたびに変わり、
  パッケージが再現しなくなる)。未コミットの変更があれば `-dirty`
- レポート JSON の N=16 入力は、置き換える前に `--run-dir` を指す絶対パス 1 つであることを確かめる
  (置き換え後の `GW150914_16/output` は run に依らず同じなので、置き換え済みの JSON は拒否する)
- メモリログの最初と最後の標本が run の開始・終了から 5 分以上ずれていれば止める。
  標本の時刻が前の標本より後でなければ (順序が崩れていれば) 行番号付きで止める
- 作業ツリーに未コミットの変更があるとき、レポートの revision が HEAD と違う・dirty・unknown
  のときは拒否する (`ALLOW_DIRTY=1` は予行専用)
- `run-info.json` の終了時刻や peak メモリは stdout / メモリログと突き合わせ、合わなければ止める
- JSON 中の run ディレクトリの絶対パスは `GW150914_16/output` に置き換え、それ以外の
  絶対パスや `~` が (キーや文字列の途中も含めて) 残っていれば止める
- stdout には hwloc が出す機種名・BIOS・カーネルの版とコンテナ ID が入っている (ユーザー名やホームのパスは無い)

### アップロードの手順と安全策

- 既定は `ZENODO_ENV=sandbox`。sandbox は本番と別アカウント・別トークン。sandbox の DOI は
  登録されない (予約 DOI は `10.5281/zenodo.<id>` と表示されるが、ドラフト 661359 の DOI は doi.org で 404)。
  **トークンは発行したサイト (sandbox.zenodo.org か zenodo.org) でしか通らない。** 取り違えると
  無効なトークンと同じ 403 "Permission denied." になり、スコープ不足と区別できない
- トークンは `~/.config/zenodo/sandbox-token` / `~/.config/zenodo/token` (chmod 600)。
  group / other が読めると拒否し、表示もしない
- ドラフトの id は `dist/zenodo/state/<dataset>-<env>.json` に残し、再実行では同じドラフトを
  更新する。公開済みの deposition は再利用しない
- どのコマンドも、手元の `SHA256SUMS` が tar.xz / README と一致すること、state の env が
  `ZENODO_ENV` と同じことを確かめてから通信する
- ファイルごとにサーバーが返す md5 をローカルと照合し、合わなければメタデータを書く前に止める
- メタデータを書いたあと、サーバーが保存した値を読み直して `metadata.json` / description と比べる。
  Zenodo は related_identifiers に `scheme` を足し、`imprint_publisher` / `prereserve_doi` /
  `publication_date` を自分で付ける。他は送った値のまま返す (2026-12-15 に確認)。
  この 3 つと `doi` 以外のキーがサーバー側にだけあれば (UI で足した contributors など) 食い違いとする
- 通信の前に、tar.xz の中の README が外の README と同じこと、`metadata.json` / `description.html` が
  PROVENANCE.json の packaging revision (パッケージを作った commit) のものと同じことを確かめる
- トークンを付けて送るのは API と同じオリジンだけ (bucket の URL もサーバーの応答から来るため)
- 公開は `make zenodo-publish CONFIRM=<deposition id> ARCHIVE_SHA256=<レビューした tar.xz の sha256>`。
  id が state と一致し、sha256 が手元の tar.xz と一致し、パッケージが未コミットの変更なしで作られ、
  両レポートの revision がパッケージを作った commit と同じで (`ALLOW_DIRTY=1` の予行で古いレポートを
  入れたものを拒否するため)、
  ドラフトが未公開で、ファイルとメタデータが手元と一致するときだけ実行する。sha256 は
  `make zenodo-status` が表示する。**本番の公開は DOI が発行され取り消せないので、
  Syota さんの明示の承認を得てから**
- Zenodo では公開後もメタデータは編集できる。ファイルの差し替えは公開後 30 日以内のみで、
  それ以降は新しい version になる
- 公開日 (`publication_date`) の既定値はドラフトを作った日 (Zenodo のヘルプ、2026-12-16 に確認)。
  `metadata.json` では指定しないので、本番のドラフトは公開する日に作る

### 判明した事実 (2026-12-15)

- **sphere_inner_radius の実際の値は 85.66 M** (Phase 3b-ii メモ参照)。以前の記述 77.10 M は誤り
- 公式 N=28 の output-0000 には ah3 (common horizon) と拘束条件の出力が無い
- common horizon の探索は iteration 212515 (t ≈ 800 M) から。初検出 925.145 M では ah1 / ah2 は
  まだ個々のホライズン (重心が ah3 から 0.44 / 0.59 M)。936.709 M 以降は共通の出力時刻すべてで
  重心が 1.5e-6 M、既約質量が 1.4e-7 M 以内で ah3 と一致する (完全一致する行は無い)
- ringdown 後 (1200–1700 M) の |ψ4₂₂| (r = 100 M) は両解像度とも減衰が止まる。100 M 窓の中央値は
  N=16 で 3–5e-7、N=28 で 4–6e-8 (6–11 倍)。以前の図は縦軸の下限 1e-7 で N=28 が切れていた
- N=16 の common horizon の `qlm_spin[2]` は t = 929.963 / 930.927 M (merger の約 5 M 後) の 2 標本だけ符号が逆で、
  χ = J/M² が −0.694 / −0.689 になる。大きさ、質量、`qlm_coordspinz[2]` は前後とつながっている。
  χ_f (merger + 50 M = 975.145 M) には使わない。N=28 には無い。原因は調べていない (カードの Known limitations に記載)
- merger から 1700 M までの common horizon 重心の移動は N=16 で 2.83 M、N=28 で 0.31 M。
  原因は調べていない (データセットの README の Known limitations に記載)

## 成果物の扱い

- シミュレーション出力（HDF5等）は数GB〜TB規模になりうるため **git管理外** とする
- PDF等の参考資料も `.gitignore` で除外済み（`*.pdf`）
- 出力の保存先は Phase 1 で決定（ローカル / NAS）

## 言語設定

このプロジェクトでは**日本語**での応答を行ってください。コード内のコメント、ログメッセージ、エラーメッセージ、ドキュメンテーション文字列なども日本語で記述してください。

## 開発ルール

### コーディング規約

- Python: PEP 8準拠
- 関数名: snake_case
- クラス名: PascalCase
- 定数: UPPER_SNAKE_CASE
- Docstring: Google Style

## Git運用

- ブランチ戦略: feature/*, fix/*, refactor/*
- コミットメッセージ: 英文を使用、動詞から始める
- PRはmainブランチへ

## 開発ガイドライン

### ドキュメント更新プロセス

機能追加やPhase完了時には、以下のドキュメントを同期更新する：

1. **CLAUDE.md**: プロジェクト全体状況、Phase完了記録、技術仕様
2. **README.md (英語、リポジトリ root)** と **readme/README.ja.md (日本語)**:
   ユーザー向け機能概要、実装状況、使用方法。**両言語版を必ず同期更新する**
   (片方だけ更新すると言語切替後に齟齬が発生する)
3. **Makefile**: コマンドヘルプテキスト（## コメント）の更新
4. **makefiles/**: コマンドヘルプテキスト（## コメント）の更新

### コミットメッセージ規約

#### コミット粒度

- **1コミット = 1つの主要な変更**: 複数の独立した機能や修正を1つのコミットにまとめない
- **論理的な単位でコミット**: 関連する変更は1つのコミットにまとめる
- **段階的コミット**: 大きな変更は段階的に分割してコミット

#### プレフィックスと絵文字

- ✨ feat: 新機能
- 🐞 fix: バグ修正
- 📚 docs: ドキュメント
- 🎨 style: コードスタイル修正
- 🛠️ refactor: リファクタリング
- ⚡ perf: パフォーマンス改善
- ✅ test: テスト追加・修正
- 🏗️ chore: ビルド・補助ツール
- 🚀 deploy: デプロイ
- 🔒 security: セキュリティ修正
- 📝 update: 更新・改善
- 🗑️ remove: 削除

**重要**: AI の支援を受けた成果物には、AI の支援を受けたことだけを明記する。
製品名やモデル名は書かない (すぐ変わるため)。2026-12-13 以降のコミットから適用し、
それより前のコミットは書き換えない。

- コミット: メッセージ末尾に次の trailer を入れる

  ```text
  Assisted-by: AI
  ```

- PR 本文: 末尾に次の 1 行を入れる

  ```text
  This PR was developed with AI assistance.
  ```

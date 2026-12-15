# GW150914 Einstein Toolkit Simulation

<p align="center">
  <a href="../README.md"><img src="https://img.shields.io/badge/lang-English-lightgrey?style=for-the-badge" alt="English"></a>
  <a href="README.ja.md"><img src="https://img.shields.io/badge/lang-日本語-blue?style=for-the-badge" alt="日本語"></a>
</p>

[![License: GPL-2.0-or-later](https://img.shields.io/badge/license-GPL--2.0--or--later-blue.svg)](../LICENSE)

Einstein Toolkit を用いた、重力波イベント **GW150914**（連星ブラックホール合体）
の数値相対論シミュレーションプロジェクト。

## 概要

2015年9月14日 09:51 UTC に LIGO が初めて直接検出した重力波イベント GW150914 を、
[Einstein Toolkit](https://einsteintoolkit.org/) で再現することを目的とする。

- **イベント**: 36 + 29 太陽質量の連星ブラックホール合体 → 62 太陽質量の残留BH
  （3 太陽質量分が重力波として放出）
- **論文**: [Phys. Rev. Lett. 116, 061102](http://dx.doi.org/10.1103/PhysRevLett.116.061102)
- **LIGO公式データ**: <https://losc.ligo.org/events/GW150914/>
- **本プロジェクトが参照する公式ギャラリー**:
  <https://einsteintoolkit.org/gallery/bbh/index.html>

### 方針

本プロジェクトは研究目的ではなく、**有名な重力波イベントを試しに計算してみる**
ことを主眼としている。そのため、以下の妥協を行う：

- 公式ギャラリーの解像度 `N=28` を `N=16` 程度に落として実行
  （精度は犠牲、軌道・波形の定性的な再現を狙う）
- 環境構築は Docker で行い、ホスト環境を汚さない

## 物理パラメータ

| 項目 | 値 |
| --- | --- |
| 初期分離 D | 10 M |
| 質量比 q = m₁/m₂ | 36/29 ≈ 1.24 |
| スピン χ₁ | 0.31 |
| スピン χ₂ | -0.46 |

### 公式ギャラリーの期待値

| 項目 | 値 |
| --- | --- |
| 軌道数 | 6 |
| マージャーまでの時間 | 899 M |
| 最終BH質量 | 0.95 M |
| 最終BHスピン（無次元） | 0.69 |

## 開発環境

- OS: Linux (Ubuntu 系想定)
- コンテナ: Docker (ベースイメージは自前ビルド、Ubuntu 20.04)
- Einstein Toolkit: **Kruskal release (`ET_2025_05`)** をソースビルド
- MPI 実装: **MPICH**（公式 jupyter-et 構成準拠）

> 詳細な要求リソース・実行時間は Phase 1 動作確認後に追記する。

## 前提

- Linux ホスト (Ubuntu 24.04 等)
- Docker 29.x 以降 + Docker Compose v2 以降
- 16 CPU コア / 93 GiB RAM / SSD 空き **150 GB 以上推奨**
  （イメージ約 16 GB + ビルド中間生成物 + 出力データ）
- ホストユーザが `docker` グループに所属している（`sudo` なしで `docker` 実行可能）

## インストール方法

### 1. 環境設定ファイルの準備

```bash
# .env.example を .env にコピーして調整（出力先・UID 等）
cp .env.example .env
$EDITOR .env
```

主な設定項目:

| 変数 | 意味 | デフォルト |
| --- | --- | --- |
| `SIM_OUTPUT_DIR` | シミュレーション診断出力先（ローカル SSD 推奨） | `${HOME}/gw150914-output` |
| `SIM_CHECKPOINT_DIR` | checkpoint 専用出力先 (Phase 3c 以降, ローカル SSD 推奨) | `${HOME}/gw150914-checkpoints` |
| `JUPYTER_PORT` | Jupyter Lab 公開ポート | `8888` |
| `CONTAINER_CPUSET` | 固定する物理 CPU コア範囲 | `0-15` |
| `CONTAINER_MEM_LIMIT` | コンテナ最大メモリ | `80g` |
| `CONTAINER_SHM_SIZE` | 共有メモリ（MPICH 通信用） | `4gb` |
| `USER_UID` / `USER_GID` | コンテナ内 etuser の UID/GID（ホストと一致させる） | `1000` / `1000` |
| `MAKE_PARALLEL` | Cactus ビルド時の `make -j` 並列度 | `8` |

### 2. Docker イメージのビルド

⚠️ **初回ビルドは 16 コアで約 20 分かかります**（`MAKE_PARALLEL=8` での実測。
Einstein Toolkit Kruskal release をソースからビルドし、AMReX / ADIOS2 等の
追加ライブラリも含めるため）。ネットワークが遅いと延びます。取得の段で
失敗したら、ビルドをやり直してください。

```bash
make docker-build      # ホスト UID/GID は自動検出される
```

`make docker-rebuild` でキャッシュ無視の再ビルドも可能。

### 3. コンテナの起動

```bash
make docker-up      # バックグラウンド起動
make docker-token   # Jupyter Lab のアクセス URL(トークン付) を取得
```

その他の管理コマンド:

```bash
make docker-shell   # コンテナ内 bash
make docker-logs    # ログをフォロー
make docker-check   # mpirun / sim / cactus_sim / 主要 thorn の存在確認
make docker-down    # 停止・削除
make help           # 全ターゲット一覧
```

## 使い方

### パラメータファイル取得

公式の Einstein Toolkit 配布 parfile は **いずれもリポジトリには含めない**
（上流 ET 著作物の尊重）。以下のコマンドで Bitbucket から取得する:

```bash
# GW150914 本体 (Phase 3b/3c 用)
make fetch-parfile    # 公式 rpar を取得 + sha256 sidecar で整合性検証
make verify-parfile   # 既取得ファイルの sha256 のみ確認

# qc0-mclachlan (Phase 3a feasibility 用、等質量・無スピン軽量 BBH)
make fetch-qc0        # qc0-mclachlan.par を取得 + sha256 検証
make verify-qc0       # 既取得ファイルの sha256 のみ確認
```

### qc0-mclachlan smoke 実行 (Phase 3a)

GW150914 grid 改変 (Phase 3b) の前に、ET 本体の動作を qc0-mclachlan.par
(等質量・無スピン軽量 BBH) で検証する:

```bash
make qc0-smoke-parfile  # overrides 適用して smoke 用 par を生成
make run-qc0-smoke      # np=SIM_MPI_PROCS × OMP=SIM_OMP_THREADS で実行
```

- 並列度は `.env` の `SIM_MPI_PROCS` / `SIM_OMP_THREADS` で制御
  (推奨値と背景は `.env.example` 参照)
- smoke は `cctk_itlast=10` で終了、wall time は 16 コア環境で約 30 分
- 出力は `${SIM_OUTPUT_DIR}/qc0-mclachlan-smoke/`、ログは `_logs/`

### GW150914 N=16 feasibility 実行 (Phase 3b-ii)

公式 rpar は N=28 前提で grid 構造が固定されているため、N=16 で動かす
には `Coordinates::sphere_inner_radius` を拡大する必要がある (詳細は
Issue #9 と CLAUDE.md の Phase 3b-ii メモ参照):

```bash
# default: SIM_N16_INNER_RADIUS=77.14 (8.566 M の倍数に切り上げて 85.66 M)
#          SIM_N16_MAXRLS=未設定 (rpar 原本の 9 を使用)
make run-gw150914-n16-feasibility \
    SIM_MPI_PROCS=1 SIM_OMP_THREADS=16 SIM_ITLAST=16
```

実測 (np=1 × OMP=16, evolve 16 iter):
- wall time 4m27s, peak mem 21 GiB, 1.84 sec/iter (短時間 evolve, AMR 立ち上げ込み)
- 30 分 timeout (`SIM_RUN_TIMEOUT`) で OOM ハング (Phase 3b-i で 297 分
  ハングを実測) を防止

### GW150914 checkpoint 動作確認 (Phase 3c-1)

長時間 run の途中再開のため checkpoint write/restart が動作することを実測する:

```bash
# write 検証 (clean start, walltime 0.5h + on_terminate トリガで 2 経路書き込み)
make run-gw150914-n16-checkpoint-test \
    SIM_MPI_PROCS=1 SIM_OMP_THREADS=16 SIM_CKPT_MODE=write
# → 約 1 時間, 出力は ${SIM_CHECKPOINT_DIR}/checkpoint-test/

# restart 検証 (recover=auto で最新 checkpoint からロード)
make run-gw150914-n16-checkpoint-test \
    SIM_MPI_PROCS=1 SIM_OMP_THREADS=16 SIM_CKPT_MODE=restart
# → 約 9 分 (TwoPunctures skip)
```

実測:
- write run: 1h03m, peak 25.7 GiB, 3 ckpt event (iter 1956/3972/4000)
- restart run: 8m41s, peak 26.3 GiB, it_4000 から復帰 → it_4500 まで evolve
- **steady-state sec/iter = 0.89** (1.84 から大幅下方修正)
- **POSIX lock 問題は np=1 で再発せず** (Wiki 参照: [HDF5 Checkpoint POSIX Lock Issue](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/wiki/HDF5-Checkpoint-POSIX-Lock-Issue))

production stage の wall time 見積もり (0.89 sec/iter ベース):

| Stage | evolve | iter | wall time |
| --- | --- | --- | --- |
| A | 100 M | 26,500 | 6.6 時間 |
| B | 1000 M (merger + ringdown) | 265,000 | 2.7 日 |
| C | 1700 M (公式フル) | 451,000 | 4.7 日 |

### テスト

テストは 2 層構造で、marker で分離している:

| Level | Marker | 内容 | 実行時間 | 依存 |
| --- | --- | --- | --- | --- |
| 1 | `smoke` | rpar → par 生成パイプラインの純 Python テスト | < 1 秒 | Python のみ |
| 2 | `short` | cactus_sim で TwoPunctures 初期データまで実行 | 約 7 分 | Docker + Cactus |

```bash
make test-host-smoke  # ホスト python3 で Level 1 のみ（Docker 不要）
make test-smoke       # コンテナ内で Level 1
make test-short       # コンテナ内で Level 1+2
make test-all         # 全テスト
```

### Phase 3c-2/3/4 staged production run

物理時間ベースで 0 → 100 / 1000 / 1700 M を 3 stage に分けて
段階実行する。各 stage 終了後に Zenodo N=28 リファレンスと比較し
go/no-go を判定する設計 ([Issue #3](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/3))。

```bash
# Stage A: 0 → 100 M (clean start, ~6.6 h)
make run-gw150914-n16-stage-a

# Stage B: 100 → 1000 M (Stage A の ckpt から継続、累計 ~2.7 d)
make run-gw150914-n16-stage-b

# Stage C: 1000 → 1700 M (Stage B の ckpt から継続、~27.9 h)
make run-gw150914-n16-stage-c
```

#### 中断後の再開

walltime / OOM / 手動 kill いずれの理由で中断した場合、**`run-*` ではなく
`resume-*` を使う**。`run-*` は cross-stage continuity 用で `--continue-from`
を渡すため、中断時点ではなく前 stage の最終 ckpt から再起動してしまう
(Phase 3c-3 で実際に踏んだ事故)。

```bash
# 例: Stage B が中断した → 同 stage の最新 ckpt から再開
make resume-gw150914-n16-stage-b
```

`resume-*` は `--continue-from` を渡さず parfile generator を呼び、
`IO::recover_dir` を自 stage の `checkpoint_dir` に向ける。
`IO::recover = "autoprobe"` により、`${SIM_CHECKPOINT_DIR}/<stage>/`
配下の最新 checkpoint から自動復帰する。

#### 二重起動防止 pre-check

`run-*` / `resume-*` 起動時に、コンテナ内で別の `cactus_sim` が動作中
でないかを pre-check で検査し、検出時は abort する (Phase 3c-3 で
誤って `nohup make ... &` を 2 度叩いて並行起動した事故への対策)。
意図せず動作中の場合は以下で kill してから再投入する:

```bash
docker exec gw150914-et pkill -KILL -f cactus_sim
```

### Phase 4: 解析・可視化

Stage A/B/C それぞれの完走後に Zenodo N=28 reference との比較を実行できる
([Issue #4](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/4))。
Stage C 比較は Stage A+B+C を連結して full simulation 比較も兼ねる。

```bash
# Stage A 比較 (t=100 M スナップショット)
make compare-stage-a

# Stage B 比較 (t=1000 M, merger + ringdown 早期)
make compare-stage-b

# Stage C 比較 (t=1700 M, full inspiral + merger + ringdown + ψ4 peak)
# = Stage A+B+C 連結データで full simulation 比較
make compare-stage-c
```

各ターゲットは pass/fail JSON + 5〜9 種類の overlay plot を `reports/stage_{a,b,c}/`
配下に出力する。Docker 不要のホスト実行版 (`compare-stage-{a,b,c}-host`) もある。
どの図にも、N=28 データの出典と、描いた commit を入れている。

[`docs/images/phase4/`](../docs/images/phase4/) と [`docs/img/phase4/`](../docs/img/phase4/) の
Stage A / Stage B の図は stage 分割 run から作ったもので、その出力は残っていないため描き直せない。
`make phase4-figures` は、図そのものは変えずに、N=28 の出典を書いた帯を各図の下に足す。

### Phase 6: LIGO 観測データとの比較

LIGO による GW150914 の観測結果と比較する
([Issue #27](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/27))。
(A) q, χ_eff, M_f/M, χ_f を GWTC-1 の中央値・90% 信用区間と比べ、
(B) NR 波形を白色化した H1/L1 strain と PRL Fig.1 のデータに、時刻・振幅・位相で
フィットして重ねる。振幅の一致は予言ではなくフィットの結果。

```bash
# 任意: 重いデータを別ディスク (NAS など) に置く。fetch の前に実行する
make data-links DATA_STORE=/path/to/store

make fetch-gwosc                                  # GWOSC strain、PRL Fig.1 データ、event JSON
make fetch-zenodo-n28 && make extract-zenodo-n28  # Zenodo N=28 reference

make compare-ligo-n28-host                        # N=28 のみ (パイプライン確認用)
make compare-ligo-host SIM_N16_LIGO_DIRS=<N=16 の run ディレクトリ>
```

出力は `reports/ligo/` に `ligo_comparison.json`、`parameters.md`、図 4 枚。
`make ligo-figures` で図と表を git 管理の [`docs/figures/phase6/`](../docs/figures/phase6/) にコピーする。

### N=16 データセットの Zenodo 公開

N=16 通し run の診断出力を、公式 N=28 レコードの低解像度版として Zenodo で公開した
([Issue #29](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/29)):
[doi:10.5281/zenodo.25245718](https://doi.org/10.5281/zenodo.25245718) (version 1.0.0、タグ [`dataset-n16-v1.0.0`](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/tree/dataset-n16-v1.0.0) で作ったパッケージ)。
[doi:10.5281/zenodo.25245717](https://doi.org/10.5281/zenodo.25245717) は常に最新の version を指す。
データセットの説明 (英語)、Zenodo のメタデータ、run の記録は
[`zenodo/gw150914-n16-v1/`](../zenodo/gw150914-n16-v1/) にある。

アップロードするのは `GW150914_16.tar.xz` と、最上位の `README.md`、`SHA256SUMS` の 3 つ。
アーカイブには run の ASCII / HDF5 診断出力 (ホライズン、パンクチャ、準局所量、ψ4 の多重極、
拘束条件、メモリ)、`cactus_sim` の stdout、コンテナのメモリログ、N=28 比較と LIGO 比較の
レポート、`PROVENANCE.json` が入る。
rpar と生成した `.par`、Formaline のソースアーカイブ、checkpoint、2D スライスは入れない。

```bash
make zenodo-package        # 比較レポートを作り直してから dist/zenodo/gw150914-n16-v1/ を作る
make zenodo-package-check  # 別の場所に作り直してバイト単位で比べる
make zenodo-draft          # Zenodo sandbox にドラフトを作る・更新する。md5 をすべて照合する
make zenodo-status         # ドラフトの状態、パッケージとの一致、tar.xz の sha256 を表示する

# sandbox での予行のあと
make zenodo-draft ZENODO_ENV=production
make zenodo-publish ZENODO_ENV=production CONFIRM=<deposition id> ARCHIVE_SHA256=<レビューした sha256>
                           # DOI が発行され、取り消せない
```

- パッケージはバイト単位で再現できる。`make zenodo-package` は、未コミットの変更がある
  作業ツリーや、別のリビジョンで作ったレポートを拒否する (`ALLOW_DIRTY=1` は予行専用で、
  この検査を飛ばす)
- トークンは `~/.config/zenodo/sandbox-token` と `~/.config/zenodo/token` から読む。
  group や other が読めるパーミッションだと拒否する。スクリプトはトークンを表示しない
- ドラフトの id は `dist/zenodo/state/` に残すので、`make zenodo-draft` をもう一度実行しても
  新しいドラフトは作らず、同じドラフトを更新する
- どのコマンドも、通信の前に次を確かめる: 手元の `SHA256SUMS` が 2 ファイルと一致する、
  アーカイブの中の README が外の README と同じ、`metadata.json` / `description.html` が
  パッケージを作った commit のものと同じ、state ファイルが `ZENODO_ENV` のもの
- `zenodo-draft` / `zenodo-status` / `zenodo-publish` はドラフトのファイルとメタデータを
  パッケージと比べる。サーバー側にだけあるメタデータのキー (Web の画面で足した contributors など)
  も食い違いとして扱う
- `zenodo-publish` はレビューしたアーカイブの sha256 も要求し、未コミットの変更ありで作った
  パッケージや、別のリビジョンのレポートを入れたパッケージは拒否する
- `make zenodo-reports` は一時ディレクトリに作り、レポートがすべてそろったときだけ
  `n28-comparison/` と `ligo-comparison/` を差し替える。差し替えの途中で失敗したら元の 2 つを戻す
- アーカイブは、同じ Python と xz ライブラリで作り直せばバイト単位で一致する
- メタデータは本リポジトリのタグ `dataset-n16-v1.0.0` にリンクする
- Zenodo は公開日をドラフトを作った日にする
  ([Zenodo のヘルプ](https://help.zenodo.org/docs/deposit/describe-records/publication-date/))。
  本番のドラフトは公開する日に作る

## 進捗状況

| Phase | 内容 | 状態 |
| --- | --- | --- |
| 0 | プロジェクト初期化・ドキュメント整備 | ✅ 完了 |
| 1 | Docker 環境構築 ([#1](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/1)) | ✅ 完了 |
| 2 | GW150914 パラメータファイル取得・テスト基盤 ([#2](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/2)) | ✅ 完了 |
| 3a | qc0-mclachlan.par による ET feasibility 確認 ([#10](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/10)) | ✅ 完了 |
| 3b-i | N=28 メモリ/時間 feasibility 計測 | ✅ 完了 (np=1 OMP=16 で 50 GiB / 16 日見込み) |
| 3b-ii | N=16 対応 rpar grid 改変 ([#9](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/9)) | ✅ 完了 (sphere_inner_radius 拡大で 1.84 sec/iter, 21 GiB, ringdown ~5.7 日見込み) |
| 3c-1 | checkpoint write/restart 動作確認 ([#3](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/3)) | ✅ 完了 (np=1 で POSIX lock 不発、walltime+terminate 両経路 + recover 成功、steady-state 0.89 sec/iter) |
| 3c-2 | Stage A run (0 → 100 M, 6.6h) ([#3](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/3)) | ✅ 完了 (6h51m, 100.013 M, peak 26.91 GiB) |
| 3c-3 | Stage B run (100 → 1000 M, +2.7 日) ([#21](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/21)) | ✅ 完了 (49h39m, 1000.01 M, peak 28.76 GiB) |
| 3c-4 | Stage C run (1000 → 1700 M, +27.9h) ([#3](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/3)) | ✅ 完了 (27h54m, 1700.01 M, peak 22.79 GiB) |
| 4 | 軌道・波形の抽出とプロット + Zenodo N=28 比較 ([#4](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/4)) | ✅ 完了 (Stage A/B/C 全 overall_pass=True、ψ4 peak amplitude -1.79% / peak time -0.28 M) |
| 5 | 3D 可視化（オプション, [#5](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/5)) | 未着手 |
| 6 | LIGO 観測データとの比較 ([#27](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/27)) | ✅ 完了 (N=16 を 0 → 1700 M まで 1 回の起動で通し実行、84h42m。χ_eff・χ_f は LIGO の 90% 区間内、PRL Fig.1 データへのフィット R² 0.75 / 0.72 で N=28 と同じ) |
| - | N=16 run のデータセットを Zenodo で公開 ([#29](https://github.com/s-sasaki-earthsea-wizard/gw150914-einstein-toolkit/issues/29)) | ✅ 公開済み (version 1.0.0、[doi:10.5281/zenodo.25245718](https://doi.org/10.5281/zenodo.25245718)) |

## 参考資料

- Einstein Toolkit BBH Gallery: <https://einsteintoolkit.org/gallery/bbh/index.html>
- `docs/Binary Black Hole.pdf`: 上記ページのPDF版（リポジトリ外、gitignore対象）
- LIGO による発見論文: [Phys. Rev. Lett. 116, 061102](http://dx.doi.org/10.1103/PhysRevLett.116.061102)
- LIGO 解析論文: <http://arxiv.org/abs/1602.03840>
- GW150914 パラメータファイル:
  <https://bitbucket.org/einsteintoolkit/einsteinexamples/raw/master/par/GW150914/GW150914.rpar>
- **Zenodo 公式 N=28 診断データ** (Phase 4 比較用): <https://doi.org/10.5281/zenodo.155394>

## データのクレジット

- **GWOSC** (Phase 6): GW150914 の strain、PRL 116, 061102 Fig.1 のデータ、
  GWTC-1 のパラメータ推定値を
  [Gravitational Wave Open Science Center](https://gwosc.org/events/GW150914/)
  から [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) で取得して使っている。
  データ自体は改変していない。`reports/ligo/` の図は、本リポジトリのスクリプトで
  白色化または帯域通過したもの。
  引用文献: R. Abbott et al. (LIGO Scientific Collaboration and Virgo
  Collaboration), "Open data from the first and second observing runs of
  Advanced LIGO and Advanced Virgo", SoftwareX 13 (2021) 100658,
  <https://doi.org/10.1016/j.softx.2021.100658>。
  GWOSC が求める謝辞 (<https://gwosc.org/acknowledgement/>、原文のまま):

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

- **Zenodo N=28 reference** (Phase 4, 6): B. Wardell, I. Hinder, E. Bentivegna,
  "Simulation of GW150914 binary black hole merger using the Einstein Toolkit",
  <https://doi.org/10.5281/zenodo.155394>、[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
  データのファイルは改変していない。比較の図 (Phase 4, 6) には、そのデータと、その ψ4 から計算した
  strain を、本プロジェクトの run と並べて描いている。

## ライセンス

本リポジトリ (parfile generator, Docker 構成, Makefile, テスト, 解析スクリプト
など本リポで作成したもの) は
[GNU General Public License v2.0 or later](../LICENSE)
(`SPDX-License-Identifier: GPL-2.0-or-later`) の下で公開する。

Einstein Toolkit 本体は **本リポでは再配布していない**。Dockerfile が
ビルド時に上流 Bitbucket からチェックアウトする方式で、ET は上流の
ライセンス (各 thorn 単位で GPL/LGPL 等) に従う。詳細は
<https://einsteintoolkit.org> を参照。公式 `GW150914.rpar` パラメータ
ファイルも同様に実行時取得方式で本リポには含めていない。

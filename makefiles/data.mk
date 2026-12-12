# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
# 外部データ取得ターゲット
# =======================================================
# Einstein Toolkit 公式の GW150914 パラメータファイル等、
# ライセンス上プロジェクトリポジトリに含めない外部データを
# ユーザ環境でフェッチするためのターゲット群。
#
# 取得物は .gitignore 済み。整合性検証は sidecar の .sha256 ファイルで行う
# (sha256sum -c の標準フォーマット)。

PARFILE_URL      := https://bitbucket.org/einsteintoolkit/einsteinexamples/raw/master/par/GW150914/GW150914.rpar
PARFILE_DIR      := par/GW150914
PARFILE_NAME     := GW150914.rpar
PARFILE_DEST     := $(PARFILE_DIR)/$(PARFILE_NAME)
PARFILE_CHECKSUM := $(PARFILE_DIR)/$(PARFILE_NAME).sha256

QC0_URL          := https://bitbucket.org/einsteintoolkit/einsteinexamples/raw/master/par/qc0-mclachlan.par
QC0_DIR          := par/qc0-mclachlan
QC0_NAME         := qc0-mclachlan.par
QC0_DEST         := $(QC0_DIR)/$(QC0_NAME)
QC0_CHECKSUM     := $(QC0_DIR)/$(QC0_NAME).sha256

# Zenodo 10.5281/zenodo.155394 — 公式 N=28 GW150914 診断データ (Phase 4 検証用)
# Zenodo は MD5 のみ公開のため sha256 ではなく md5 sidecar を採用 (md5sum -c 互換)。
ZENODO_N28_URL      := https://zenodo.org/api/records/155394/files/GW150914_28.tar.xz/content
ZENODO_N28_DIR      := data/GW150914_N28_zenodo
ZENODO_N28_NAME     := GW150914_28.tar.xz
ZENODO_N28_DL_DIR   := $(ZENODO_N28_DIR)/download
ZENODO_N28_DEST     := $(ZENODO_N28_DL_DIR)/$(ZENODO_N28_NAME)
ZENODO_N28_CHECKSUM := $(ZENODO_N28_DIR)/$(ZENODO_N28_NAME).md5
ZENODO_N28_EXTRACT  := $(ZENODO_N28_DIR)/extracted

# GWOSC GW150914 公開データ (Phase 6: LIGO 観測データとの比較、CC BY 4.0)
#   strain: LOSC V2 版 4 kHz / 32 s の H1/L1 HDF5。発行元の md5 (GWOSC_MD5_URL) を sidecar に転記している。
#   fig1:   PRL 116, 061102 Fig.1 の公開データ。発行元のハッシュが無いため、
#           2026-12-13 の初回取得時に計算した sha256 を sidecar に固定している。
GWOSC_BASE_URL      := https://gwosc.org/GW150914data
GWOSC_MD5_URL       := $(GWOSC_BASE_URL)/md5.txt
GWOSC_DIR           := data/gwosc/GW150914
GWOSC_DL_DIR        := $(GWOSC_DIR)/download
GWOSC_STRAIN_FILES  := H-H1_LOSC_4_V2-1126259446-32.hdf5 L-L1_LOSC_4_V2-1126259446-32.hdf5
GWOSC_FIG1_FILES    := $(foreach d,H L,fig1-observed-$(d).txt fig1-waveform-$(d).txt fig1-residual-$(d).txt)
GWOSC_STRAIN_SUMS   := $(GWOSC_DIR)/strain.md5
GWOSC_FIG1_SUMS     := $(GWOSC_DIR)/fig1.sha256
#   event:  GWTC-1 の PE 中央値と 90% 信用区間を含む event API の JSON (v3 固定)。
#           発行元のハッシュが無いため、fig1 と同様に初回取得時の sha256 を固定している。
GWOSC_EVENT_URL     := https://gwosc.org/eventapi/json/GWTC-1-confident/GW150914/v3/
GWOSC_EVENT_JSON    := GW150914-v3.json
GWOSC_EVENT_SUMS    := $(GWOSC_DIR)/event.sha256

# 重いデータの実体を置く場所 (例: NAS)。未指定なら data/ 配下に直接書く。
# 指定すると data-links が download/ や extracted/ を $(DATA_STORE) 配下への symlink にする。
# fetch の前に実行すること (後から張ると最初の書き込みがローカルに落ちる)。
DATA_STORE ?=
DATA_LINK_DIRS := $(ZENODO_N28_DL_DIR) $(ZENODO_N28_EXTRACT) $(GWOSC_DL_DIR)

.PHONY: fetch-parfile
fetch-parfile: ## 公式 GW150914.rpar を Bitbucket から取得 + sha256 検証
	@mkdir -p $(PARFILE_DIR)
	@if [ -f $(PARFILE_DEST) ]; then \
		echo "既に存在します: $(PARFILE_DEST) (再取得は make refetch-parfile)"; \
	else \
		echo "取得中: $(PARFILE_URL)"; \
		curl -fsSL -o $(PARFILE_DEST) $(PARFILE_URL); \
		echo "取得完了: $(PARFILE_DEST)"; \
	fi
	@$(MAKE) --no-print-directory verify-parfile

.PHONY: refetch-parfile
refetch-parfile: ## rpar を削除して再取得
	@rm -f $(PARFILE_DEST)
	@$(MAKE) --no-print-directory fetch-parfile

.PHONY: verify-parfile
verify-parfile: ## 取得済み rpar の sha256 検証 (sidecar ファイル利用)
	@test -f $(PARFILE_DEST) || (echo "rpar 未取得: make fetch-parfile を先に実行してください" && exit 1)
	@test -f $(PARFILE_CHECKSUM) || (echo "sha256 sidecar が見つかりません: $(PARFILE_CHECKSUM)" && exit 1)
	@cd $(PARFILE_DIR) && sha256sum -c $(PARFILE_NAME).sha256

.PHONY: fetch-qc0
fetch-qc0: ## Phase 3a 用 qc0-mclachlan.par を Bitbucket から取得 + sha256 検証
	@mkdir -p $(QC0_DIR)
	@if [ -f $(QC0_DEST) ]; then \
		echo "既に存在します: $(QC0_DEST) (再取得は make refetch-qc0)"; \
	else \
		echo "取得中: $(QC0_URL)"; \
		curl -fsSL -o $(QC0_DEST) $(QC0_URL); \
		echo "取得完了: $(QC0_DEST)"; \
	fi
	@$(MAKE) --no-print-directory verify-qc0

.PHONY: refetch-qc0
refetch-qc0: ## qc0-mclachlan.par を削除して再取得
	@rm -f $(QC0_DEST)
	@$(MAKE) --no-print-directory fetch-qc0

.PHONY: verify-qc0
verify-qc0: ## 取得済み qc0-mclachlan.par の sha256 検証 (sidecar ファイル利用)
	@test -f $(QC0_DEST) || (echo "par 未取得: make fetch-qc0 を先に実行してください" && exit 1)
	@test -f $(QC0_CHECKSUM) || (echo "sha256 sidecar が見つかりません: $(QC0_CHECKSUM)" && exit 1)
	@cd $(QC0_DIR) && sha256sum -c $(QC0_NAME).sha256

.PHONY: data-links
data-links: ## 重いデータの置き場を DATA_STORE への symlink にする (例: make data-links DATA_STORE=/path/to/store)
	@test -n "$(DATA_STORE)" || (echo "DATA_STORE が未指定です (例: make data-links DATA_STORE=/path/to/store)" && exit 1)
	@test -d "$(DATA_STORE)" || (echo "DATA_STORE が存在しません: $(DATA_STORE)" && exit 1)
	@for link in $(DATA_LINK_DIRS); do \
		target="$(DATA_STORE)/$${link#data/}"; \
		if [ -L "$$link" ]; then \
			echo "symlink 済み: $$link -> $$(readlink "$$link")"; \
		elif [ -e "$$link" ]; then \
			echo "実体が既にあります (移動してから再実行してください): $$link"; exit 1; \
		else \
			mkdir -p "$$target" "$$(dirname "$$link")" && ln -s "$$target" "$$link" && \
			echo "作成: $$link -> $$target"; \
		fi; \
	done

.PHONY: fetch-zenodo-n28
fetch-zenodo-n28: ## Phase 4 検証用 Zenodo N=28 公式診断データ (約 375 MB) を取得 + md5 検証
	@mkdir -p $(ZENODO_N28_DL_DIR)
	@if [ -f $(ZENODO_N28_DEST) ]; then \
		echo "既に存在します: $(ZENODO_N28_DEST) (再取得は make refetch-zenodo-n28)"; \
	else \
		echo "取得中: $(ZENODO_N28_URL)"; \
		echo "(約 375 MB のため数分かかります)"; \
		curl -fL -o $(ZENODO_N28_DEST) $(ZENODO_N28_URL); \
		echo "取得完了: $(ZENODO_N28_DEST)"; \
	fi
	@$(MAKE) --no-print-directory verify-zenodo-n28

.PHONY: refetch-zenodo-n28
refetch-zenodo-n28: ## Zenodo N=28 アーカイブを削除して再取得
	@rm -f $(ZENODO_N28_DEST)
	@$(MAKE) --no-print-directory fetch-zenodo-n28

.PHONY: verify-zenodo-n28
verify-zenodo-n28: ## 取得済み Zenodo N=28 アーカイブの md5 検証 (sidecar ファイル利用)
	@test -f $(ZENODO_N28_DEST) || (echo "アーカイブ未取得: make fetch-zenodo-n28 を先に実行してください" && exit 1)
	@test -f $(ZENODO_N28_CHECKSUM) || (echo "md5 sidecar が見つかりません: $(ZENODO_N28_CHECKSUM)" && exit 1)
	@cd $(ZENODO_N28_DL_DIR) && md5sum -c $(abspath $(ZENODO_N28_CHECKSUM))

.PHONY: extract-zenodo-n28
extract-zenodo-n28: verify-zenodo-n28 ## Zenodo N=28 アーカイブを extracted/ に展開 (約 720 MB)
	@mkdir -p $(ZENODO_N28_EXTRACT)
	@if [ -d $(ZENODO_N28_EXTRACT)/GW150914_28 ]; then \
		echo "展開済み: $(ZENODO_N28_EXTRACT)/GW150914_28"; \
	else \
		echo "展開中: $(ZENODO_N28_DEST) -> $(ZENODO_N28_EXTRACT)/"; \
		tar -xJf $(ZENODO_N28_DEST) -C $(ZENODO_N28_EXTRACT); \
		echo "展開完了: $(ZENODO_N28_EXTRACT)/GW150914_28"; \
	fi

.PHONY: fetch-gwosc
fetch-gwosc: ## Phase 6 用 GWOSC GW150914 strain (H1/L1 4 kHz 32 s) と PRL Fig.1 データを取得 + 検証
	@mkdir -p $(GWOSC_DL_DIR)
	@for f in $(GWOSC_STRAIN_FILES) $(addprefix P150914/,$(GWOSC_FIG1_FILES)); do \
		dest="$(GWOSC_DL_DIR)/$$(basename $$f)"; \
		if [ -f "$$dest" ]; then \
			echo "既に存在します: $$dest"; \
		else \
			echo "取得中: $(GWOSC_BASE_URL)/$$f"; \
			curl -fsSL -o "$$dest" "$(GWOSC_BASE_URL)/$$f" || exit 1; \
		fi; \
	done
	@if [ -f "$(GWOSC_DL_DIR)/$(GWOSC_EVENT_JSON)" ]; then \
		echo "既に存在します: $(GWOSC_DL_DIR)/$(GWOSC_EVENT_JSON)"; \
	else \
		echo "取得中: $(GWOSC_EVENT_URL)"; \
		curl -fsSL -o "$(GWOSC_DL_DIR)/$(GWOSC_EVENT_JSON)" "$(GWOSC_EVENT_URL)" || exit 1; \
	fi
	@$(MAKE) --no-print-directory verify-gwosc

.PHONY: refetch-gwosc
refetch-gwosc: ## GWOSC 取得物を削除して再取得
	@rm -f $(addprefix $(GWOSC_DL_DIR)/,$(GWOSC_STRAIN_FILES) $(GWOSC_FIG1_FILES) $(GWOSC_EVENT_JSON))
	@$(MAKE) --no-print-directory fetch-gwosc

.PHONY: verify-gwosc
verify-gwosc: ## 取得済み GWOSC データの md5 (strain) / sha256 (Fig.1, event JSON) 検証
	@for s in $(GWOSC_STRAIN_SUMS) $(GWOSC_FIG1_SUMS) $(GWOSC_EVENT_SUMS); do \
		test -f $$s || { echo "checksum sidecar が見つかりません: $$s"; exit 1; }; \
	done
	@cd $(GWOSC_DL_DIR) && md5sum -c $(abspath $(GWOSC_STRAIN_SUMS)) && \
		sha256sum -c $(abspath $(GWOSC_FIG1_SUMS)) $(abspath $(GWOSC_EVENT_SUMS))

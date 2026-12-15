# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Syota Sasaki
# Zenodo 公開ターゲット (Issue #29)
# =======================================================
# N=16 通し run の診断出力を、低解像度版のデータセットとして Zenodo に出す。
#   1. make zenodo-reports        比較レポートを HEAD で作り直す
#   2. make zenodo-package        dist/zenodo/<dataset>/ にパッケージを作る (バイト単位で再現できる)
#   3. make zenodo-package-check  別の場所に作り直し、バイト単位で一致するか確かめる
#   4. make zenodo-draft          ZENODO_ENV (既定 sandbox) にドラフトを作り、md5 を照合する
#   5. make zenodo-status         ドラフトの照合結果と、tar.xz の sha256 を表示する
#   6. make zenodo-publish CONFIRM=<deposition id> ARCHIVE_SHA256=<レビューした tar.xz の sha256>
#                                 公開する (DOI が発行され、取り消せない)
# トークンは ~/.config/zenodo/sandbox-token / token (chmod 600) から読む。

ZENODO_DATASET     ?= gw150914-n16-v1
ZENODO_DATASET_DIR := zenodo/$(ZENODO_DATASET)
ZENODO_RUN_DIR     ?= $(SIM_OUTPUT_DIR)/gw150914-n16-full
ZENODO_STDOUT_LOG  ?= _logs/gw150914-n16-stage-c-np1-omp16-20261212-062940.log
ZENODO_MEMORY_LOG  ?= _logs/gw150914-mem-n16-stage-c-np1-omp16-20261212-062940.log
ZENODO_REPORT_DIR  ?= reports/$(ZENODO_DATASET)
ZENODO_DIST_DIR    ?= dist/zenodo/$(ZENODO_DATASET)
ZENODO_ENV         ?= sandbox
ZENODO_STATE       ?= dist/zenodo/state/$(ZENODO_DATASET)-$(ZENODO_ENV).json

ZENODO_PACKAGE_ARGS = \
	--run-dir "$(ZENODO_RUN_DIR)" \
	--stdout-log "$(ZENODO_STDOUT_LOG)" \
	--memory-log "$(ZENODO_MEMORY_LOG)" \
	--n28-report-dir "$(ZENODO_REPORT_DIR)/n28-comparison" \
	--ligo-report-dir "$(ZENODO_REPORT_DIR)/ligo-comparison" \
	--dataset-dir "$(ZENODO_DATASET_DIR)" \
	$(if $(ALLOW_DIRTY),--allow-dirty,)

ZENODO_UPLOAD = python3 -m scripts.zenodo.upload --env $(ZENODO_ENV) \
	--package-dir "$(ZENODO_DIST_DIR)" --state "$(ZENODO_STATE)"
ZENODO_METADATA_ARGS = --metadata "$(ZENODO_DATASET_DIR)/metadata.json" \
	--description "$(ZENODO_DATASET_DIR)/description.html"

.PHONY: zenodo-reports
zenodo-reports: ## Zenodo 用: N=28 比較と LIGO 比較を通し run で作り直す (host、n28-comparison/ と ligo-comparison/ だけ差し替える)
	@# 一時ディレクトリに作り、梱包するファイルがすべてそろったときだけ 2 つのサブディレクトリを差し替える。
	@# 描画に失敗しても古い図が残って梱包されることはなく、ZENODO_REPORT_DIR の他のファイルには触れない。
	@# 古いサブディレクトリは一時ディレクトリに移し、終了時に一時ディレクトリごと消す
	@case "$(ZENODO_REPORT_DIR)" in reports/?*) ;; *) echo "ZENODO_REPORT_DIR は reports/ の下を指定してください: $(ZENODO_REPORT_DIR)"; exit 1;; esac
	@case "$(ZENODO_REPORT_DIR)" in *..*|*/.|*/./*|*//*|reports/.*) echo "ZENODO_REPORT_DIR に . / .. / // は使えません: $(ZENODO_REPORT_DIR)"; exit 1;; esac
	@set -e; mkdir -p reports; tmp=$$(mktemp -d reports/.zenodo-reports.XXXXXX); trap 'rm -rf "$$tmp"' EXIT; \
	$(MAKE) --no-print-directory compare-stage-c-host \
	  SIM_N16_FULL_DIRS="$(ZENODO_RUN_DIR)" STAGE_C_OUTPUT_DIR="$$tmp/n28-comparison"; \
	$(MAKE) --no-print-directory compare-ligo-host \
	  SIM_N16_LIGO_DIRS="$(ZENODO_RUN_DIR)" LIGO_OUTPUT_DIR="$$tmp/ligo-comparison"; \
	python3 -m scripts.zenodo.build_package --check-reports "$$tmp"; \
	mkdir -p "$(ZENODO_REPORT_DIR)" "$$tmp/old"; \
	for sub in n28-comparison ligo-comparison; do \
	  if [ -e "$(ZENODO_REPORT_DIR)/$$sub" ]; then mv "$(ZENODO_REPORT_DIR)/$$sub" "$$tmp/old/$$sub"; fi; \
	  mv "$$tmp/$$sub" "$(ZENODO_REPORT_DIR)/$$sub"; \
	done; \
	echo "OK: replaced n28-comparison/ and ligo-comparison/ in $(ZENODO_REPORT_DIR)"

.PHONY: zenodo-package
zenodo-package: zenodo-reports ## Zenodo 用パッケージ (tar.xz + README + SHA256SUMS) を dist/zenodo/ に作る
	python3 -m scripts.zenodo.build_package $(ZENODO_PACKAGE_ARGS) --out-dir "$(ZENODO_DIST_DIR)"

.PHONY: zenodo-package-check
zenodo-package-check: ## パッケージを一時ディレクトリに作り直し、dist/zenodo/ とバイト単位で一致するか確かめる
	@test -f "$(ZENODO_DIST_DIR)/SHA256SUMS" || (echo "先に make zenodo-package を実行してください" && exit 1)
	@tmp=$$(mktemp -d) && trap 'rm -rf "$$tmp"' EXIT && \
	python3 -m scripts.zenodo.build_package $(ZENODO_PACKAGE_ARGS) --out-dir "$$tmp" >/dev/null && \
	for f in GW150914_16.tar.xz README.md SHA256SUMS; do \
	  cmp "$$tmp/$$f" "$(ZENODO_DIST_DIR)/$$f" || exit 1; \
	done && \
	(cd "$(ZENODO_DIST_DIR)" && sha256sum -c SHA256SUMS) && \
	echo "OK: rebuilt package is byte-identical to $(ZENODO_DIST_DIR)"

.PHONY: zenodo-draft
zenodo-draft: ## ZENODO_ENV (既定 sandbox) にドラフトを作る・更新する (公開はしない)
	$(ZENODO_UPLOAD) draft $(ZENODO_METADATA_ARGS)

.PHONY: zenodo-status
zenodo-status: ## ZENODO_ENV のドラフトの状態と、ファイル・メタデータの照合結果を表示
	$(ZENODO_UPLOAD) status $(ZENODO_METADATA_ARGS)

.PHONY: zenodo-publish
zenodo-publish: ## ドラフトを公開する (CONFIRM=<deposition id> ARCHIVE_SHA256=<レビューした tar.xz の sha256>、手元と一致するときだけ。DOI は取り消せない)
	@test -n "$(CONFIRM)" || (echo "CONFIRM=<deposition id> を指定してください (make zenodo-status で確認)" && exit 1)
	@test -n "$(ARCHIVE_SHA256)" || (echo "ARCHIVE_SHA256=<レビューした tar.xz の sha256> を指定してください (make zenodo-status で確認)" && exit 1)
	$(ZENODO_UPLOAD) publish $(ZENODO_METADATA_ARGS) --confirm "$(CONFIRM)" --archive-sha256 "$(ARCHIVE_SHA256)"

# GW150914 パラメータファイル

Einstein Toolkit 公式ギャラリーの GW150914 パラメータファイル (`GW150914.rpar`)
を **本プロジェクトのリポジトリには含めない**。上流の著作物で、配布条件を示すライセンスが
付いていないため (下記「上流の権利表記」)、ユーザ側で公式から取得する。

## 取得方法

```bash
make fetch-parfile
```

- 取得先: <https://bitbucket.org/einsteintoolkit/einsteinexamples/raw/master/par/GW150914/GW150914.rpar>
- 保存先: `par/GW150914/GW150914.rpar`
- 整合性検証: sidecar `GW150914.rpar.sha256` (git 管理) と照合

## 再取得 / 検証

```bash
make refetch-parfile   # 削除して取り直す
make verify-parfile    # sha256 のみ確認
```

## ディレクトリ構成

| パス | 内容 | git |
| --- | --- | --- |
| `GW150914.rpar` | 公式原本 (make fetch-parfile で取得) | 管理外 |
| `GW150914.rpar.sha256` | 取得物の sha256 | 管理対象 |
| `generated/` | テストが都度生成する `.par` | 管理外 |
| `README.md` | 本ファイル | 管理対象 |

## 上流の権利表記

2026-12-15 に上流 (`einsteintoolkit/einsteinexamples`、`par/GW150914/`) で確認した内容:

- rpar の冒頭に著作権表示 `Copyright Barry Wardell, Ian Hinder, Eloisa Bentivegna` と、
  使ったときの引用のお願い (GW150914 example とデータ 10.5281/zenodo.155394、Einstein Toolkit、
  Llama、Carpet、AHFinderDirect、TwoPunctures、QuasiLocalMeasures、Cactus、McLachlan、Kranc、
  SimFactory) がある。同じディレクトリの `README.md` と `etgw150914.bib` も同じお願いをしている
- リポジトリにも rpar にも**ライセンスの付与は無い**。Einstein Toolkit のコードのライセンス
  (thorn ごとに LGPL / GPL など) がこのファイルに及ぶとは書かれていない
- 2016 年の Zenodo レコード 10.5281/zenodo.155394 (rpar を含む) は CC BY 4.0。
  ただしこれは 2016 年版のファイルに付いたもので、Bitbucket の master にある現行版に
  同じ条件が付くかは書かれていない

本プロジェクトは rpar も生成した `.par` も再配布しない。置くのは取得手順と sha256、上書きするパラメータ
(生成スクリプトと、Zenodo データセットの `run-info.json`) だけ。

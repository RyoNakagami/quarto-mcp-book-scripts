# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.1.0] - 2026-06-11

catalog v1.1: MCP 経由の段階的読み込み (progressive disclosure) 用の派生物を追加．
MCP サーバが get_overview / read_chapter / read_block / get_cheatsheet で
O(1) 返却できるよう，build 時に決定的に整形して catalog へ事前計算する．
フィールド追加のみで v1.0 と後方互換 (既存フィールドの変更なし)．

### Added

- `rules_catalog.py`: 派生 markdown の生成 (純粋関数)．
  - `overview_md`: must/must-not (required・forbidden) の前載せ + 章索引 +
    ファイルルーティング表 (~4k tokens 想定)．
  - `chapters[slug].digest_md`: 章内全ルールの statement / rationale /
    exceptions / blocks 一覧 (~1.5k tokens/章想定．block の中身は含めない)．
  - `cheatsheet_md`: phase × severity の決定表 (~1k tokens 想定)．
  - TL;DR が無いルールは statement にフォールバックし派生物から漏れない
    (TL;DR 欠落の lint は warning のまま維持)．
  - `estimate_tokens()`: token 概算 (ASCII ~4 文字/token，CJK ~1 token/文字)．
    章 digest・block・overview/cheatsheet に `token_count` を付与．
- `lint-rules.py`: token 予算検査 (`check_token_budgets`，warning のみ)．
  予算は `schema-config.yml` の constraints (`overview_max_tokens` /
  `chapter_digest_max_tokens` / `block_max_tokens`) で上書き可能，既定値は
  4000 / 1500 / 500．block を持たないルールの検出 (`check_block_coverage`，
  warning) も追加．
- `build-rules-catalog.py`: token 計測サマリを stdout に出力．
- `docs/TESTING_ON_ANOTHER_BOOK.md`: 別リポジトリの Quarto book で catalog
  v1.1 を試すための手順書 + フィードバック報告テンプレート．
- `.github/ISSUE_TEMPLATE/feedback.yml`: テストフィードバック用 issue テンプレート．

### Changed

- `CATALOG_VERSION` を `1.0` → `1.1` に更新．消費側 (MCP サーバ) は
  `supported_catalog_versions` に `"1.1"` の追加が必要．

## [1.0.0] - 2026-06-02

Quarto book を消費する MCP catalog 用スクリプト群の初回リリース．
親リポジトリ (python-package-guideline) に git submodule として `scripts/` に
組み込んで使う．

### Added

- `rules_catalog.py`: `.qmd` の front matter と本文から rules-catalog dict を
  組み立てる純粋ロジック層 (I/O なし・pytest 対象)．front matter / TL;DR /
  `allowed-mcp-read` ブロックの抽出，`applies-to`・`related-rules` の正規化
  (旧形式の後方互換)，`vector_text`・`phase_inference` の集約を行う．
- `build-rules-catalog.py`: `book/` 配下の `.qmd` を走査して
  `_book/rules-catalog.json` を生成する CLI (Quarto post-render フック想定)．
- `lint-rules.py`: 生成された catalog を `schema-config.yml` の許可リスト・制約
  (Rule ID 形式・enum・文字数・dangling 参照等) に照らして検証する CLI．
  違反があれば終了コード 1．
- `resolve_schema_config()`: `schema-config.yml` をリポジトリルート優先・
  `scripts/` フォールバックで解決し，submodule 配置の差異を吸収する共有ヘルパー．
- `rules_catalog.py` の純粋ロジックを網羅する pytest スイート (tests/)．

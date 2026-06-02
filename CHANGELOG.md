# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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

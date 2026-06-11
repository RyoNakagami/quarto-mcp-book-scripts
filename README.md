# quarto-mcp-book-scripts

Quarto book の `.qmd` から MCP catalog (`rules-catalog.json`) を生成・検証する
スクリプト群．親リポジトリ (例: `python-package-guideline`) に git submodule として
`scripts/` に組み込んで使う．

## 構成

| ファイル | 役割 |
| --- | --- |
| `rules_catalog.py` | `.qmd` → catalog dict を組み立てる純粋ロジック層 (I/O なし・テスト対象) |
| `build-rules-catalog.py` | `book/` を走査し `_book/rules-catalog.json` を生成する CLI |
| `lint-rules.py` | 生成された catalog を `schema-config.yml` に照らして検証する CLI |

許可リスト・制約の SST (single source of truth) は親リポジトリ側の
`schema-config.yml`．`resolve_schema_config()` がリポジトリルート優先・
`scripts/` フォールバックで解決する．スキーマ仕様は親リポジトリの
`RULES_SCHEMA.md` を参照．

## catalog v1.1: 段階的読み込み用の派生物

MCP サーバが progressive disclosure (コア常駐 → 章のオンデマンド展開) を
O(1) で配信できるよう，build 時に以下を決定的に整形して catalog へ
事前計算する (LLM 要約は使わない)．

| フィールド | 想定ツール | 内容 | token 予算 (既定) |
| --- | --- | --- | --- |
| `overview_md` | `get_overview` | must/must-not 前載せ + 章索引 + ルーティング表 | 4000 |
| `chapters[slug].digest_md` | `read_chapter` | 章内全ルールの詳細 (block の中身は含めない) | 1500 |
| `mcp_blocks[label].content` | `read_block` | コード例等 (v1.0 から存在．`token_count` を付与) | 500 |
| `cheatsheet_md` | `get_cheatsheet` | phase × severity の決定表 | 1000 目安 |

- token 予算は `schema-config.yml` の `constraints` (`overview_max_tokens`
  等) で上書きできる．超過は lint の warning (ビルドは止めない)．
- TL;DR が無いルールは `statement` にフォールバックして派生物に含める．
- v1.0 からフィールド追加のみの後方互換．消費側 (MCP サーバ) は
  `supported_catalog_versions` に `"1.1"` の追加が必要．
- 別リポジトリの Quarto book で試す手順は
  `docs/TESTING_ON_ANOTHER_BOOK.md` を参照．

## submodule として追加する

```bash
# 親リポジトリのルートで
git submodule add <this-repo-url> scripts
```

`schema-config.yml` と `book/`，`_quarto.yml` は親リポジトリ側に置く．

## 使い方

Quarto の post-render フックから build を呼ぶ想定:

```yaml
# _quarto.yml
project:
  post-render:
    - scripts/build-rules-catalog.py
```

手動実行:

```bash
uv run python scripts/build-rules-catalog.py   # _book/rules-catalog.json を生成
uv run python scripts/lint-rules.py            # 生成物を検証 (違反で exit 1)
```

## 開発

```bash
uv run pytest          # rules_catalog.py の純粋ロジックを検証
uv run ruff check .
uv run ruff format .
```

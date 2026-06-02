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

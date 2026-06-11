"""rules_catalog.py

book/ 配下の .qmd を直接パースして rules-catalog の dict を組み立てる純粋ロジック層．

I/O (ファイル読み書き・stderr 出力) は CLI 層 (build-rules-catalog.py) に分離し，
ここでは「テキスト → catalog dict」「front matter / 本文の抽出・正規化」だけを担う．
これにより in-memory のテキストを渡すだけで全挙動を pytest で検証できる．

book プロジェクトは gfm 並列出力に非対応のため，.md を経由せず .qmd を直接読む．
front matter (rules 等) と本文 (TL;DR / allowed-mcp-read) の両方を抽出する．

許可リスト・制約 (enum, Rule ID 形式等) の SST は scripts/schema-config.yml であり，
catalog に対する検証は scripts/lint-rules.py が担う．本モジュールは抽出・組み立てに専念し，
構築段階で気付ける軽微な異常 (slug 欠落・ID 形式・block の dangling 参照等) のみ
warning として返す．
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

# ---------------------------------------------------------------------------
# 定数
# ---------------------------------------------------------------------------

# 1.1: overview_md / chapters[].digest_md / cheatsheet_md / token_count を追加 (追加のみ・後方互換)
CATALOG_VERSION = "1.1"

# 派生 markdown の token 予算の既定値．SST は schema-config.yml の constraints で，
# lint-rules.py が上書きを読む．超過は warning (ビルドは止めない)．
DEFAULT_TOKEN_BUDGETS = {
    "overview_max_tokens": 4000,
    "chapter_digest_max_tokens": 1500,
    "block_max_tokens": 500,
}

# cheatsheet / overview で severity を並べる優先順．未知の値は末尾にアルファベット順．
SEVERITY_ORDER = ["required", "forbidden", "recommended"]

# Rule ID 形式の既定パターン．SST は schema-config.yml の constraints.rule_id_pattern．
# CLI 層が schema-config から読んで build_catalog に渡すが，
# 単体でも動くよう同値の既定をここに置く．
DEFAULT_RULE_ID_PATTERN = r"^[A-Z]+-[A-Z]+-\d{3}$"

# allowed-mcp-read ブロック: label と rules 属性を持つ
# ::: の数 (3 個以上) と ::: と { の間のスペースは任意 (Quarto はどちらも許容)
MCP_BLOCK_RE = re.compile(
    r":::+\s*\{\.allowed-mcp-read\s+"
    r'label="([^"]+)"\s+'
    r'rules="([^"]+)"\}'
    r"(.*?):::",
    re.DOTALL,
)


# ---------------------------------------------------------------------------
# front matter / 本文の抽出・正規化 (純粋関数)
# ---------------------------------------------------------------------------


def split_front_matter(text: str) -> tuple[dict | None, str]:
    """先頭 YAML front matter と本文を分離する．

    Returns:
        (front_matter_dict or None, body_str)
    """
    if not text.startswith("---"):
        return None, text
    try:
        end = text.index("\n---", 3)
    except ValueError:
        return None, text
    fm_raw = text[3:end]
    body = text[end + 4 :]  # "\n---" の後ろ
    try:
        fm = yaml.safe_load(fm_raw)
    except yaml.YAMLError:
        return None, body
    return (fm if isinstance(fm, dict) else None), body


def normalize_applies_to(raw) -> dict:
    """applies-to を {primary, contextual} に正規化する (B-1)．

    旧形式 (フラットな配列) は全て primary 扱い．
    """
    if isinstance(raw, dict):
        return {
            "primary": list(raw.get("primary", []) or []),
            "contextual": list(raw.get("contextual", []) or []),
        }
    return {"primary": list(raw or []), "contextual": []}


def normalize_related(raw) -> list[dict]:
    """related-rules を [{id, type}] に正規化する (B-5)．

    旧形式 (ID 文字列の配列) は type=prerequisite 扱い．
    """
    out: list[dict] = []
    for item in raw or []:
        if isinstance(item, dict):
            out.append({"id": item.get("id"), "type": item.get("type", "prerequisite")})
        else:
            out.append({"id": item, "type": "prerequisite"})
    return out


def html_url(site_url: str, qmd_path: Path) -> str:
    """qmd のパスから book プロジェクトの公開 HTML URL を組み立てる．

    book/004_testing/posts/fixture-design.qmd
      -> {site_url}/book/004_testing/posts/fixture-design.html
    """
    rel = qmd_path.with_suffix(".html").as_posix()
    return f"{site_url}/{rel}" if site_url else f"/{rel}"


def extract_mcp_blocks(body: str, slug: str) -> list[dict]:
    """本文から allowed-mcp-read ブロックを抽出する．"""
    blocks: list[dict] = []
    for m in MCP_BLOCK_RE.finditer(body):
        blocks.append(
            {
                "label": m.group(1).strip(),
                "rule_ids": [r.strip() for r in m.group(2).split(",") if r.strip()],
                "content": m.group(3).strip(),
                "chapter_slug": slug,
            }
        )
    return blocks


def extract_tldr_by_rule(body: str, rule_ids: list[str]) -> dict[str, str]:
    """## TL;DR セクションから各 Rule ID を含む箇条書き行を抽出する．"""
    tldr: dict[str, str] = {}
    m = re.search(r"##\s*TL;DR\s*\n(.*?)(?=\n##\s|\n---|\Z)", body, re.DOTALL)
    if not m:
        return tldr
    section = m.group(1)
    for rid in rule_ids:
        line_m = re.search(
            rf"[-*]\s*\*\*{re.escape(rid)}\*\*.*?(?=\n[-*]\s|\Z)",
            section,
            re.DOTALL,
        )
        if line_m:
            tldr[rid] = line_m.group(0).strip()
    return tldr


def load_site_url(quarto_yml_text: str) -> str:
    """_quarto.yml のテキストから book.site-url を読む．GH Pages の公開先 URL．"""
    try:
        cfg = yaml.safe_load(quarto_yml_text)
    except yaml.YAMLError:
        return ""
    if not isinstance(cfg, dict):
        return ""
    return (cfg.get("book", {}) or {}).get("site-url", "").rstrip("/")


def rule_id_pattern_from_schema(schema_config_text: str) -> str:
    """schema-config.yml のテキストから constraints.rule_id_pattern を読む．

    欠落・パース不能なら DEFAULT_RULE_ID_PATTERN にフォールバックする．
    """
    try:
        cfg = yaml.safe_load(schema_config_text)
    except yaml.YAMLError:
        return DEFAULT_RULE_ID_PATTERN
    if not isinstance(cfg, dict):
        return DEFAULT_RULE_ID_PATTERN
    return (cfg.get("constraints", {}) or {}).get(
        "rule_id_pattern", DEFAULT_RULE_ID_PATTERN
    )


# ---------------------------------------------------------------------------
# 派生 markdown (overview / digest / cheatsheet) の生成 (純粋関数)
#
# MCP サーバが get_overview / read_chapter / get_cheatsheet で O(1) 返却できるよう，
# build 時に決定的に整形して catalog へ事前計算しておく．LLM 要約は使わない．
# TL;DR が無いルールは statement にフォールバックし，欠落しても漏れない (warning のみ)．
# ---------------------------------------------------------------------------


def estimate_tokens(text: str) -> int:
    """token 数の概算．ASCII は ~4 文字/token，非 ASCII (CJK) は ~1 token/文字の経験則．

    budget 検査と応答コスト表示に使う目安であり，正確な tokenizer ではない．
    """
    ascii_chars = sum(1 for c in text if c.isascii())
    return ascii_chars // 4 + (len(text) - ascii_chars)


def rule_one_liner(rule: dict) -> str:
    """overview / cheatsheet 用の 1 行表現．

    TL;DR があればその先頭行 (箇条書き記号は除去)，無ければ
    statement から同じ形 (**ID** (severity): ...) を組み立てる．
    """
    tldr = (rule.get("tldr") or "").strip()
    if tldr:
        first = tldr.splitlines()[0].strip()
        return re.sub(r"^[-*]\s*", "", first)
    severity = rule.get("severity") or "?"
    statement = rule.get("statement") or ""
    return f"**{rule.get('id')}** ({severity}): {statement}"


def _severity_sort_key(severity: str | None) -> tuple[int, str]:
    s = severity or ""
    if s in SEVERITY_ORDER:
        return (SEVERITY_ORDER.index(s), s)
    return (len(SEVERITY_ORDER), s)


def render_chapter_digest(chapter: dict, rules: list[dict]) -> str:
    """1 章ぶんの digest markdown (read_chapter の応答本体) を組み立てる．

    block の中身は含めない (read_block で個別取得) ことで budget 内に収める．
    """
    lines: list[str] = [
        f"# {chapter.get('title') or chapter['slug']} ({chapter['slug']})",
        "",
    ]

    applies = chapter.get("applies_to", {})
    meta: list[str] = []
    if chapter.get("phase"):
        meta.append(f"- phase: {', '.join(chapter['phase'])}")
    if applies.get("primary"):
        meta.append(f"- applies-to (primary): {', '.join(applies['primary'])}")
    if applies.get("contextual"):
        meta.append(f"- applies-to (contextual): {', '.join(applies['contextual'])}")
    if chapter.get("rule_type"):
        meta.append(f"- rule-type: {chapter['rule_type']}")
    # related-rules は章レベル共有なので先頭ルールから 1 度だけ出す
    if rules and rules[0].get("related_rules"):
        rels = ", ".join(
            f"{rel.get('id')} ({rel.get('type')})" for rel in rules[0]["related_rules"]
        )
        meta.append(f"- related: {rels}")
    if chapter.get("url"):
        meta.append(f"- url: {chapter['url']}")
    lines += meta + ["", "## Rules", ""]

    for r in rules:
        lines.append(f"### {r['id']} — {r.get('statement') or ''}")
        lines.append("")
        lines.append(f"- severity: {r.get('severity')} / maturity: {r.get('maturity')}")
        if (r.get("rationale") or "").strip():
            lines.append(f"- rationale: {r['rationale'].strip()}")
        for exc in r.get("exceptions", []):
            ref = f" (ref: {exc.get('ref_rule')})" if exc.get("ref_rule") else ""
            lines.append(f"- exception: {exc.get('condition')}{ref}")
        if r.get("mcp_block_labels"):
            lines.append(f"- blocks: {', '.join(r['mcp_block_labels'])}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_overview(catalog: dict) -> str:
    """catalog 全体の overview markdown (get_overview の応答本体) を組み立てる．

    must/must-not (required・forbidden) の 1 行表現を前載せし，
    章索引とファイルルーティング表 (phase_inference) を続ける．
    """
    rules = catalog.get("rules", [])
    chapters = catalog.get("chapters", {})

    lines: list[str] = [
        "# Rules Catalog Overview",
        "",
        f"{len(rules)} rules / {len(chapters)} chapters．"
        "詳細は read_chapter(slug)，コード例は read_block(label) で取得する．",
        "",
    ]
    if catalog.get("phases"):
        lines.append(f"- phases: {', '.join(catalog['phases'])}")
    if catalog.get("categories"):
        lines.append(f"- categories: {', '.join(catalog['categories'])}")
    lines.append("")

    musts = [r for r in rules if r.get("severity") in ("required", "forbidden")]
    if musts:
        lines += ["## Must / Must-not", ""]
        for r in sorted(
            musts, key=lambda r: (_severity_sort_key(r.get("severity")), r["id"])
        ):
            lines.append(f"- {rule_one_liner(r)} (章: {r['chapter_slug']})")
        lines.append("")

    if chapters:
        rule_ids_by_chapter: dict[str, list[str]] = {}
        for r in rules:
            rule_ids_by_chapter.setdefault(r["chapter_slug"], []).append(r["id"])
        lines += [
            "## Chapters",
            "",
            "| slug | title | phase | rules |",
            "| --- | --- | --- | --- |",
        ]
        for slug, ch in chapters.items():
            lines.append(
                f"| {slug} | {ch.get('title') or ''} "
                f"| {', '.join(ch.get('phase', []))} "
                f"| {', '.join(rule_ids_by_chapter.get(slug, []))} |"
            )
        lines.append("")

    if catalog.get("phase_inference"):
        lines += [
            "## File routing (glob → phase)",
            "",
            "| glob | phase |",
            "| --- | --- |",
        ]
        for glob, phases in catalog["phase_inference"].items():
            lines.append(f"| {glob} | {', '.join(phases)} |")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_cheatsheet(catalog: dict) -> str:
    """phase × severity の決定表 markdown (get_cheatsheet の応答本体) を組み立てる．"""
    rules = catalog.get("rules", [])
    lines: list[str] = ["# Cheatsheet", ""]

    by_phase: dict[str, list[dict]] = {}
    for r in rules:
        for p in r.get("phase", []):
            by_phase.setdefault(p, []).append(r)

    for phase in sorted(by_phase):
        lines += [f"## phase: {phase}", ""]
        by_severity: dict[str, list[dict]] = {}
        for r in by_phase[phase]:
            by_severity.setdefault(r.get("severity") or "?", []).append(r)
        for severity in sorted(by_severity, key=_severity_sort_key):
            lines += [f"### {severity}", ""]
            for r in sorted(by_severity[severity], key=lambda r: r["id"]):
                lines.append(f"- {rule_one_liner(r)} (章: {r['chapter_slug']})")
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def attach_derived(catalog: dict) -> None:
    """派生 markdown と token 概算を catalog に書き込む (build_catalog の最終段)．"""
    rules_by_chapter: dict[str, list[dict]] = {}
    for r in catalog["rules"]:
        rules_by_chapter.setdefault(r["chapter_slug"], []).append(r)

    for slug, ch in catalog["chapters"].items():
        digest = render_chapter_digest(ch, rules_by_chapter.get(slug, []))
        ch["digest_md"] = digest
        ch["token_count"] = estimate_tokens(digest)

    for block in catalog["mcp_blocks"].values():
        block["token_count"] = estimate_tokens(block["content"])

    catalog["overview_md"] = render_overview(catalog)
    catalog["cheatsheet_md"] = render_cheatsheet(catalog)
    catalog["token_counts"] = {
        "overview_md": estimate_tokens(catalog["overview_md"]),
        "cheatsheet_md": estimate_tokens(catalog["cheatsheet_md"]),
    }


# ---------------------------------------------------------------------------
# catalog 組み立て (純粋関数)
# ---------------------------------------------------------------------------


@dataclass
class QmdSource:
    """1 つの .qmd の入力．パスはリポジトリルートからの相対 (.qmd)．"""

    rel_path: Path
    text: str


@dataclass
class BuildResult:
    """catalog 組み立て結果．catalog は JSON 化対象，warnings は人向けの警告．

    generated_at は意図的に含めない (純粋性を保つため CLI 層で付与する)．
    """

    catalog: dict
    warnings: list[str] = field(default_factory=list)


def empty_catalog(site_url: str) -> dict:
    return {
        "version": CATALOG_VERSION,
        "generated_at": None,  # CLI 層が ISO8601 を上書きする (純粋性のため None)
        "site_url": site_url,
        "rules": [],
        "chapters": {},
        "mcp_blocks": {},  # label -> block
        "phase_inference": {},  # glob -> [phase]
        "phases": [],
        "categories": [],
        # 派生物 (attach_derived が build の最終段で上書きする)
        "overview_md": "",  # get_overview 用 (~4k tokens)
        "cheatsheet_md": "",  # get_cheatsheet 用 (~1k tokens)
        "token_counts": {},  # {"overview_md": n, "cheatsheet_md": n}
    }


def build_catalog(
    sources: list[QmdSource],
    site_url: str = "",
    rule_id_pattern: str = DEFAULT_RULE_ID_PATTERN,
) -> BuildResult:
    """QmdSource の列から catalog dict を組み立てる (副作用なし)．

    rules フィールドを持たない章 (index.qmd, glossary.qmd 等) は自動スキップする．
    site_url は呼び出し側 (_quarto.yml 由来)，rule_id_pattern は schema-config.yml 由来．
    """
    catalog = empty_catalog(site_url)
    rule_id_re = re.compile(rule_id_pattern)

    phases_seen: set[str] = set()
    categories_seen: set[str] = set()
    phase_inference: dict[str, set] = {}
    warnings: list[str] = []

    for src in sorted(sources, key=lambda s: s.rel_path.as_posix()):
        qmd = src.rel_path
        fm, body = split_front_matter(src.text)

        # rules を持たない章 (index.qmd, glossary.qmd 等) はスキップ
        if not fm or "rules" not in fm:
            continue

        slug = fm.get("slug")
        if not slug:
            warnings.append(f"{qmd}: 'slug' がありません")
            continue

        rule_ids_in_chapter = [r.get("id") for r in fm["rules"] if r.get("id")]
        chapter_url = html_url(site_url, qmd)
        applies = normalize_applies_to(fm.get("applies-to"))
        chapter_phases = fm.get("phase", []) or []

        # related-rules は章レベル (front matter トップレベル) の定義．
        # 章内の全ルールが共有するので，ルールごとに再計算せずここで 1 度だけ正規化する．
        related = normalize_related(fm.get("related-rules", []))

        # TL;DR 抽出
        tldr_map = extract_tldr_by_rule(body, rule_ids_in_chapter)
        if not tldr_map:
            warnings.append(f"{qmd}: ## TL;DR が無い，または Rule ID を含みません")

        # allowed-mcp-read ブロック抽出
        blocks = extract_mcp_blocks(body, slug)
        block_labels_by_rule: dict[str, list[str]] = {}
        for block in blocks:
            label = block["label"]
            if label in catalog["mcp_blocks"]:
                warnings.append(f"{qmd}: block label 重複 {label!r}")
                continue
            catalog["mcp_blocks"][label] = block
            for rid in block["rule_ids"]:
                if rid not in rule_ids_in_chapter:
                    warnings.append(
                        f"{qmd}: block {label!r} が未定義ルール {rid!r} を参照"
                    )
                block_labels_by_rule.setdefault(rid, []).append(label)

        # phase 推定テーブルへの寄与 (glob -> phase)
        for pattern in applies["primary"] + applies["contextual"]:
            phase_inference.setdefault(pattern, set()).update(chapter_phases)

        catalog["chapters"][slug] = {
            "slug": slug,
            "title": fm.get("title"),
            "path": qmd.as_posix(),  # .qmd パス (gfm 非生成のため)
            "url": chapter_url,
            "phase": chapter_phases,
            "applies_to": applies,
            "rule_type": fm.get("rule-type"),
            "mcp_block_labels": [b["label"] for b in blocks],
        }

        for rule in fm["rules"]:
            rule_id = rule.get("id", "")
            if not rule_id:
                warnings.append(f"{qmd}: id の無いルールがあります")
                continue
            if not rule_id_re.match(rule_id):
                warnings.append(f"{qmd}: Rule ID 形式不正 {rule_id!r}")

            exceptions = rule.get("exceptions", []) or []

            # ルール単位ベクター用テキスト (statement + rationale + tldr)
            vector_text = "\n".join(
                filter(
                    None,
                    [
                        rule.get("statement", ""),
                        rule.get("rationale", ""),
                        tldr_map.get(rule_id, ""),
                    ],
                )
            )

            catalog["rules"].append(
                {
                    "id": rule_id,
                    "statement": rule.get("statement"),
                    "severity": rule.get("severity"),
                    "maturity": rule.get("maturity", "stable"),
                    "rationale": rule.get("rationale", ""),
                    "tldr": tldr_map.get(rule_id, ""),
                    "phase": chapter_phases,
                    "applies_to": applies,
                    "rule_type": fm.get("rule-type"),
                    "chapter_slug": slug,
                    "chapter_path": qmd.as_posix(),
                    "chapter_url": chapter_url,
                    "related_rules": related,
                    "exceptions": exceptions,
                    "mcp_block_labels": block_labels_by_rule.get(rule_id, []),
                    "vector_text": vector_text,
                }
            )

            for p in chapter_phases:
                phases_seen.add(p)
            if "-" in rule_id:
                categories_seen.add(rule_id.split("-")[0])

    catalog["phases"] = sorted(phases_seen)
    catalog["categories"] = sorted(categories_seen)
    catalog["phase_inference"] = {
        k: sorted(v) for k, v in sorted(phase_inference.items())
    }

    attach_derived(catalog)

    return BuildResult(catalog=catalog, warnings=warnings)


def read_sources(book_dir: Path, root: Path) -> list[QmdSource]:
    """book_dir 配下の .qmd を再帰的に読み，root 相対の QmdSource にする．"""
    sources: list[QmdSource] = []
    for qmd in sorted(book_dir.rglob("*.qmd")):
        sources.append(
            QmdSource(
                rel_path=qmd.relative_to(root),
                text=qmd.read_text(encoding="utf-8"),
            )
        )
    return sources


def resolve_schema_config(script_file: Path) -> Path:
    """schema-config.yml の場所を解決する (build-catalog と lint で共有)．

    このスクリプト群は submodule として <repo>/scripts/ に置かれる想定．
    SST である schema-config.yml はリポジトリルート (= scripts/ の一つ上) に
    置くのを正とし，無ければ scripts/ 直下のものにフォールバックする．
    どちらも存在しない場合はルート側のパスを返す (呼び出し側が存在チェックする)．
    """
    scripts_dir = script_file.resolve().parent
    root_candidate = scripts_dir.parent / "schema-config.yml"
    if root_candidate.exists():
        return root_candidate
    return scripts_dir / "schema-config.yml"

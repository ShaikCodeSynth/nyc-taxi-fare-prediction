"""Documentation checks: every relative link resolves, every ADR is indexed and complete, and the
headline numbers in the senior documents match the committed result tables."""
import re
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
TABLES = ROOT / "reports" / "tables"
TEST_TRIPS = 11_845_326

MARKDOWN = [ROOT / "README.md", ROOT / "CHANGELOG.md"] + sorted(DOCS.rglob("*.md"))
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


@pytest.mark.parametrize("doc", MARKDOWN, ids=lambda p: str(p.relative_to(ROOT)))
def test_relative_links_resolve(doc):
    broken = []
    for target in LINK.findall(_text(doc)):
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        path = target.split("#", 1)[0]
        if not (doc.parent / path).exists():
            broken.append(target)
    assert not broken, f"broken links in {doc.name}: {broken}"


def test_every_adr_is_indexed_and_complete():
    index = _text(DOCS / "adr" / "README.md")
    records = sorted((DOCS / "adr").glob("[0-9][0-9][0-9][0-9]-*.md"))
    assert len(records) >= 9
    for record in records:
        assert f"]({record.name})" in index, f"{record.name} missing from the ADR index"
        text = _text(record)
        assert text.startswith(f"# ADR-{record.name[:4]}:")
        for section in ("- **Status:**", "## Context", "## Decision", "## Consequences"):
            assert section in text, f"{record.name} has no '{section}'"


def _test_metrics(role: str) -> pd.Series:
    return pd.read_csv(TABLES / "stage_08_test_metrics.csv").set_index("role").loc[role]


def test_model_card_headline_matches_the_test_table():
    card, m = _text(DOCS / "model_card.md"), _test_metrics("selected")
    assert f"**${m.mae:.2f}**" in card
    assert f"**{m.within_band_rate:.1%}**" in card
    assert f"**{m.large_over_estimate_rate:.2%}**" in card
    assert f"**{m.large_under_estimate_rate:.2%}**" in card
    assert f"**{m.gain_over_baseline:.1%}**" in card


def test_business_impact_counts_match_the_test_table():
    page = _text(DOCS / "business_impact.md")
    sel, base = _test_metrics("selected"), _test_metrics("baseline")
    for col in ("large_over_estimate_rate", "large_under_estimate_rate"):
        model, baseline = round(sel[col] * TEST_TRIPS), round(base[col] * TEST_TRIPS)
        assert f"**{model:,}**" in page and f"{baseline:,}" in page
        assert f"-{baseline - model:,}" in page
    outside_model = round((1 - sel.within_band_rate) * TEST_TRIPS)
    outside_base = round((1 - base.within_band_rate) * TEST_TRIPS)
    assert f"**{outside_model:,}**" in page and f"-{outside_base - outside_model:,}" in page

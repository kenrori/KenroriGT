from pathlib import Path

from kenrorigt.cli import build_parser
from kenrorigt.ui import server


def test_product_names():
    assert build_parser().prog == "kenrori-localize"
    assert "Kenrori Localize" in build_parser().format_help()
    assert "<title>Kenrori Localize</title>" in (server.STATIC / "index.html").read_text("utf8")
    assert Path("README.md").read_text("utf8").startswith("# Kenrori Localize\n")
    assert 'name="kenrori-localize"' in Path("packaging/kenrori-localize.spec").read_text("utf8")

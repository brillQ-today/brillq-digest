"""The Python examples of the README run as they are printed."""

import re
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent


def blocks(name):
    """The Python code of a document, without the indentation of a list."""
    found = re.findall(r"(?ms)^( *)```python\n(.*?)^ *```", (ROOT / name).read_text(encoding="utf-8"))
    return [re.sub(rf"(?m)^{indent}", "", code) for indent, code in found]


def test_the_example_of_the_readme(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    days = [f"2026-03-{day:02}" for day in range(1, 31)]
    (tmp_path / "orders.csv").write_text("order,country,amount\n" + "".join(f"A-{n},{'PL' if n % 3 else 'DE'},{n}.50\n" for n in range(40)), encoding="utf-8")
    (tmp_path / "umsatz.csv").write_text("Datum;Umsatz\n" + "".join(f"0{n}.03.2026;{n}.234,50\n" for n in range(1, 9)), encoding="utf-8")
    (tmp_path / "traffic.csv").write_text("time,requests\n" + "".join(f"{day},{100 + n}\n" for n, day in enumerate(days)), encoding="utf-8")
    encoding = SimpleNamespace(name="o200k_base", encode_ordinary=str.split)
    tiktoken = SimpleNamespace(list_encoding_names=lambda: ["o200k_base"], encoding_name_for_model=lambda model: "o200k_base", get_encoding=lambda name: encoding)
    monkeypatch.setitem(sys.modules, "tiktoken", tiktoken)
    names = {"rows": [{"order": n, "amount": n * 2} for n in range(40)], "values": [100 + n for n in range(30)], "timestamps": days}
    said = []
    for statement in blocks("README.md")[0].split("\n"):
        exec(statement, names)
        if statement.startswith("digest_"):
            said.append(eval(statement, names))
        elif statement.startswith("prompt_part"):
            said.append(names["prompt_part"])
    assert [text.splitlines()[0].partition(":")[0] for text in said] == ["Table", "Table", "Series requests", "Series requests", "Table", "Series", "Table"]
    assert "1.234,50" in said[4] and "2026-03-01 to 2026-03-08" in said[4] and names["count_tokens"]("one two") == 2

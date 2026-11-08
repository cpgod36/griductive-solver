import random

import pytest

from deduction.core import PuzzleFormatError, Status, load_puzzle, parse_puzzle


def test_sample_loads(sample_puzzle):
    assert sample_puzzle.name == "Sample 3x3"
    assert sample_puzzle.size == 3
    assert sample_puzzle.initial == ("B2",)
    assert [c.cell for c in sample_puzzle.characters] == list(sample_puzzle.board.cells)
    assert sample_puzzle.character("B1").status is Status.CRIMINAL


def test_character_order_in_file_does_not_matter(sample_data, sample_puzzle):
    random.Random(0).shuffle(sample_data["characters"])
    assert parse_puzzle(sample_data).characters == sample_puzzle.characters


def test_invalid_json_file(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(PuzzleFormatError, match="broken.json"):
        load_puzzle(path)


def test_file_with_byte_order_mark_loads(tmp_path, sample_path, sample_puzzle):
    path = tmp_path / "bom.json"
    path.write_bytes(b"\xef\xbb\xbf" + sample_path.read_bytes())
    assert load_puzzle(path) == sample_puzzle


def test_file_that_is_not_utf8(tmp_path):
    path = tmp_path / "legacy.json"
    path.write_bytes(b'{"name": "\xe0\xff"}')
    with pytest.raises(PuzzleFormatError, match="legacy.json"):
        load_puzzle(path)


def set_names(data, names):
    """Give the first characters ``names`` and the rest names that sort after them."""
    filler = ["Xa", "Xb", "Xc", "Xd", "Xe", "Xf", "Xg", "Xh", "Xi"]
    for character, name in zip(data["characters"], list(names) + filler[len(names):]):
        character["name"] = name


@pytest.mark.parametrize(
    "names",
    [("Hà", "Hai"), ("An", "Ân", "Bình"), ("Dũng", "Em"), ("Đức", "Dũng", "Em"), ("Bảo", "Đức", "Giang")],
)
def test_vietnamese_names_sort_as_people_read_them(sample_data, names):
    set_names(sample_data, names)
    assert parse_puzzle(sample_data)


@pytest.mark.parametrize("names", [("Dũng", "Đức"), ("Hai", "Hà"), ("Giang", "Đức")])
def test_vietnamese_names_out_of_order(sample_data, names):
    set_names(sample_data, names)
    with pytest.raises(PuzzleFormatError, match="alphabetical"):
        parse_puzzle(sample_data)


def test_same_name_in_different_unicode_forms_is_a_duplicate(sample_data):
    set_names(sample_data, ("Hà", "Hà"))
    with pytest.raises(PuzzleFormatError, match="unique"):
        parse_puzzle(sample_data)


@pytest.mark.parametrize("key", ["name", "size", "characters", "initial"])
def test_missing_top_level_field(sample_data, key):
    del sample_data[key]
    with pytest.raises(PuzzleFormatError, match=key):
        parse_puzzle(sample_data)


def test_unknown_field_is_rejected(sample_data):
    sample_data["solution"] = []
    with pytest.raises(PuzzleFormatError, match="solution"):
        parse_puzzle(sample_data)


def test_size_must_be_valid(sample_data):
    sample_data["size"] = 0
    with pytest.raises(PuzzleFormatError, match="size"):
        parse_puzzle(sample_data)


def test_missing_character(sample_data):
    sample_data["characters"].pop()
    with pytest.raises(PuzzleFormatError, match="C3"):
        parse_puzzle(sample_data)


def test_duplicate_cell(sample_data):
    sample_data["characters"][1]["cell"] = "A1"
    with pytest.raises(PuzzleFormatError, match="duplicate"):
        parse_puzzle(sample_data)


def test_off_board_character(sample_data):
    sample_data["characters"][0]["cell"] = "D9"
    with pytest.raises(PuzzleFormatError, match="D9"):
        parse_puzzle(sample_data)


def test_names_must_be_unique(sample_data):
    sample_data["characters"][1]["name"] = "AN"
    with pytest.raises(PuzzleFormatError, match="unique"):
        parse_puzzle(sample_data)


def test_names_must_be_alphabetical(sample_data):
    sample_data["characters"][0]["name"] = "Zed"
    with pytest.raises(PuzzleFormatError, match="alphabetical"):
        parse_puzzle(sample_data)


def test_invalid_status(sample_data):
    sample_data["characters"][4]["status"] = "MAYBE"
    with pytest.raises(PuzzleFormatError, match=r"characters\[4\].status"):
        parse_puzzle(sample_data)


def test_clue_referencing_off_board_cell(sample_data):
    sample_data["characters"][5]["clue"] = {"type": "FACT", "cell": "E5", "status": "CRIMINAL"}
    with pytest.raises(PuzzleFormatError, match="clue of C2"):
        parse_puzzle(sample_data)


def test_clue_referencing_off_board_row(sample_data):
    sample_data["characters"][0]["clue"]["region"]["row"] = 9
    with pytest.raises(PuzzleFormatError, match="clue of A1"):
        parse_puzzle(sample_data)


@pytest.mark.parametrize("initial", [[], ["B2", "B2"], ["Z9"], "B2"])
def test_invalid_initial_cells(sample_data, initial):
    sample_data["initial"] = initial
    with pytest.raises(PuzzleFormatError, match="initial"):
        parse_puzzle(sample_data)

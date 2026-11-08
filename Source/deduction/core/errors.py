"""Exceptions raised by the core package."""


class CoreError(Exception):
    """Base class for every error raised by ``deduction.core``."""


class InvalidCellError(CoreError):
    """A cell identifier is malformed or lies outside the board."""


class InvalidRegionError(CoreError):
    """A region is malformed or refers to something outside the board."""


class InvalidVerdictError(CoreError):
    """A submitted verdict is neither CRIMINAL nor INNOCENT."""


class PuzzleFormatError(CoreError):
    """A puzzle file or clue description does not follow the JSON format."""


class PuzzleIntegrityError(CoreError):
    """A verdict was proved from the public clues but disagrees with the solution.

    True clues cannot prove a false verdict, so this means the puzzle data is
    wrong or the judge has a bug. The message never names the hidden status.
    """

"""cards: planning as typed, linked cards, kept in decks (docs/design.md)."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version('cards')
except PackageNotFoundError:  # run from a checkout without installing
    __version__ = '0.0.0'

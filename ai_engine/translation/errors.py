class TranslationError(Exception):
    """A translation failure that can be reported without printing input text."""


class InvalidInputError(TranslationError):
    """The input is unsuitable for a single Kannada form answer."""


class ModelUnavailableError(TranslationError):
    """The selected local model or device cannot be used."""

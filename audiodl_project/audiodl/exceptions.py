class AudioDlError(Exception):
    """Base project exception."""


class DependencyError(AudioDlError):
    """Raised when an external dependency is missing."""


class InputError(AudioDlError):
    """Raised when user input is invalid."""


class DownloadError(AudioDlError):
    """Raised when download/conversion fails."""

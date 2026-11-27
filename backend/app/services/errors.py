class ApiError(Exception):
    """Raised by services; main.py turns it into an HTTP response."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status, self.message = status, message

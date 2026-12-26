"""Business rules, free of HTTP. Routers parse the request and call these functions; they raise DomainError, never HTTPException."""


class DomainError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status, self.detail = status, detail

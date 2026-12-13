"""Stable application errors for private YAZIO API failures."""


class YazioError(Exception):
    """Base error that never embeds response bodies or credentials."""

    code = "yazio_error"
    default_message = "YAZIO request failed"

    def __init__(self, *, status_code: int | None = None) -> None:
        self.status_code = status_code
        super().__init__(self.default_message)


class YazioConfigurationError(YazioError):
    """Required settings are missing or invalid; names only, never values."""

    code = "invalid_configuration"
    default_message = (
        "YAZIO settings are missing or invalid; check the environment variables"
    )

    def __init__(self, variables: list[str]) -> None:
        super().__init__()
        self.args = (f"{self.default_message}: {', '.join(variables)}",)


class YazioInvalidQuantityError(YazioError):
    """The requested quantity cannot be converted to the product's base unit."""

    code = "invalid_quantity"

    def __init__(self, message: str) -> None:
        super().__init__()
        self.args = (message,)


class YazioIncompleteProfileError(YazioError):
    """The profile lacks the country required by product search."""

    code = "incomplete_profile"
    default_message = "The YAZIO profile has no country, which search requires"


class YazioAuthenticationError(YazioError):
    """Credentials or a refresh token were rejected."""

    code = "authentication_failed"
    default_message = "YAZIO authentication failed"


class YazioVersionBlockedError(YazioError):
    """The configured User-Agent identifies a retired client version."""

    code = "version_blocked"
    default_message = (
        "YAZIO rejected the client version; set YAZIO_USER_AGENT to a current one"
    )


class YazioHttpError(YazioError):
    """YAZIO returned an unsuccessful HTTP status."""

    code = "http_error"
    default_message = "YAZIO returned an HTTP error"


class YazioTransportError(YazioError):
    """The request could not reach YAZIO or timed out."""

    code = "transport_error"
    default_message = "Could not communicate with YAZIO"


class YazioInvalidResponseError(YazioError):
    """YAZIO returned a body that does not match the observed schema."""

    code = "invalid_response"
    default_message = "YAZIO returned an invalid response"


class YazioItemNotFoundError(YazioError):
    """A requested diary entry was not present in the declared bucket."""

    code = "item_not_found"
    default_message = "The YAZIO diary item was not found"


class YazioMutationVerificationError(YazioError):
    """A write acknowledgement could not be confirmed by reading it back."""

    code = "mutation_not_verified"
    default_message = "The YAZIO diary mutation could not be verified"

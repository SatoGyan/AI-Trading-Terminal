class BrokerIntegrationError(RuntimeError):
    """Base exception for broker integration failures."""


class BrokerAuthenticationError(BrokerIntegrationError):
    """Raised when a broker rejects an authentication exchange."""


class BrokerConfigurationError(BrokerIntegrationError):
    """Raised when required broker credentials or settings are missing."""

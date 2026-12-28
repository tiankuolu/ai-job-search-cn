"""Application delivery and résumé services."""

__all__ = ["DeliveryService"]


def __getattr__(name: str):
    if name == "DeliveryService":
        from .service import DeliveryService

        return DeliveryService
    raise AttributeError(name)

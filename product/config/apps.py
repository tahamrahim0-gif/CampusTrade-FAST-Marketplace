from django.apps import AppConfig


class CampusTradeConfig(AppConfig):
    name = "config"
    verbose_name = "CampusTrade Composition Root"

    def ready(self) -> None:
        from config.wiring import wire_default_ports

        wire_default_ports()

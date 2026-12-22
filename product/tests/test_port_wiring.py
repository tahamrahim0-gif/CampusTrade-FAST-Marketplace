"""Tests for config/wiring.py startup port verification (ADR-007)."""

import unittest

from config.wiring import PortRegistry, wire_default_ports
from shared_kernel import (
    PORT_CLOCK,
    PORT_NOTIFICATIONS,
    PORT_WALLET,
    REQUIRED_PORTS,
    FixedClock,
    PortNotConnectedError,
)


class PortWiringTests(unittest.TestCase):
    def test_wire_default_ports_succeeds_and_connects_required_ports(self) -> None:
        reg = PortRegistry()
        wire_default_ports(reg)
        for port_name in REQUIRED_PORTS:
            self.assertIsNotNone(reg.get(port_name))
        self.assertIn(PORT_WALLET, reg.connected_names())

    def test_startup_check_fails_when_a_port_is_not_connected(self) -> None:
        reg = PortRegistry()
        reg.register(PORT_CLOCK, FixedClock())
        # Intentionally omit PORT_NOTIFICATIONS and PORT_WALLET
        with self.assertRaises(PortNotConnectedError) as ctx:
            reg.verify_all_connected(REQUIRED_PORTS)
        self.assertIn(PORT_NOTIFICATIONS, str(ctx.exception))
        self.assertIn(PORT_WALLET, str(ctx.exception))

    def test_lookup_of_unconnected_port_fails(self) -> None:
        reg = PortRegistry()
        with self.assertRaises(PortNotConnectedError):
            reg.get(PORT_CLOCK)

    def test_registering_none_is_rejected(self) -> None:
        reg = PortRegistry()
        with self.assertRaises(PortNotConnectedError):
            reg.register(PORT_CLOCK, None)

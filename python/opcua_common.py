"""Shared OPC UA helpers for the TK-101 pump station.

Connects to the CODESYS Control Win V3 OPC UA server, finds the global
variable lists (GVL_IO, GVL_HMI, GVL_PAR) by browsing, and reads/writes
tags by name, e.g. "GVL_IO.AI_LT101_Level".
"""
import argparse
import logging

from asyncua import Client, ua

DEFAULT_URL = "opc.tcp://localhost:4840"
GVLS = ("GVL_IO", "GVL_HMI", "GVL_PAR")

log = logging.getLogger("opcua")


def add_connection_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--url", default=DEFAULT_URL, help="OPC UA endpoint")
    parser.add_argument("--user", default=None, help="CODESYS device user (if login required)")
    parser.add_argument("--password", default=None, help="CODESYS device password")


class PlcTags:
    """Name-based access to CODESYS global variables over OPC UA."""

    def __init__(self, url: str, user: str | None = None, password: str | None = None):
        self.client = Client(url=url, timeout=10)
        if user:
            self.client.set_user(user)
            self.client.set_password(password or "")
        self.nodes = {}    # "GVL_IO.AI_LT101_Level" -> Node
        self.vtypes = {}   # "GVL_IO.AI_LT101_Level" -> ua.VariantType

    async def connect(self) -> None:
        await self.client.connect()
        await self._discover()
        log.info("Connected, %d tags found", len(self.nodes))

    async def disconnect(self) -> None:
        await self.client.disconnect()

    async def _discover(self) -> None:
        gvl_nodes = {}

        async def walk(node, depth):
            if depth > 9 or len(gvl_nodes) == len(GVLS):
                return
            for child in await node.get_children():
                name = (await child.read_browse_name()).Name
                if name == "Server":
                    continue
                if name in GVLS:
                    gvl_nodes[name] = child
                    continue
                if await child.read_node_class() == ua.NodeClass.Object:
                    await walk(child, depth + 1)

        await walk(self.client.nodes.objects, 0)
        if "GVL_IO" not in gvl_nodes or "GVL_HMI" not in gvl_nodes:
            raise RuntimeError(
                "Could not find GVL_IO / GVL_HMI on the OPC UA server. Check the Symbol "
                "Configuration: 'Support OPC UA features' ticked, GVLs selected, then "
                "Build + download. Found: %s" % list(gvl_nodes))

        for gvl, gnode in gvl_nodes.items():
            for var in await gnode.get_children():
                name = (await var.read_browse_name()).Name
                key = f"{gvl}.{name}"
                self.nodes[key] = var
                try:
                    self.vtypes[key] = await var.read_data_type_as_variant_type()
                except Exception:  # noqa: BLE001 - arrays/structs we only read
                    self.vtypes[key] = None

    async def read(self, names: list[str]) -> dict:
        names = [n for n in names if n in self.nodes]
        values = await self.client.read_values([self.nodes[n] for n in names])
        return dict(zip(names, values))

    async def write(self, values: dict) -> None:
        nodes, dvs = [], []
        for name, value in values.items():
            if name not in self.nodes:
                log.warning("Unknown tag %s", name)
                continue
            vtype = self.vtypes.get(name)
            if vtype == ua.VariantType.Boolean:
                value = bool(value)
            elif vtype in (ua.VariantType.Float, ua.VariantType.Double):
                value = float(value)
            elif vtype is not None:
                value = int(value)
            nodes.append(self.nodes[name])
            dvs.append(ua.DataValue(ua.Variant(value, vtype)))
        if nodes:
            await self.client.write_values(nodes, dvs)

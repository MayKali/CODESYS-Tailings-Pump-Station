"""Diagnostic: print the OPC UA address space of the PLC (first 7 levels)."""
import asyncio
import sys

from asyncua import Client

URL = sys.argv[1] if len(sys.argv) > 1 else "opc.tcp://localhost:4840"


async def walk(node, depth, max_depth=7):
    if depth > max_depth:
        return
    for child in await node.get_children():
        bn = await child.read_browse_name()
        if bn.Name == "Server":
            continue
        nc = await child.read_node_class()
        print("  " * depth + f"{bn.Name}  [{nc.name}]  {child.nodeid.to_string()}")
        if nc.name == "Object":
            await walk(child, depth + 1, max_depth)


async def main():
    async with Client(URL) as client:
        await walk(client.nodes.objects, 0)


asyncio.run(main())

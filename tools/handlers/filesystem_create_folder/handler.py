"""Manifest-loaded handler. Add a new tool.json + handler.py to register more tools."""

async def run(params, service):
    return await service['create_folder'](params)

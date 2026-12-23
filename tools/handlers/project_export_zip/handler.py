"""Manifest-loaded handler."""

async def run(params, service):
    return await service['export_zip'](params)

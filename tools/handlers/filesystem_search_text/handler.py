"""Manifest-loaded handler."""

async def run(params, service):
    return await service['search_text'](params)

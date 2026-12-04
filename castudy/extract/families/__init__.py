"""Family extractors. Each lane owns one module (see `registry.LANE_MODULES`) defining:

    NAME: str                 extractor name stored on the document
    VERSION: str              bump it whenever output can change; re-extracts that family
    EXTRACTORS: dict[str, Callable[[ExtractionUnit, UnitPages], ExtractionResult]]

The registry imports modules by name, so lanes never edit a shared file.
"""

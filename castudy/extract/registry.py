"""Family → extractor (contract 3). Extractors are pure `(unit, pages) -> ExtractionResult`.

`pages` maps a slot to that document's pages: "primary", "answer", "qp",
"corrigendum:<i>" and "related:<i>" (index into the unit's tuples).
"""

import importlib
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from castudy.extract.families import builtin
from castudy.extract.models import ExtractionResult, ExtractionUnit
from castudy.extract.pages import PageText

UnitPages = Mapping[str, Sequence[PageText]]
ExtractFn = Callable[[ExtractionUnit, UnitPages], ExtractionResult]

# Lane modules by family (several families may share one module).
LANE_MODULES = {
    "mtp": "mtp",
    "qp_sa": "qp_sa",
    "rtp": "rtp",
    "booklet": "booklet",
    "ibs": "booklet",
    "model_test_paper": "booklet",
    "study_material": "study_material",
}


@dataclass(frozen=True)
class Extractor:
    name: str
    version: str
    extract: ExtractFn


def get_extractor(family: str) -> Extractor:
    if family in builtin.EXTRACTORS:
        name, builtin_fn = builtin.EXTRACTORS[family]
        return Extractor(name, builtin.VERSION, builtin_fn)
    module_name = LANE_MODULES[family]
    try:
        module = importlib.import_module(f"castudy.extract.families.{module_name}")
    except ModuleNotFoundError as exc:
        if exc.name != f"castudy.extract.families.{module_name}":
            raise
        return Extractor(f"missing:{module_name}", "0", builtin.missing_extractor(module_name))
    fn: ExtractFn = module.EXTRACTORS[family]
    return Extractor(str(module.NAME), str(module.VERSION), fn)


def slots(unit: ExtractionUnit) -> dict[str, str]:
    """Slot name → document sha256 for every document the extractor may read."""
    found = {"primary": unit.primary.sha256}
    if unit.answer:
        found["answer"] = unit.answer.sha256
    if unit.qp:
        found["qp"] = unit.qp.sha256
    found |= {f"corrigendum:{i}": d.sha256 for i, d in enumerate(unit.corrigenda)}
    found |= {f"related:{i}": d.sha256 for i, d in enumerate(unit.related)}
    return found

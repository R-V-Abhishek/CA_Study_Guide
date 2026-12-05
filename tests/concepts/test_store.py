"""L0 store: stable concept ids, vanished concepts, signature-gated tags, manual tags kept."""

from sqlalchemy import Engine, select, text
from sqlalchemy.orm import Session

from castudy.concepts import store
from castudy.concepts.models import (
    CitationRule,
    ConceptTree,
    Tag,
    TagItem,
    TagResult,
)
from castudy.db.models import Concept, ItemConcept
from castudy.testing.concepts import fixture_trees


def _ids(session: Session) -> dict[str, int]:
    return store.concept_ids(session, "2027-05")


def test_upsert_is_idempotent_and_keeps_ids(engine: Engine) -> None:
    tree = fixture_trees()[1]
    with Session(engine) as session:
        first = store.upsert_tree(session, tree, {})
        session.commit()
        ids = _ids(session)
        again = store.upsert_tree(session, tree, {})
        session.commit()
        assert first.inserted == len(list(tree.nodes()))
        assert (again.inserted, again.updated, again.deleted) == (0, 0, [])
        assert again.unchanged == first.inserted
        assert _ids(session) == ids


def test_reorder_and_vanish(engine: Engine) -> None:
    tree = fixture_trees()[1]
    with Session(engine) as session:
        store.upsert_tree(session, tree, {})
        session.commit()
        ids = _ids(session)
        module = tree.root.children[0]
        c1, c2 = module.children
        # swap the chapters' order and drop C1's second topic
        c1_unit = c1.children[0]
        short_unit = c1_unit.model_copy(update={"children": c1_unit.children[:1]})
        new_c1 = c1.model_copy(update={"ordinal": 2, "children": (short_unit, c1.children[1])})
        new_c2 = c2.model_copy(update={"ordinal": 1})
        new_module = module.model_copy(update={"children": (new_c2, new_c1)})
        changed = ConceptTree(
            edition=tree.edition,
            paper=1,
            root=tree.root.model_copy(update={"children": (new_module,)}),
        )
        stats = store.upsert_tree(session, changed, {})
        session.commit()
        assert stats.deleted == ["P1/M1/C1/U1/T2"]
        assert stats.updated == 2
        now = _ids(session)
        assert all(now[path] == ids[path] for path in now)


def test_vanished_concept_with_a_tag_is_kept(engine: Engine) -> None:
    tree = fixture_trees()[4]
    with Session(engine) as session:
        store.upsert_tree(session, tree, {})
        session.commit()
        doc = session.execute(
            text(
                "INSERT INTO castudy.document (sha256, page_count, byte_size)"
                " VALUES (:s, 1, 1) RETURNING id"
            ),
            {"s": "b" * 64},
        ).scalar_one()
        item = session.execute(
            text(
                "INSERT INTO castudy.item (document_id, kind, number, ordinal, page_start,"
                " page_end, question_text, status) VALUES (:d, 'question', 'Q1', 1, 1, 1, 'q',"
                " 'published') RETURNING id"
            ),
            {"d": doc},
        ).scalar_one()
        topic = _ids(session)["P4/M1/C1/T1"]
        session.add(ItemConcept(item_id=item, concept_id=topic, method="manual", is_primary=True))
        session.commit()
        c1 = tree.root.children[0].children[0]
        bare = tree.model_copy(
            update={
                "root": tree.root.model_copy(
                    update={
                        "children": (
                            tree.root.children[0].model_copy(
                                update={
                                    "children": (
                                        c1.model_copy(update={"children": ()}),
                                        tree.root.children[0].children[1],
                                    )
                                }
                            ),
                        )
                    }
                )
            }
        )
        stats = store.upsert_tree(session, bare, {})
        session.commit()
        assert stats.kept_vanished == ["P4/M1/C1/T1"]
        assert session.get(Concept, topic) is not None
        # the kept row is out of the live tree
        from castudy.concepts.run import load_trees

        assert "P4/M1/C1/T1" not in load_trees(session)[4].by_path()


def _item(engine: Engine) -> TagItem:
    with engine.begin() as connection:
        doc = connection.execute(
            text(
                "INSERT INTO castudy.document (sha256, page_count, byte_size)"
                " VALUES (:s, 1, 1) RETURNING id"
            ),
            {"s": "c" * 64},
        ).scalar_one()
        item_id = connection.execute(
            text(
                "INSERT INTO castudy.item (document_id, kind, number, ordinal, page_start,"
                " page_end, question_text, status) VALUES (:d, 'question', 'Q1', 1, 1, 1,"
                " 'leases', 'published') RETURNING id"
            ),
            {"d": doc},
        ).scalar_one()
    return TagItem(
        item_id=item_id, document_sha256="c" * 64, number="Q1", parent_item_id=None, paper=1,
        category="rtp", kind="question", attempt="2026-05", edition=None, part=None, meta={},
        question_text="leases", answer_text="",
    )  # fmt: skip


def test_tags_are_signature_gated_and_manual_tags_survive(engine: Engine) -> None:
    with Session(engine) as session:
        store.upsert_tree(session, fixture_trees()[1], {})
        session.commit()
        item = _item(engine)
        lexical = TagResult(
            item.item_id, (Tag(path="P1/M1/C2", method="lexical", score=3.0, primary=True),)
        )
        first = store.save_tags(session, "2027-05", [item], [lexical], {item.item_id: "s1"}, "1")
        session.commit()
        again = store.save_tags(session, "2027-05", [item], [lexical], {item.item_id: "s1"}, "1")
        assert (first.changed, again.changed, again.unchanged) == (1, 0, 1)

        # a manual pick on another concept (B4 demotes the automatic primary when it does this);
        # later runs keep the automatic tag but never make it primary again
        session.execute(
            text("UPDATE castudy.item_concept SET is_primary = false WHERE item_id = :i"),
            {"i": item.item_id},
        )
        session.add(
            ItemConcept(
                item_id=item.item_id,
                concept_id=_ids(session)["P1/M1/C1"],
                method="manual",
                is_primary=True,
            )
        )
        session.commit()
        store.save_tags(session, "2027-05", [item], [lexical], {item.item_id: "s2"}, "1")
        session.commit()
        rows = {
            (r.method, r.is_primary)
            for r in session.scalars(select(ItemConcept).where(ItemConcept.item_id == item.item_id))
        }
        assert rows == {("manual", True), ("lexical", False)}

        leftover = TagResult(item.item_id, leftover="no accepted tag: margin 0.03")
        store.save_tags(session, "2027-05", [item], [leftover], {item.item_id: "s3"}, "1")
        session.commit()
        status = session.execute(
            text("SELECT tag_status FROM castudy.item WHERE id = :i"), {"i": item.item_id}
        ).scalar_one()
        assert status == "tagged"  # the manual tag still tags it


def test_rules_round_trip(engine: Engine) -> None:
    with Session(engine) as session:
        store.upsert_tree(session, fixture_trees()[1], {})
        rules = [
            CitationRule(key="INDAS:116", kind="defining", paper=1, path="P1/M1/C2"),
            CitationRule(
                key="INDAS:115",
                kind="ambiguous",
                paper=1,
                path=None,
                candidates=("P1/M1/C2",),
                mentions=1,
            ),
        ]
        assert store.save_rules(session, "2027-05", rules).inserted == 2
        session.commit()
        assert store.save_rules(session, "2027-05", rules).unchanged == 2
        from castudy.concepts.run import load_rules

        assert load_rules(session) == sorted(rules, key=lambda r: r.key)

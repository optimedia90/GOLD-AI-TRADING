from app.research_knowledge import KNOWLEDGE_VERSION, list_research_knowledge


def test_research_knowledge_catalogue_is_xauusd_scoped_and_versioned():
    report = list_research_knowledge()

    assert report["status"] == "ok"
    assert report["market_scope"] == ["XAUUSD"]
    assert report["knowledge_version"] == KNOWLEDGE_VERSION
    assert report["concept_count"] >= 5
    assert report["policy"]["broker_execution"] == {
        "enabled": False, "orders_enabled": False, "mode": "research_only"
    }


def test_research_concepts_have_testable_rules_and_source_attribution():
    concepts = list_research_knowledge()["concepts"]

    assert len({item["id"] for item in concepts}) == len(concepts)
    for concept in concepts:
        assert concept["hypothesis"]
        assert concept["candidate_rules"]
        assert concept["required_features"]
        assert concept["source_references"]
        assert concept["testing_status"] in {
            "hypothesis_only",
            "research_component",
            "existing_engine_requires_extended_validation",
        }


def test_research_knowledge_returns_defensive_copy():
    first = list_research_knowledge()
    first["concepts"][0]["name"] = "mutated"
    second = list_research_knowledge()

    assert second["concepts"][0]["name"] != "mutated"

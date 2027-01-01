import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.state import app_state
from backend.app.chatbot.case_context_provider import unified_context_provider
from backend.app.chatbot.context_builder import ContextBuilder
from backend.app.chatbot.local_extractive_client import local_investigator
from backend.app.chatbot.chatbot_service import chatbot_service
from backend.app.config import chatbot_config


@pytest.fixture(scope="module", autouse=True)
def init_state():
    if not app_state.cases:
        app_state.initialize()


def test_context_provider_synthetic_case():
    ctx = unified_context_provider.get_case_context("DETAIL-CASE-001")
    assert ctx is not None
    assert ctx.case_id == "DETAIL-CASE-001"
    assert ctx.is_synthetic_demo is True
    assert ctx.crime_type == "Murder"
    assert len(ctx.victims) >= 1
    assert any("Arjun" in v["name"] for v in ctx.victims)
    assert len(ctx.suspects) >= 1
    assert any("Nitin" in s["name"] for s in ctx.suspects)
    assert len(ctx.weapons) >= 1
    assert len(ctx.timeline) >= 1
    assert len(ctx.evidence) >= 1


def test_context_provider_real_case():
    ctx = unified_context_provider.get_case_context("IND-CASE-00001")
    assert ctx is not None
    assert ctx.case_id == "IND-CASE-00001"
    assert ctx.is_synthetic_demo is False
    assert ctx.crime_type is not None
    assert ctx.city is not None
    assert len(ctx.locations) >= 1
    assert len(ctx.victims) >= 1


def test_context_builder_output():
    ctx = unified_context_provider.get_case_context("DETAIL-CASE-001")
    text = ContextBuilder.build_structured_context(ctx)
    assert "[CASE INFORMATION]" in text
    assert "[PEOPLE & ROLES]" in text
    assert "[LOCATIONS]" in text
    assert "[WEAPONS]" in text
    assert "[EVENTS & CHRONOLOGICAL TIMELINE]" in text
    assert "[FORENSIC EVIDENCE]" in text


def test_local_investigator_basic_questions():
    ctx = unified_context_provider.get_case_context("DETAIL-CASE-001")

    # Victim query
    v_ans = local_investigator.answer_question(ctx, "Who is the victim?")
    assert "Arjun Prakash More" in v_ans
    assert "Sources:" in v_ans

    # Suspect query
    s_ans = local_investigator.answer_question(ctx, "Who is the suspect?")
    assert "Nitin Rajendra Pawar" in s_ans
    assert "Sources:" in s_ans

    # Weapon query
    w_ans = local_investigator.answer_question(ctx, "What weapon was involved?")
    assert "knife" in w_ans.lower()

    # Evidence query
    e_ans = local_investigator.answer_question(ctx, "What evidence is available?")
    assert "evidence" in e_ans.lower() or "knife" in e_ans.lower() or "blood" in e_ans.lower()

    # Timeline query
    t_ans = local_investigator.answer_question(ctx, "Give me the complete timeline.")
    assert "chronological" in t_ans.lower() or "timeline" in t_ans.lower()
    assert "EVT-" in t_ans


def test_local_investigator_negative_conviction_grounding():
    """Ensure the assistant NEVER hallucinates conviction when only suspect is documented."""
    ctx = unified_context_provider.get_case_context("DETAIL-CASE-001")
    ans = local_investigator.answer_question(ctx, "Was Nitin convicted?")
    assert "suspect" in ans.lower()
    assert "does not contain information confirming a conviction" in ans.lower()
    assert "yes" not in ans.lower()[:15]


def test_local_investigator_motive_grounding():
    """Ensure assistant does not fabricate motive."""
    ctx = unified_context_provider.get_case_context("DETAIL-CASE-001")
    ans = local_investigator.answer_question(ctx, "What was the murderer's motive?")
    assert "not specified in the provided case data" in ans.lower()


def test_local_investigator_suspect_connection():
    ctx = unified_context_provider.get_case_context("DETAIL-CASE-001")
    ans = local_investigator.answer_question(ctx, "Why is Nitin connected to the case?")
    assert "suspect" in ans.lower()
    assert "Nitin Rajendra Pawar" in ans
    assert "Sources:" in ans


def test_local_investigator_cross_case_relationships():
    ctx = unified_context_provider.get_case_context("DETAIL-CASE-001")
    ans = local_investigator.answer_question(ctx, "Why is this case connected to other cases?")
    assert "relationship" in ans.lower() or "similar" in ans.lower() or "case" in ans.lower()


def test_chatbot_service_session_memory():
    import asyncio
    session_id = "test-session-abc"
    # First question
    r1 = asyncio.run(chatbot_service.ask_question(
        case_id="DETAIL-CASE-001",
        question="Who is the suspect?",
        session_id=session_id,
    ))
    assert "Nitin" in r1.answer
    assert r1.case_id == "DETAIL-CASE-001"

    # Follow-up question relying on "him"
    r2 = asyncio.run(chatbot_service.ask_question(
        case_id="DETAIL-CASE-001",
        question="What evidence connects him to the crime?",
        session_id=session_id,
    ))
    assert len(r2.answer) > 0
    assert r2.case_id == "DETAIL-CASE-001"


def test_chatbot_service_memory_isolation_between_cases():
    import asyncio
    session_id = "test-session-isolation"
    # Question on Case 1
    asyncio.run(chatbot_service.ask_question(
        case_id="DETAIL-CASE-001",
        question="Who is the suspect?",
        session_id=session_id,
    ))
    # Question on Case 2
    r_case2 = asyncio.run(chatbot_service.ask_question(
        case_id="DETAIL-CASE-002",
        question="Who is the victim?",
        session_id=session_id,
    ))
    # Check that Case 2 did not inherit Arjun More from Case 1
    assert "Arjun Prakash More" not in r_case2.answer



def test_api_chatbot_endpoints():
    client = TestClient(app)

    # 1. Ask question endpoint
    res = client.post("/api/chatbot/ask", json={
        "case_id": "DETAIL-CASE-001",
        "question": "Who is the suspect?",
    })
    assert res.status_code == 200
    data = res.json()
    assert "answer" in data
    assert "Nitin" in data["answer"]
    assert data["case_id"] == "DETAIL-CASE-001"
    assert "source_label" in data

    # 2. Suggested questions endpoint
    res_sug = client.get("/api/chatbot/suggested-questions/DETAIL-CASE-001")
    assert res_sug.status_code == 200
    questions = res_sug.json()
    assert isinstance(questions, list)
    assert len(questions) >= 3

    # 3. Config status endpoint
    res_cfg = client.get("/api/chatbot/config")
    assert res_cfg.status_code == 200
    cfg = res_cfg.json()
    assert "ollama_enabled" in cfg
    assert "ollama_available" in cfg
    assert "active_model_indicator" in cfg

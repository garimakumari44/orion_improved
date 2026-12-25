from app.services.research_service import ResearchService


def test_serializer_propagates_statement_status_to_financial_report_section():
    canonical_status = {
        "income_statement": {
            "present": True,
            "valid": True,
            "row_count": 4,
        },
        "balance_sheet": {
            "present": False,
            "valid": False,
            "row_count": None,
        },
    }
    content_agent_status = {
        "income_statement": {"present": True, "valid": True, "row_count": 2}
    }
    metadata_agent_status = {
        "balance_sheet": {"present": True, "valid": True, "row_count": 3}
    }

    service = object.__new__(ResearchService)
    result = service._serialize_execution_result(
        {
            "task_results": {
                "financial-agent": {
                    "output": {
                        "financial_data": {
                            "statement_status": canonical_status,
                            "revenue": 125,
                        },
                        "report": {
                            "sections": [
                                {
                                    "id": "financial-analysis",
                                    "title": "Financial Analysis",
                                    "content": {"analysis": "Agent analysis"},
                                    "metadata": {"source": "agent"},
                                },
                                {
                                    "id": "financial-analysis",
                                    "title": "Financial Analysis",
                                    "content": {
                                        "analysis": "Existing status in content",
                                        "statement_status": content_agent_status,
                                    },
                                },
                                {
                                    "id": "financial-analysis",
                                    "title": "Financial Analysis",
                                    "content": {"analysis": "Existing status in metadata"},
                                    "metadata": {
                                        "statement_status": metadata_agent_status,
                                    },
                                },
                                {
                                    "id": "company-profile",
                                    "title": "Company Profile",
                                    "content": {"name": "Example Corp"},
                                    "metadata": {"source": "profile-agent"},
                                },
                            ]
                        },
                    }
                }
            }
        }
    )

    sections = result["report"]["sections"]
    missing_status, content_status, metadata_status, unrelated = sections

    assert missing_status["content"]["analysis"] == "Agent analysis"
    assert missing_status["content"]["statement_status"] == canonical_status
    assert missing_status["metadata"]["source"] == "agent"
    assert missing_status["metadata"]["statement_status"] == canonical_status

    assert content_status["content"]["statement_status"] == content_agent_status
    assert content_status["metadata"]["statement_status"] == content_agent_status

    assert metadata_status["metadata"]["statement_status"] == metadata_agent_status
    assert metadata_status["content"]["statement_status"] == metadata_agent_status

    assert unrelated == {
        "id": "company-profile",
        "title": "Company Profile",
        "content": {"name": "Example Corp"},
        "metadata": {"source": "profile-agent"},
        "status": "complete",
    }

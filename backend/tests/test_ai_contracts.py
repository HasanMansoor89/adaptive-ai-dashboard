import pytest
from pydantic import ValidationError

from app.infra.ai import (
    ChartProposal,
    DatasetSchemaInput,
    DeterministicAIAdapter,
    DomainProposalOutput,
    FieldProposal,
    MetricProposal,
    SummaryProposal,
)


def test_deterministic_ai_adapter_infers_software_pm_and_passes_contract() -> None:
    adapter = DeterministicAIAdapter()
    schema = DatasetSchemaInput(
        columns=["Sprint", "Story", "Status", "Points", "Due_Date"],
        inferred_types={
            "Sprint": "string",
            "Story": "string",
            "Status": "status",
            "Points": "number",
            "Due_Date": "date",
        },
        sample_count=25,
    )
    proposal = adapter.propose_domain_and_dashboard(schema)
    assert proposal.domain == "software_pm"
    assert len(proposal.metrics) >= 1
    assert len(proposal.charts) >= 1


def test_ai_output_contract_rejects_invalid_fields_and_incompatible_charts() -> None:
    fields = [
        FieldProposal(
            source_field="Status",
            canonical_field="status",
            data_type="status",
            confidence=0.9,
            rationale="Status column",
        )
    ]

    # Rejects metric referencing unknown field
    with pytest.raises(ValidationError):
        DomainProposalOutput(
            domain="generic",
            confidence=0.5,
            fields=fields,
            metrics=[
                MetricProposal(
                    name="Bad Metric",
                    source_fields=["MissingCol"],
                    aggregation="sum",
                    formula_op="sum",
                    definition="Invalid",
                )
            ],
            charts=[],
            summary=SummaryProposal(text="Test"),
        )

    # Rejects line chart with unordered categorical dimension
    with pytest.raises(ValidationError):
        DomainProposalOutput(
            domain="generic",
            confidence=0.5,
            fields=fields,
            metrics=[],
            charts=[
                ChartProposal(
                    chart_type="line",
                    title="Invalid Trend",
                    dimension="Status",
                    aggregation="count",
                    rationale="Invalid",
                )
            ],
            summary=SummaryProposal(text="Test"),
        )

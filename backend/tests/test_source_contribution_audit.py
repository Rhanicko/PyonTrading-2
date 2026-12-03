def test_old_records_cannot_be_backfilled_with_current_source_coverage():
    from app.services.intelligence_lab import summarize_source_use

    result = summarize_source_use(
        [{"response": {"published_macro": {"source": "BLS_PUBLIC_API_V1"}}}]
    )
    assert result["state"] == "NO_RECORDED_SOURCE_LEDGER"
    assert result["source_rows"] == []
    assert result["incremental_prediction_skill"] is None


def test_source_availability_audit_does_not_masquerade_as_ablation_or_accuracy():
    from app.services.intelligence_lab import summarize_source_use

    ledger = {
        "version": "source-consumer-ledger-v1",
        "items": [
            {
                "source": "NYFED_SOFR",
                "state": "READY",
                "upstream_origin": "NYFED",
                "policy_effect": "NONE_ADVISORY_ONLY",
            }
        ],
    }
    result = summarize_source_use(
        [
            {"response": {"published_macro": {"evidence_ledger": ledger}}},
            {
                "response": {
                    "published_macro": {
                        "evidence_ledger": {
                            **ledger,
                            "items": [{**ledger["items"][0], "state": "DELAYED"}],
                        }
                    }
                }
            },
        ]
    )
    assert result["state"] == "AVAILABILITY_ONLY_NOT_ABLATION"
    assert result["source_rows"][0]["recorded_decisions"] == 2
    assert result["source_rows"][0]["ready_decisions"] == 1
    assert result["incremental_prediction_skill"] is None
    assert result["probability"] is None

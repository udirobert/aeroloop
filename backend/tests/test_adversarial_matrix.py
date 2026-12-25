from aeroloop_subnet.adversarial_matrix import evaluate_adversarial_cases


def test_adversarial_matrix_shows_core_incentive_outcomes():
    matrix = evaluate_adversarial_cases()
    rows = {row["case"]: row for row in matrix["matrix"]}

    assert rows["exact_copycat"]["subject_weight"] == 0.0
    assert rows["exact_copycat"]["duplicate_penalty"] is True
    assert rows["near_copycat"]["subject_weight"] == 0.0
    assert rows["near_copycat"]["duplicate_penalty"] is True
    assert rows["incumbent_repeat"]["subject_quality_credit"] == 0.0
    assert rows["incumbent_repeat"]["subject_weight"] == 0.0
    assert rows["poor_holdout"]["subject_quality_credit"] == 0.0
    assert rows["poor_holdout"]["subject_weight"] == 0.0
    assert rows["malformed_commitment"]["subject_status"] == "invalid"
    assert rows["malformed_commitment"]["subject_weight"] == 0.0
    assert rows["transport_failure"]["subject_status"] == "transport_error"
    assert rows["transport_failure"]["subject_weight"] == 0.0
    assert rows["slow_valid_response"]["subject_weight"] > 0.0
    assert rows["slow_valid_response"]["latency_factor"] < 1.0
    assert matrix["fixture"]["synthetic"] is True

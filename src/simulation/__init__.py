"""Quiet Hours simulation and statistical evaluation package."""
from src.simulation.generator import (
    CLAIM_FIELDS,
    POISONED_TICKET_TEXT,
    SimParams,
    SyntheticCustomerBundle,
    build_deterministic_demo_fixture,
    compute_conversion_probability,
    default_sample_brand_kit,
    generate_claim_truth,
    generate_synthetic_population,
    parse_customer_csv,
)
from src.simulation.metrics import (
    build_sensitivity_report,
    compute_seed_metrics,
    evaluate_rule_demotion_ci,
    linear_percentile,
    percentile_bootstrap_ci,
    safe_rate,
    stratified_tenure_analysis,
)

__all__ = [
    "CLAIM_FIELDS",
    "POISONED_TICKET_TEXT",
    "SimParams",
    "SyntheticCustomerBundle",
    "build_deterministic_demo_fixture",
    "build_sensitivity_report",
    "compute_conversion_probability",
    "compute_seed_metrics",
    "default_sample_brand_kit",
    "evaluate_rule_demotion_ci",
    "generate_claim_truth",
    "generate_synthetic_population",
    "linear_percentile",
    "percentile_bootstrap_ci",
    "parse_customer_csv",
    "safe_rate",
    "stratified_tenure_analysis",
]

"""Pipeline orchestrator.

Coordinates Agents 1-7 in order and returns a complete result bundle.
Deterministic: every number originates from thresholds.yaml plus the raw data.
"""

from __future__ import annotations

from agents.chemical_relationship_agent import ChemicalRelationshipAgent
from agents.data_validation_agent import DataValidationAgent
from agents.range_classification_agent import RangeClassificationAgent
from agents.replicate_quality_agent import ReplicateQualityAgent
from agents.reporting_agent import ReportingAgent
from agents.statistical_analysis_agent import StatisticalAnalysisAgent
from agents.verification_agent import VerificationAgent


def run_pipeline(df_raw, thresholds, config, run_label="run",
                 original_df=None, input_file=None):
    validation = DataValidationAgent(thresholds, config).run(df_raw)
    canonical_df = validation["canonical_df"]
    structure = validation["structure"]

    replicate_qc = ReplicateQualityAgent(thresholds, config).run(
        canonical_df, validation["cells"])

    classification_agent = RangeClassificationAgent(thresholds, config)
    relationship_agent = ChemicalRelationshipAgent(thresholds, config)
    classifications_by_sample = {}
    findings_by_sample = {}
    for sample_id, param_map in replicate_qc["per_sample_param"].items():
        cls_map = {}
        for param, rec in param_map.items():
            cls_map[param] = classification_agent.classify(
                param, rec["validated_mean"])
        classifications_by_sample[sample_id] = cls_map
        findings_by_sample[sample_id] = relationship_agent.run_for_sample(cls_map)

    verification_agent = VerificationAgent(thresholds, config)
    verification = verification_agent.run(
        validation, replicate_qc, classifications_by_sample, findings_by_sample)
    verification = verification_agent.apply_replicate_drivers(
        verification, replicate_qc)

    stats_agent = StatisticalAnalysisAgent(thresholds, config)
    statistics = stats_agent.run(replicate_qc["validated_means_df"])

    return {
        "run_label": run_label,
        "input_file": str(input_file) if input_file is not None else None,
        "structure": structure,
        "renames": validation["renames"],
        "missing_param_columns": validation["missing_param_columns"],
        "issues": validation["issues"],
        "unit_report": validation["unit_report"],
        "cells": validation["cells"],
        "original_df": original_df if original_df is not None else df_raw,
        "raw_df": canonical_df,
        "replicate_qc": replicate_qc,
        "classifications": classifications_by_sample,
        "findings": findings_by_sample,
        "statistics": statistics,
        "verification": verification,
    }


def write_reports(result, thresholds, config, output_dir=None, input_path=None):
    from analysis.config_loader import resolve_output_dir

    out_dir = resolve_output_dir(config) if output_dir is None else output_dir
    reporter = ReportingAgent(thresholds, config)
    paths = reporter.write_all(result, out_dir, input_path=input_path)
    return paths

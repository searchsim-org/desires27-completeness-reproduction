"""Uncertainty from every observed second-family disagreement, on the complete bank."""
import os
import robustness,analyze


def main():
    assert os.environ.get('SLURM_JOB_ID')
    robustness.OUT=analyze.OUT/'single-case-census-v1';robustness.main()


if __name__=='__main__':main()

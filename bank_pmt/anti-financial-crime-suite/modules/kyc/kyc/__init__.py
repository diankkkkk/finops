"""KYC module — conversational CDD/onboarding, reshaped to the AFC Suite architecture.

Pure decision core (contracts, domain, decision) is Spark-free and unit-tested; the feature/persist/
orchestration layers and the conversational agent + intake app sit on top. Integrates only through
governed tables (writes the 8 kyc-owned tables + onboarding rows in screening_checks) and reads the
Risk Engine's classification to calibrate CDD depth — never computes risk itself.
"""

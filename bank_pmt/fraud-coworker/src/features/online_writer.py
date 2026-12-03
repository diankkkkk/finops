"""Online store write interface (FR-10). The batch seed implements it now; F4 (RTM features
from Confluent Kafka) implements it once the Confluent bootstrap URL and API key exist.
Batch-seeded rows are always labeled feature_source = 'batch_seed', never real-time.
"""
import io

CARD_TABLE, ACCOUNT_TABLE, ROUTING_TABLE = "features.card_features", "features.vendor_signals", "routing.segment_routing_active"


class OnlineFeatureWriter:
    feature_source = None

    def write_card_features(self, conn, df):
        raise NotImplementedError

    def write_vendor_signals(self, conn, df):
        raise NotImplementedError


def _copy(conn, table, df):
    """Replace the table's rows with df (columns in df order) in the caller's transaction."""
    buf = io.StringIO()
    df.to_csv(buf, index=False, header=False, na_rep="\\N")
    buf.seek(0)
    with conn.cursor() as cur:
        cur.execute(f"TRUNCATE {table}")
        with cur.copy(f"COPY {table} ({', '.join(df.columns)}) FROM STDIN WITH (FORMAT csv, NULL '\\N')") as cp:
            while chunk := buf.read(1 << 20):
                cp.write(chunk)


class BatchSeedWriter(OnlineFeatureWriter):
    feature_source = "batch_seed"

    def write_card_features(self, conn, df):
        assert (df["feature_source"] == self.feature_source).all(), "batch seed rows must be labeled batch_seed"
        _copy(conn, CARD_TABLE, df)

    def write_vendor_signals(self, conn, df):
        _copy(conn, ACCOUNT_TABLE, df)

    def write_routing(self, conn, df):
        _copy(conn, ROUTING_TABLE, df)


class RtmWriter(OnlineFeatureWriter):
    feature_source = "rtm"

    def __init__(self, *args, **kwargs):
        raise NotImplementedError(
            "F4 RTM features need the Confluent bootstrap URL and API key (PRD Non-Goals, Q5); "
            "not built at gate 1. Online features are batch_seed only.")

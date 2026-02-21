# Fabric Notebook: Load Network Ops CSVs into Delta Tables
# Run this notebook in the DataAgentFoundry-Demo workspace attached to NetBridge_NetworkOps lakehouse

from pyspark.sql import SparkSession
from pyspark.sql.types import *
from pyspark.sql.functions import to_timestamp, to_date, col

spark = SparkSession.builder.getOrCreate()

base_path = "Files/raw"

# --- regions ---
print("Loading regions...")
df_regions = spark.read.option("header", True).option("inferSchema", True).csv(f"{base_path}/regions.csv")
df_regions.write.mode("overwrite").format("delta").saveAsTable("regions")
print(f"  regions: {df_regions.count()} rows")

# --- incidents ---
print("Loading incidents...")
df_incidents = spark.read.option("header", True).option("inferSchema", True).csv(f"{base_path}/incidents.csv")
# Parse timestamps
df_incidents = df_incidents \
    .withColumn("created_at", to_timestamp("created_at")) \
    .withColumn("resolved_at", to_timestamp("resolved_at")) \
    .withColumn("mttr_hours", col("mttr_hours").cast("double"))
df_incidents.write.mode("overwrite").format("delta").saveAsTable("incidents")
print(f"  incidents: {df_incidents.count()} rows")

# --- outages ---
print("Loading outages...")
df_outages = spark.read.option("header", True).option("inferSchema", True).csv(f"{base_path}/outages.csv")
df_outages = df_outages \
    .withColumn("start_time", to_timestamp("start_time")) \
    .withColumn("end_time", to_timestamp("end_time")) \
    .withColumn("duration_hours", col("duration_hours").cast("double"))
df_outages.write.mode("overwrite").format("delta").saveAsTable("outages")
print(f"  outages: {df_outages.count()} rows")

# --- circuit_telemetry ---
print("Loading circuit_telemetry...")
df_telemetry = spark.read.option("header", True).option("inferSchema", True).csv(f"{base_path}/circuit_telemetry.csv")
df_telemetry = df_telemetry \
    .withColumn("snapshot_date", to_date("snapshot_date")) \
    .withColumn("latency_ms", col("latency_ms").cast("double")) \
    .withColumn("packet_loss_pct", col("packet_loss_pct").cast("double")) \
    .withColumn("jitter_ms", col("jitter_ms").cast("double")) \
    .withColumn("availability_pct", col("availability_pct").cast("double"))
df_telemetry.write.mode("overwrite").format("delta").saveAsTable("circuit_telemetry")
print(f"  circuit_telemetry: {df_telemetry.count()} rows")

# --- change_requests ---
print("Loading change_requests...")
df_changes = spark.read.option("header", True).option("inferSchema", True).csv(f"{base_path}/change_requests.csv")
df_changes = df_changes \
    .withColumn("scheduled_date", to_date("scheduled_date")) \
    .withColumn("completed_date", to_date("completed_date"))
df_changes.write.mode("overwrite").format("delta").saveAsTable("change_requests")
print(f"  change_requests: {df_changes.count()} rows")

print("\nAll network ops tables loaded successfully!")

#!/usr/bin/env python3
"""
Sample PySpark Application for Testing MCP Tools

This application performs various Spark operations to generate rich job/stage data
that can be viewed through the MCP History Server proxy.
"""

# Setup Spark environment first
import os
import sys
from pathlib import Path

# Configure Spark environment
# Update this path to match your Spark installation
SPARK_HOME = "/path/to/spark-3.3.1-bin-hadoop3-scala2.13"
os.environ['SPARK_HOME'] = SPARK_HOME
pyspark_path = Path(SPARK_HOME) / "python"
py4j_path = pyspark_path / "lib" / "py4j-0.10.9.5-src.zip"
pyspark_zip = pyspark_path / "lib" / "pyspark.zip"

# Set PYTHONPATH
os.environ['PYTHONPATH'] = f"{pyspark_path}:{py4j_path}:{pyspark_zip}"

# Add to sys.path
sys.path.insert(0, str(pyspark_path))
sys.path.insert(0, str(py4j_path))
sys.path.insert(0, str(pyspark_zip))

# Add Spark bin to PATH
current_path = os.environ.get('PATH', '')
spark_bin = str(Path(SPARK_HOME) / "bin")
if spark_bin not in current_path:
    os.environ['PATH'] = f"{spark_bin}:{current_path}"

# Now import PySpark
from pyspark.sql import SparkSession
from pyspark.sql.functions import col, sum as spark_sum, avg, count, max as spark_max, abs as spark_abs
from pyspark.sql.types import StructType, StructField, StringType, IntegerType, DoubleType
import time
import random


def create_spark_session():
    """Create Spark session with History Server logging enabled."""
    
    # Create necessary directories
    log_dir = "/tmp/spark-events"
    os.makedirs(log_dir, exist_ok=True)
    
    spark = SparkSession.builder \
        .appName("MCP-Test-Sample-Application") \
        .config("spark.eventLog.enabled", "true") \
        .config("spark.eventLog.dir", log_dir) \
        .config("spark.history.fs.logDirectory", log_dir) \
        .config("spark.sql.adaptive.enabled", "true") \
        .config("spark.sql.adaptive.coalescePartitions.enabled", "true") \
        .config("spark.serializer", "org.apache.spark.serializer.KryoSerializer") \
        .getOrCreate()
    
    spark.sparkContext.setLogLevel("INFO")
    return spark


def generate_sample_data(spark, num_records=10000):
    """Generate sample data for processing."""
    print(f"🔧 Generating {num_records} sample records...")
    
    # Generate random data
    data = []
    categories = ["Electronics", "Clothing", "Books", "Home", "Sports", "Toys"]
    regions = ["North", "South", "East", "West", "Central"]
    
    for i in range(num_records):
        data.append({
            "id": i + 1,
            "product_name": f"Product_{i + 1}",
            "category": random.choice(categories),
            "region": random.choice(regions),
            "price": round(random.uniform(10.0, 500.0), 2),
            "quantity": random.randint(1, 100),
            "rating": round(random.uniform(1.0, 5.0), 1)
        })
    
    schema = StructType([
        StructField("id", IntegerType(), True),
        StructField("product_name", StringType(), True),
        StructField("category", StringType(), True),
        StructField("region", StringType(), True),
        StructField("price", DoubleType(), True),
        StructField("quantity", IntegerType(), True),
        StructField("rating", DoubleType(), True)
    ])
    
    df = spark.createDataFrame(data, schema)
    
    # Cache the DataFrame to create more interesting stages
    df.cache()
    print(f"✅ Generated DataFrame with {df.count()} records")
    
    return df


def job_1_basic_analytics(df):
    """Job 1: Basic analytics and aggregations."""
    print("\n📊 Job 1: Running basic analytics...")
    
    # Count by category
    category_counts = df.groupBy("category").count().orderBy(col("count").desc())
    print("Top categories by count:")
    category_counts.show()
    
    # Average price by region
    region_avg_price = df.groupBy("region").agg(avg("price").alias("avg_price")).orderBy("avg_price")
    print("Average price by region:")
    region_avg_price.show()
    
    # Total revenue by category
    df_with_revenue = df.withColumn("revenue", col("price") * col("quantity"))
    category_revenue = df_with_revenue.groupBy("category").agg(
        spark_sum("revenue").alias("total_revenue")
    ).orderBy(col("total_revenue").desc())
    
    print("Total revenue by category:")
    category_revenue.show()
    
    return df_with_revenue


def job_2_complex_transformations(df):
    """Job 2: Complex transformations and joins."""
    print("\n🔄 Job 2: Running complex transformations...")
    
    # Create a summary table
    summary_df = df.groupBy("category", "region").agg(
        count("*").alias("product_count"),
        avg("price").alias("avg_price"),
        spark_sum(col("price") * col("quantity")).alias("total_revenue"),
        spark_max("rating").alias("max_rating")
    )
    
    # Self-join to find categories with similar performance
    summary_df_alias = summary_df.alias("s1")
    summary_df_alias2 = summary_df.alias("s2")
    
    similar_performance = summary_df_alias.join(
        summary_df_alias2,
        (col("s1.category") != col("s2.category")) &
        (spark_abs(col("s1.avg_price") - col("s2.avg_price")) < 50),
        "inner"
    ).select(
        col("s1.category").alias("category1"),
        col("s2.category").alias("category2"),
        col("s1.avg_price").alias("price1"),
        col("s2.avg_price").alias("price2")
    )
    
    print("Categories with similar pricing:")
    similar_performance.show()
    
    return summary_df


def job_3_window_functions(df):
    """Job 3: Window functions and ranking."""
    print("\n🪟 Job 3: Running window functions and ranking...")
    
    from pyspark.sql.window import Window
    from pyspark.sql.functions import row_number, rank, dense_rank, lag
    
    # Window by category ordered by revenue
    window_spec = Window.partitionBy("category").orderBy(col("revenue").desc())
    
    ranked_products = df.withColumn("rank", row_number().over(window_spec)) \
                       .withColumn("dense_rank", dense_rank().over(window_spec)) \
                       .withColumn("prev_revenue", lag("revenue").over(window_spec))
    
    # Get top 3 products per category
    top_products = ranked_products.filter(col("rank") <= 3)
    
    print("Top 3 products per category by revenue:")
    top_products.select("category", "product_name", "revenue", "rank").show(20)
    
    return top_products


def job_4_aggregations_and_filtering(df):
    """Job 4: Heavy aggregations and filtering."""
    print("\n🎯 Job 4: Running heavy aggregations and filtering...")
    
    # Multi-level aggregations
    detailed_stats = df.groupBy("category", "region").agg(
        count("*").alias("count"),
        avg("price").alias("avg_price"),
        avg("rating").alias("avg_rating"),
        spark_sum("revenue").alias("total_revenue")
    )
    
    # Filter for high-performing segments
    high_performers = detailed_stats.filter(
        (col("avg_rating") > 3.5) & 
        (col("total_revenue") > 50000)
    )
    
    print("High-performing category-region combinations:")
    high_performers.show()
    
    # Create multiple partitions for parallel processing
    partitioned_df = df.repartition(8, "category")
    
    # Heavy computation across partitions
    expensive_products = partitioned_df.filter(col("price") > 200) \
                                      .groupBy("category") \
                                      .agg(
                                          count("*").alias("expensive_count"),
                                          avg("price").alias("avg_expensive_price")
                                      )
    
    print("Expensive products summary:")
    expensive_products.show()
    
    return high_performers


def simulate_long_running_job(spark):
    """Simulate a long-running job with multiple stages."""
    print("\n⏳ Job 5: Simulating long-running job with multiple stages...")
    
    # Create multiple DataFrames and perform operations
    dfs = []
    for i in range(3):
        print(f"  Stage {i+1}: Processing batch {i+1}...")
        df = generate_sample_data(spark, 5000)
        
        # Add some processing delay to make stages visible
        processed_df = df.groupBy("category").agg(
            count("*").alias("count"),
            avg("price").alias("avg_price")
        )
        
        # Force computation
        processed_df.cache()
        processed_df.count()
        
        dfs.append(processed_df)
        
        # Small delay between stages
        time.sleep(2)
    
    # Union all DataFrames
    final_df = dfs[0]
    for df in dfs[1:]:
        final_df = final_df.union(df)
    
    # Final aggregation
    result = final_df.groupBy("category").agg(
        spark_sum("count").alias("total_count"),
        avg("avg_price").alias("overall_avg_price")
    )
    
    print("Final aggregated results:")
    result.show()
    
    return result


def main():
    """Main function to run all jobs."""
    print("🚀 Starting Sample PySpark Application for MCP Testing")
    print("=" * 60)
    
    # Create Spark session
    spark = create_spark_session()
    
    try:
        # Generate initial data
        df = generate_sample_data(spark, 15000)
        
        # Run multiple jobs to create interesting history data
        print("\n" + "=" * 60)
        print("🎯 RUNNING MULTIPLE SPARK JOBS")
        print("=" * 60)
        
        # Job 1: Basic analytics
        df_with_revenue = job_1_basic_analytics(df)
        
        # Job 2: Complex transformations
        summary_df = job_2_complex_transformations(df_with_revenue)
        
        # Job 3: Window functions
        top_products = job_3_window_functions(df_with_revenue)
        
        # Job 4: Heavy aggregations
        high_performers = job_4_aggregations_and_filtering(df_with_revenue)
        
        # Job 5: Long-running simulation
        final_result = simulate_long_running_job(spark)
        
        print("\n" + "=" * 60)
        print("✅ ALL JOBS COMPLETED SUCCESSFULLY")
        print("=" * 60)
        
        # Show final summary
        print(f"\n📊 Application Summary:")
        print(f"   - Application Name: {spark.sparkContext.appName}")
        print(f"   - Application ID: {spark.sparkContext.applicationId}")
        print(f"   - Event Log Directory: {spark.conf.get('spark.eventLog.dir')}")
        print(f"   - Total Jobs Executed: 5")
        print(f"   - Records Processed: ~35,000")
        
        # Keep the application context alive for a bit longer
        print(f"\n⏰ Keeping application alive for 30 seconds to ensure event logging...")
        time.sleep(30)
        
    except Exception as e:
        print(f"❌ Error occurred: {e}")
        raise
    finally:
        print(f"\n🔒 Stopping Spark session...")
        spark.stop()
        print(f"✅ Spark session stopped. Check History Server for job data!")


if __name__ == "__main__":
    main()

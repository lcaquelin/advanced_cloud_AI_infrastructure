"""The lake: Parquet files in the bucket, one folder per day. MinIO is the bucket: it speaks the S3
language, so the same code would read Amazon S3. You do not need to edit this file.

    lake/orders/date=2026-11-05/part-0.parquet     one folder per day (a partition), filled every night
    lake/customers/part-0.parquet                  small tables: copied whole every night
    lake/tickets/part-0.parquet
    lake/features/date=2026-11-07/part-0.parquet   what the pipeline computes: one row per customer
    lake/scores/date=2026-11-07/part-0.parquet

Used inside the pipeline box only: the bucket is minio:9000 on the private network, with no published
port in this product. pyarrow talks to the bucket, DuckDB runs the SQL on what pyarrow reads: nothing
to download at run time.

    python lake.py folders            the day folders of lake/orders
    python lake.py compare 2026-11-06 one day vs all days, with DuckDB
    python lake.py files 2026-11-06   the files of one day's folder, and their rows
    python lake.py wipe               empty the lake
"""
import json
import os
import sys
import time

os.environ.setdefault("AWS_EC2_METADATA_DISABLED", "true")   # no cloud to ask: the keys are below
import duckdb  # noqa: E402
import pyarrow as pa  # noqa: E402
import pyarrow.compute as pc  # noqa: E402
import pyarrow.dataset as ds  # noqa: E402
import pyarrow.fs as pafs  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402

BUCKET = "lake"
# Inside the box: S3_ENDPOINT=minio:9000 (docker-compose.yml). The fallback is lab 2's laptop door
# (127.0.0.1:MINIO_PORT), which this product does not publish.
ENDPOINT = os.environ.get("S3_ENDPOINT") or f"127.0.0.1:{os.environ.get('MINIO_PORT', '8020')}"
DAYS = ds.partitioning(pa.schema([("date", pa.string())]), flavor="hive")   # date=2026-11-05 -> a column

# The orders as the lake keeps them: typed columns (Parquet stores the types, CSV does not).
ORDERS = pa.schema([("order_id", pa.string()), ("customer_id", pa.string()), ("store_id", pa.string()),
                    ("placed_at", pa.timestamp("us")), ("total_eur", pa.float64()), ("items", pa.int32()),
                    ("promised_min", pa.int32()), ("delivered_min", pa.int32()), ("status", pa.string())])


def bucket():
    """A connection to the bucket. The user and password are the lab's local practice ones."""
    return pafs.S3FileSystem(access_key=os.environ.get("MINIO_ROOT_USER", "popote"),
                             secret_key=os.environ.get("MINIO_ROOT_PASSWORD", "popote-local-only"),
                             endpoint_override=ENDPOINT, scheme="http", region="us-east-1",
                             connect_timeout=3, request_timeout=30, allow_bucket_creation=True)


def ensure_bucket(fs):
    if fs.get_file_info(BUCKET).type == pafs.FileType.NotFound:
        fs.create_dir(BUCKET)


def day_folder(name, day):
    return f"{BUCKET}/{name}/date={day}"


def files_in(fs, folder):
    infos = fs.get_file_info(pafs.FileSelector(folder, allow_not_found=True))
    return sorted(i.path for i in infos if i.type == pafs.FileType.File and i.path.endswith(".parquet"))


def write_day(fs, name, day, table, append=False):
    """REPLACE the day's folder (idempotent: run it twice, the folder holds the day once).
    append=True is the sloppy way: a new file next to the old ones (run it twice, the day counts twice)."""
    folder = day_folder(name, day)
    if append:
        path = f"{folder}/part-{len(files_in(fs, folder))}.parquet"
    else:
        fs.delete_dir_contents(folder, missing_dir_ok=True)
        path = f"{folder}/part-0.parquet"
    pq.write_table(table, path, filesystem=fs)
    return path


def write_whole(fs, name, table):
    """A small table, copied whole: replace its one file."""
    fs.delete_dir_contents(f"{BUCKET}/{name}", missing_dir_ok=True)
    pq.write_table(table, f"{BUCKET}/{name}/part-0.parquet", filesystem=fs)


def days(fs, name="orders"):
    """The day folders of a table, oldest first: ['2025-11-06', ...]."""
    infos = fs.get_file_info(pafs.FileSelector(f"{BUCKET}/{name}", allow_not_found=True))
    return sorted(i.base_name[len("date="):] for i in infos
                  if i.type == pafs.FileType.Directory and i.base_name.startswith("date=")
                  and files_in(fs, i.path))


def dataset(fs, name):
    """Every file of a table as ONE dataset. Nothing is read yet: only the list of files."""
    return ds.dataset(f"{BUCKET}/{name}", filesystem=fs, format="parquet", partitioning=DAYS)


def read_day(fs, name, day):
    """One day of a table (one folder), as an Arrow table."""
    return dataset(fs, name).to_table(filter=pc.field("date") == day)


def compare(day, show=True):
    """The same question on one day and on all days. DuckDB runs the SQL; the filter on `date` keeps
    only the matching folders, so one day opens one file. Each run starts cold (a new dataset)."""
    rows = []
    for label, where, keep in [(f"one day ({day})", f"date = '{day}'", pc.field("date") == day),
                               ("all days", "true", None)]:
        fs = bucket()
        start = time.perf_counter()
        orders = dataset(fs, "orders")   # list the folders (the same work for both questions)
        listed = time.perf_counter()
        files = len(list(orders.get_fragments(filter=keep))) if keep is not None else len(orders.files)
        con = duckdb.connect()
        con.register("orders", orders)   # DuckDB reads the Arrow dataset: only the folders it needs
        n, revenue = con.execute(f"SELECT count(*), round(sum(total_eur), 2) FROM orders WHERE {where}").fetchone()
        done = time.perf_counter()
        rows.append({"question": label, "files read": files, "orders read": n, "revenue EUR": revenue,
                     "ms to list the lake": round((listed - start) * 1000, 1),
                     "ms to read and sum": round((done - listed) * 1000, 1)})
    if show:
        for r in rows:
            print(f"{r['question']:22} {r['files read']:4} files {r['orders read']:7,} orders "
                  f"{r['revenue EUR']:>12,.2f} EUR, listed in {r['ms to list the lake']:.0f} ms, "
                  f"read and summed in {r['ms to read and sum']:.0f} ms")
    return rows


def day_files(day):
    """[(path, rows)] for the files of one day's folder of lake/orders."""
    fs = bucket()
    return [(f, pq.ParquetFile(f, filesystem=fs).metadata.num_rows) for f in files_in(fs, day_folder("orders", day))]


def wipe():
    fs = bucket()
    ensure_bucket(fs)
    fs.delete_dir_contents(BUCKET, missing_dir_ok=True)
    print("the lake is empty")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "folders"
    if what == "folders":
        print(json.dumps(days(bucket())))
    elif what == "compare":
        print(json.dumps(compare(sys.argv[2], show=False)))
    elif what == "files":
        print(json.dumps(day_files(sys.argv[2])))
    elif what == "wipe":
        wipe()
    else:
        sys.exit(__doc__)

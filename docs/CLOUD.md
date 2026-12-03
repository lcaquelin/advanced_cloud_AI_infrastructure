# Cloud plan

Owner: Louise Caquelin   Cloud provider: Google Cloud, region `europe-west1` (Belgium), behind a cloud-agnostic
design

We deploy nothing: this is the plan we would follow. The S7 curveball is its heart: "Your CTO wants Popote in the
cloud next month with 300 EUR a month. What runs where, what stays off, what is public and what is private?"

The plan has two parts. **Part 1 is cloud-agnostic**: generic bricks that every provider sells, so the product can
move. **Part 2 is Google Cloud**: the provider we pick, its services and the bill. The boxes are the six of
[ARCHITECTURE.md](ARCHITECTURE.md); the numbers we measured come from [DECISIONS.md](DECISIONS.md).

**Prices.** Every price comes from the provider's own pricing page, with the date we read it: Google's pages, read
on 3 Dec 2026, region `europe-west1`, in USD (the pages offer no EUR). The total: **about 9.45 USD a month**.

---

# Part 1 · Cloud-agnostic

## What moves, what stays on premise

- **Moves:** the whole product, the same six boxes, run from **the same container images** as on the laptop. The
  only new piece is a **scheduler**, which the laptop does not have (01:00 and 17:30 are run by hand today).
- **Stays on the laptop:** the compose file, as the test bench: the drills (`drill.py check`) run there before any
  change ships. `synthetic/` (the measurement on simulated coupons) stays there too: it is analysis, not product.
- **Does not move as a box:** `push`. On the laptop it is a stand-in; in the cloud we call the real phone push
  provider, which is not ours.
- **Loaded once:** the world's seed (customers, a year of orders) goes into the managed database on the first day,
  then lives there. The churn model file goes inside the pipeline's image (it changes only when the image changes).

## Box by box, in generic bricks

| Box | Generic brick | Managed or run by us | Scale to zero or always on | Public or private |
| --- | --- | --- | --- | --- |
| `pipeline` (the night, then 17:30) | a **container job** started by a **scheduler** (two schedules: 01:00 and 17:30) | managed | **zero**: it exists only while it runs | private: no address at all |
| `desk` | a **container service** (HTTP) | managed | **zero** | **public address, closed by identity**: only marketing's and Margaux's accounts get in |
| `ingest` | a **container service** (HTTP) | managed | **zero** | public, for the courier app only, which proves itself with a **shared secret** |
| `db` | a **managed PostgreSQL** | managed | **always on**: the courier's events arrive all day | private: a private address only |
| `minio` (the lake) | **object storage**, through the S3 API | managed | nothing to run: pay per GB stored | private: only the pipeline's account may read and write |
| `push` | an **external push provider** (an API we call) | not ours | nothing to run | outbound only |
| passwords, keys | a **secret manager** | managed | — | private: each box reads only its own |

**Why managed, every time?** We are four, and none of us wants to patch a database at 3 a.m. Managed means the
provider runs the machines, the backups and the restarts; we pay for it on the bill and give up some control (the
exact Postgres settings, when maintenance happens). Running it ourselves on a rented machine would cost less per
month but more in our time, and the first missed backup would cost the most. The one place where running it
ourselves would save real money is the database: see the decisions table below.

## The network

- **Two public doors, each for one kind of caller:**
  - `desk`, for marketing. The provider checks the person's identity **before** the request reaches our container:
    an unknown visitor gets a refusal, and our code never sees it. No VPN: a page read once a day by a few people
    does not justify one.
  - `ingest`, for the courier app, which cannot log in like a person. It sends a shared secret with each event; a
    call without it is refused.
- **Everything else is private:** the database has no public address; the bucket accepts only the pipeline's
  account; the pipeline has no address at all (it calls the others, nobody calls it).
- **Who may call what (least privilege):** each box runs with its own account, with only the rights its job needs.

| Account | May | May not |
| --- | --- | --- |
| `desk` | read the gestures, nights, customers' names (a read-only database user) | write anything; read the bucket |
| `ingest` | write courier events and move a delivery forward (a database user limited to `events`, `quarantine`, `deliveries`) | read the gestures; read the bucket |
| `pipeline` | read and write the database and the bucket; call the push provider | open the desk; change the infrastructure |
| marketing, Margaux | open the desk | anything else |
| the four of us | read the logs and the bill; change the infrastructure through the infrastructure file | delete the database by hand (two people only, and through the file) |

Drawing: [`cloud-network.excalidraw`](cloud-network.excalidraw), PNG export: ![Cloud network](cloud-network.png)

## Scale to zero, cold starts

- **May sleep:** `pipeline` (it exists only twice a day, about a minute each), `desk` and `ingest` (no instance
  when nobody calls).
- **What the first caller waits after a sleep:** the container's start, a **cold start**. For `desk`, marketing
  waits once in the morning, then the page is warm. For `ingest`, the courier app waits on its first event after a
  quiet hour; if it times out, it retries, and the event is kept once (`event_id`). Our images' cold start is **not
  measured**. For scale, the course measured churn's: about 0.4 s, and 1.2 s on a second try (S6).
- **Must stay on:** the database. It cannot sleep: events arrive all day, and a managed database bills every hour
  it runs, busy or not. That is our one always-on line, so it is the biggest one.
- **Why not keep one copy of `desk` warm (minimum one instance)?** It would remove the morning cold start and bill
  one instance all month. A second of waiting, once a day, for one reader, is not worth a monthly line.

## What keeps us cloud-agnostic (and what would tie us down)

What lowers the bill of leaving (S7, "lock-in is the price of leaving"):

- **Containers:** the same images run on the laptop and in any cloud.
- **Standard PostgreSQL:** the code connects with one `DATABASE_URL`; every provider sells managed PostgreSQL.
- **Open files:** the lake is Parquet, read through the S3 API, which Google Cloud Storage and AWS S3 both speak.
- **Settings as environment variables:** budget, cap, thresholds, addresses (`DATABASE_URL`, `S3_ENDPOINT`,
  `PUSH_URL`). Nothing about the provider is written in the business code.
- **No provider SDK in the code:** we checked `packaged_app/`: no Google, AWS or Azure library.

What we refuse because it would tie us down for nothing at our size: a provider's own warehouse (BigQuery), its own
queue (Pub/Sub), its own document database (Firestore). Each is a rewrite to leave, and none is needed for 2,000
customers and a 10-second nightly batch.

What still ties us, in small ways (in `packaged_app/pipeline/lake.py`; not fixed, since we deploy nothing):

| Where | What | What it would take |
| --- | --- | --- |
| `lake.py:48` | `scheme="http"` written in the code: a real object store needs `https` | read it from an environment variable |
| `lake.py:32` | the bucket is called `"lake"` in the code; bucket names are unique across a whole provider | read it from an environment variable |
| `lake.py:48` | `region="us-east-1"` written in the code | read it from an environment variable |
| `docker-compose.yml`, `lake.py` | the storage keys are named `MINIO_ROOT_USER` / `MINIO_ROOT_PASSWORD` | rename to neutral names (e.g. `S3_ACCESS_KEY`) |
| `ingest/app.py` | no shared secret is checked today (it is private on the laptop) | one header check before the contract check |
| `pipeline/send.py`, `push/` | the stand-in refuses a second push with the same key; a real provider may not | see "What we would lose" below |

And one honest limit: **Azure's object storage does not speak the S3 API.** Moving there would mean changing how
`lake.py` opens the bucket (pyarrow has an Azure file system), a small change in one file.

## What we would lose by moving

- **"Exactly once on the phone" weakens.** On the laptop, `push` refuses a second message with the same key (D6).
  A real push provider does not keep our keys: after a crash between the push and its record (the drill of D6),
  the rerun could ring a phone twice. The window is one push wide. What we would do: give each push a collapse key
  equal to the gesture's key (so two undelivered copies replace each other on the phone), and accept the rare
  duplicate rather than build our own push gateway. Signal to change: a duplicate seen in the provider's delivery
  reports.
- **The first night needs a one-off job.** On the laptop, Postgres creates the tables from SQL files on its first
  start. A managed database does not: the same SQL files run once, from a one-off job.

## Guards: what stops the bill, what only warns

| Guard | Stops or warns? | What it covers |
| --- | --- | --- |
| **A maximum number of instances** per service (`desk` 1, `ingest` 2) and **one task, one retry, a 10-minute timeout** for the job | **stops** | a loop or a flood of calls cannot start 100 copies |
| **A fixed database size** (no automatic upsizing) | **stops** | the database bill cannot grow by itself |
| **A spend cap** on the container services, where the provider offers one | **stops** (not instantly) | a runaway service |
| **The infrastructure written as a file** (Terraform, as in lab 7), with a teardown | **stops**: it removes everything | a forgotten test setup (Kévin's 1,200 EUR weekend, S6) |
| **A budget alert** at 50 %, 90 % and 100 % of a **25 USD** monthly budget (about 2.5 times the expected bill), e-mailed to the four of us | **warns only** | everything, but nothing stops by itself |

No single guard is enough (S6): alerts warn, limits cap how many, a teardown caps how long.

## What we would watch

| The first three numbers on go-live day | Normal value | The alert |
| --- | --- | --- |
| The night's job: did it succeed, and when did it end? | succeeded, ended before 06:00 (it takes 10.2 s at most on the laptop) | the job failed, or did not run by 06:00: e-mail the operations owner |
| The 17:30 send: gestures still `decided` at 18:00 | 0 | more than 0 at 18:00: rerun the send (D6) |
| The cost per day | about 0.31 USD (9.45 USD a month ÷ 30, Part 2) | the budget alert at 50 % of 25 USD: the bill is running at more than twice its expected pace |

**If the bill doubled, first look at the billing report by service.** The likely causes, in order: someone left a
minimum instance on (a whole month of one instance); the database was resized; a loop called a service all night
(the maximum instances cap it, but it still bills). The first action: put the setting back through the
infrastructure file, not by hand in the console.

## The price of each decision

| Decision | Technical price | Financial price | Business price |
| --- | --- | --- | --- |
| Managed bricks everywhere | less control over settings and maintenance windows | the always-on database is the biggest line | nobody on call at night for machines |
| Scale to zero for the three containers | a cold start for the first caller | almost nothing when idle | marketing may wait about a second in the morning (not measured) |
| One always-on managed PostgreSQL, the smallest size | one machine: if it is down, everything stops (ARCHITECTURE.md) | one fixed monthly line | events from the courier app are lost only if it does not retry |
| `desk` closed by identity, no VPN | each reader needs an account we manage | 0: IAP's basic features are free, and it runs on the Cloud Run service directly, no load balancer | customer names are visible only to marketing |
| A shared secret for `ingest` | a header check to add, and a secret to rotate | none | an unknown caller cannot fake late deliveries, so cannot trigger apologies |
| One EU region | if the region is down, the product waits (no second region) | one region's prices | customer data stays in the EU (GDPR) |
| Lake through the S3 API, not a provider's warehouse | a few settings to make neutral (table above) | object storage costs cents at our size | we can change provider without rewriting the night |

---

# Part 2 · Google Cloud

## Why Google Cloud rather than AWS or Azure

- It is the course's cloud: lab 7 already deploys a service of the course on Cloud Run with a bucket, a budget and
  a Terraform file. We reuse a path we have read, not a new one.
- Every generic brick of Part 1 has a Google twin in one EU region, and Cloud Storage speaks the S3 API, so our
  lake code works unchanged (Azure's would not, Part 1).
- AWS would work as well (same bricks, third column below). We have no reason to prefer it, and no lab on it.

Region: **`europe-west1` (Belgium)**, the course's region. Our customers are in Paris: `europe-west9` (Paris) would
also keep the data in the EU. Signal to change: a rule that data must stay in France.

## The generic bricks, on Google Cloud (and on AWS, to show they can be swapped)

| Generic brick | Google Cloud | AWS |
| --- | --- | --- |
| container job + scheduler | Cloud Run jobs + Cloud Scheduler | ECS on Fargate (scheduled tasks) + EventBridge Scheduler |
| container service (HTTP) | Cloud Run services | App Runner or ECS on Fargate |
| managed PostgreSQL | Cloud SQL for PostgreSQL | RDS for PostgreSQL |
| object storage (S3 API) | Cloud Storage (S3-compatible XML API with HMAC keys) | S3 |
| identity in front of a page | Identity-Aware Proxy (IAP) on Cloud Run | an ALB with Cognito |
| secret manager | Secret Manager | Secrets Manager |
| private network | a VPC; Cloud Run reaches it with Direct VPC egress | a VPC |
| image registry | Artifact Registry | ECR |
| logs and alerts | Cloud Logging, Cloud Monitoring | CloudWatch |
| push provider | Firebase Cloud Messaging (FCM) | Firebase Cloud Messaging, or SNS |
| budget and limits | Cloud Billing budgets, Cloud Run max instances and spend cap | AWS Budgets, service limits |

## Our services on Google Cloud

| Box | Google service | Settings | Account (service account) | Reaches |
| --- | --- | --- | --- | --- |
| `pipeline` | Cloud Run **job** `popote-night` (`python run_all.py`) and `popote-send` (`python send.py`), same image | 1 vCPU, 1 GiB, 1 task, 1 retry, timeout 10 min | `pipeline-runner` | Cloud SQL (private IP, Direct VPC egress), the bucket, FCM, Secret Manager |
| scheduler | **Cloud Scheduler**: 2 schedules, 01:00 and 17:30, `Europe/Paris` | — | its own, allowed only to start the two jobs | the two jobs |
| `desk` | Cloud Run **service**, container port 8000 | max 1 instance, min 0; IAP enabled directly on the service (no load balancer), access for marketing's and Margaux's Google accounts | `desk-runner` | Cloud SQL (read-only user) |
| `ingest` | Cloud Run **service**, container port 8030 | max 2 instances, min 0; public; shared secret from Secret Manager | `ingest-runner` | Cloud SQL (limited user) |
| `db` | **Cloud SQL for PostgreSQL 16**, the smallest shared-core size (`db-f1-micro`), private IP only, automated daily backups | fixed size, no public IP | — | — |
| `minio` | **Cloud Storage**, one bucket `popote-g7-lake` (Standard, `europe-west1`), uniform access | — | only `pipeline-runner` may read and write (an HMAC key for the S3 API) | — |
| `push` | **Firebase Cloud Messaging** | — | `pipeline-runner` | — |
| secrets | **Secret Manager**: three database passwords (one per user), the `ingest` shared secret, the bucket's HMAC key | — | each runner reads only its own | — |
| images | **Artifact Registry**, one repository, `europe-west1` | — | — | — |
| logs | **Cloud Logging** (the boxes already print their lines) and **Cloud Monitoring** alerts | — | — | — |

Why the smallest shared-core database: at rest our database used **43 MiB** of memory on the laptop, and the
heaviest moment, the first load of 33,364 orders, took 8.5 s for the whole night's first step (DECISIONS.md, the
whole product). Its price: `db-f1-micro` and `db-g1-small` are not covered by the Cloud SQL SLA (pricing page, read 3 Dec 2026).
Our promise tolerates it: the night must end before 06:00 and the send runs at 17:30, so an hour of downtime moves
nothing a customer sees, if the courier app retries. Signal to change: the night's load slows down, or we need
the SLA: then the next size up.

## The monthly bill

### How much we use (from our measures)

| Box | Usage per month | How we got it |
| --- | --- | --- |
| `pipeline` (Cloud Run jobs) | 2 runs a day × 30 = **60 runs**, counted at **60 s each**: Google bills a job at least 1 minute per execution, and ours take 10.2 s at most (the night) and 2.7 s (the send) = **3,600 vCPU-seconds and 3,600 GiB-seconds** (1 vCPU, 1 GiB) | DECISIONS.md, the whole product |
| `desk` (Cloud Run) | the page refreshes every 10 s while open: open 1 hour a day = 360 requests a day, **about 11,000 requests**, counted at 100 ms each = **about 1,100 vCPU-seconds** | the desk's refresh (packaged_app/README.md); 1 hour a day is our assumption |
| `ingest` (Cloud Run) | about 540 orders a week, 2 events each (picked, delivered) = **about 4,700 events**, counted at 100 ms each = **about 470 vCPU-seconds** | DECISIONS.md (540 orders in the normal week) |
| `db` (Cloud SQL) | **730 hours** (always on), 10 GiB of SSD (our choice for the smallest disk; the minimum size is not on the pricing page), daily backups | — |
| the lake (Cloud Storage) | **2.3 MB** (the `bucket_data` volume, `docker system df -v`, 3 Dec), a few hundred operations a night | — |
| images (Artifact Registry) | two images: 849 MB (pipeline and desk share it) and 241 MB (ingest), **about 1.1 GB** (`docker images`, 3 Dec) | — |
| Cloud Scheduler | **2 jobs** | — |
| Secret Manager | **5 secrets**, read at each start: about 60 + a few hundred accesses | — |
| logs | a few MB: each box prints a few lines per call or step | — |

### The cost, line by line

Every unit price below was read on Google's own pricing page on **3 Dec 2026**, with the region set to Belgium
(`europe-west1`, Tier 1 for Cloud Run). The pages show **USD** only. A month is counted as 730 hours.

| Line | Unit price (page read on 3 Dec 2026) | Our quantity | Per month (USD) |
| --- | --- | --- | --- |
| Cloud SQL `db-f1-micro`, always on | 0.0105 USD an hour ([sql/pricing](https://cloud.google.com/sql/pricing)) | 730 h | **7.67** |
| Cloud SQL SSD storage | 0.000232877 USD per GiB-hour, so 0.17 per GiB-month (same page) | 10 GiB | **1.70** |
| Cloud SQL backups | 0.000109589 USD per GiB-hour used, so 0.08 per GiB-month (same page) | our database is 77 MB on the laptop (volume `db_data`, `docker system df -v`, 3 Dec), so under 0.1 GiB | **0.01** |
| Cloud SQL "IPv4 addresses while idle" | 0.01 USD an hour (same page, network table) | none, as we read it: our instance has no public IPv4 and never idles stopped | **0** (7.30 if it applied all month) |
| Cloud Run services (`desk`, `ingest`) | 0.000024 USD per vCPU-s, 0.0000025 per GiB-s, 0.40 per million requests; **free each month: 180,000 vCPU-s, 360,000 GiB-s, 2 million requests** ([run/pricing](https://cloud.google.com/run/pricing)) | about 1,600 vCPU-s, 1,600 GiB-s, 16,000 requests | **0** (inside the free tier; 0.05 without it) |
| Cloud Run jobs (`pipeline`) | 0.000018 USD per vCPU-s, 0.000002 per GiB-s, **at least 1 minute per execution**; **free each month: 240,000 vCPU-s, 450,000 GiB-s** (same page) | 60 runs × 1 min = 3,600 vCPU-s, 3,600 GiB-s | **0** (0.07 without the free tier) |
| Cloud Storage, Standard, `europe-west1` | 0.000027397 USD per GiB-hour, so 0.02 per GiB-month; **no free tier in this region** ([storage/pricing](https://cloud.google.com/storage/pricing)) | 2.3 MB (volume `bucket_data`, measured 3 Dec) | **0.00** (operations: price not read; a few thousand a month) |
| Artifact Registry | 0.10 USD per GiB-month; **0.5 GiB free** ([artifact-registry/pricing](https://cloud.google.com/artifact-registry/pricing)) | 849 MB (the pipeline and desk image) + 241 MB (ingest) = about 1.1 GB (`docker images`, 3 Dec) | **0.06** |
| Cloud Scheduler | 0.10 USD per job per 31 days; **3 jobs free** per billing account ([scheduler/pricing](https://cloud.google.com/scheduler/pricing)) | 2 jobs | **0** |
| Secret Manager | 0.06 USD per active secret version a month, 0.03 per 10,000 accesses; **free: 6 versions, 10,000 accesses** ([secret-manager/pricing](https://cloud.google.com/secret-manager/pricing)) | 5 versions, a few hundred accesses | **0** |
| IAP on `desk` | basic features free ([iap/pricing](https://cloud.google.com/iap/pricing)); enabled **directly on the Cloud Run service**, no load balancer ([the Cloud Run doc](https://docs.cloud.google.com/run/docs/securing/identity-aware-proxy-cloud-run), read 3 Dec 2026: "We recommend that you enable IAP on Cloud Run directly") | 2 to 5 readers | **0** |
| Cloud Logging | **50 GiB free** per project a month, then 0.50 USD per GiB ([stackdriver/pricing](https://cloud.google.com/stackdriver/pricing)) | a few MB | **0** |
| Firebase Cloud Messaging | **No-cost** ([firebase.google.com/pricing](https://firebase.google.com/pricing)) | about 300 pushes a week | **0** |
| **Total** | | | **about 9.45 USD a month** |
| **Per day** (for OPERATIONS.md) | | | **about 0.31 USD** |

**The biggest line** is the always-on database: 7.67 USD, about 80 % of the bill (9.38 USD with its disk and backups).
Every other box either sleeps inside a free tier or costs cents at our size. Even with no free tier at all, the
bill would be about 10.10 USD.

**Does it fit in 300 EUR?** Yes, with a wide margin: about 3 % of the budget, whatever the USD/EUR rate of the day.
The CTO's question is not "will it fit" but "what stops it from growing": the guards above.

**What would change the bill:**

| Change | New monthly total | Would we do it? |
| --- | --- | --- |
| The next database size, `db-g1-small` (0.035 USD an hour, read 3 Dec 2026): still shared-core, still no SLA | about 27.30 USD | only if the night's load slows down |
| The "IPv4 while idle" line applies all month after all | about 16.70 USD | we would check it on the first bill |
| Postgres left on a version past its end of life: "extended support" (0.018 USD an hour for `db-f1-micro`, years 1-2, read 3 Dec 2026) | about 22.60 USD | no: we stay on a supported version (16) |

**What we would NOT do with the headroom:** a second region, a minimum instance, a warehouse or a managed
orchestrator (about 230 EUR a month for managed Airflow, S7): none of them buys anything a customer or Margaux would
see at 2,000 customers. A small bill is not a reason to add boxes: each box is something more to watch.

**What we would NOT do with the headroom:** a second region, a minimum instance, a warehouse or a managed
orchestrator (about 230 EUR a month for managed Airflow, S7): none of them buys anything a customer or Margaux would
see at 2,000 customers.

## How we would set it up (not done)

Written as code, as in lab 7 (`cloud/terraform/`): one Terraform file with the bucket, the database, the five
secrets, the three service accounts and their rights, the two Cloud Run services, the two jobs, the two schedules
and the budget. Reviewed like code (a pull request), applied with `terraform apply`, removed with
`terraform destroy`. The console is for looking, the file is for changing (S6).

The order on the first day: the bucket, the database and the secrets; the images pushed to Artifact Registry; a
one-off job that runs the SQL files and loads the world's seed; then the services, the jobs, the schedules; then
the budget alert. Then one manual night, and the drills' checks read on the desk.

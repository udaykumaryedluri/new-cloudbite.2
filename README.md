# CloudBite — Cloud-Native Food Delivery Platform

A scalable, fault-tolerant food delivery management platform built with **Flask**, **Amazon DynamoDB**, **AWS SNS**, **least-privilege IAM policies**, and **EC2 Auto Scaling + Application Load Balancer**.

## Architecture Overview

```mermaid
flowchart LR
  Users["Customers / Kitchens / Riders / Admins"] --> ALB["Application Load Balancer (/health)"]
  ALB --> EC2["EC2 Auto Scaling Group (Nginx + Gunicorn Gevent)"]
  EC2 -->|"IAM Instance Profile (IMDSv2)"| DDB["Amazon DynamoDB (On-Demand + GSIs)"]
  EC2 -->|"IAM Instance Profile"| SNS["AWS SNS Topics (Order Events, Rider Dispatch, Customer Alerts)"]
  EC2 <-->|"Server-Sent Events (/api/stream/orders)"| Users
```

### Key Cloud-Native Guarantees
1. **Peak Traffic Scaling**:
   - DynamoDB tables run in `PAY_PER_REQUEST` (On-Demand) capacity mode with Point-in-Time Recovery (PITR) and encryption at rest.
   - EC2 instances run behind an ALB in an Auto Scaling Group with CPU target tracking (`65%`) and `gevent` Gunicorn workers for concurrent SSE connections.
2. **Coordinated Multi-User Role Control & Atomic State Machine**:
   - Strict role-based permissions (`customer`, `restaurant`, `rider`, `admin`) enforced via `@roles_required(...)`, ownership checks, and an explicit transition matrix (`ALLOWED_TRANSITIONS`).
   - Optimistic locking (`version` attribute) and DynamoDB `ConditionExpression` (`attribute_not_exists(rider_id) AND #st = :ready`) guarantee that concurrent riders cannot double-claim the same order.
3. **Zero Static AWS Credentials**:
   - No `AWS_ACCESS_KEY_ID` or `AWS_SECRET_ACCESS_KEY` anywhere in code or config.
   - EC2 instances enforce **IMDSv2** (`HttpTokens: required`) and obtain temporary STS credentials via an **IAM Instance Profile** scoped strictly to the four DynamoDB tables/indexes, three SNS topics, and `/cloudbite/*` SSM parameters.
4. **Automated Notification Loops & Real-Time Sync**:
   - Every order lifecycle transition triggers **AWS SNS** fan-out messages with `MessageAttributes` (`event_type`, `target_role`, `order_status`) for downstream SMS/email/SQS filter-policy subscribers.
   - Connected dashboards receive instant role-filtered updates over **Server-Sent Events** (`/api/stream/orders`).

---

## Project Structure

```text
cloudbite-platform/
├── app/
│   ├── __init__.py                 # Flask application factory
│   ├── aws_clients.py              # boto3 resource/client factories (IAM role + adaptive retries)
│   ├── config.py                   # Production, Development, and Testing configurations
│   ├── seed.py                     # Local development demo accounts & restaurants
│   ├── auth/
│   │   └── security.py             # PBKDF2 password hashing & RBAC decorators
│   ├── models/
│   │   └── entities.py             # Roles, OrderStatus state machine, domain entities
│   ├── repositories/
│   │   ├── base.py                 # Abstract repository & domain exceptions
│   │   ├── dynamo_repo.py          # DynamoDB implementation (GSIs + conditional writes)
│   │   └── memory_repo.py          # Thread-safe in-memory backend for local dev/tests
│   ├── routes/
│   │   ├── admin.py                # Admin overview, role control, rider duty toggle
│   │   ├── auth.py                 # Register, login, logout, current user APIs
│   │   ├── orders.py               # Restaurants, menus, orders, atomic claim, SSE stream
│   │   └── views.py                # ALB health checks & role-based dashboards
│   ├── services/
│   │   ├── order_service.py        # Order orchestration, server-side pricing, audit trail
│   │   ├── realtime.py             # Role-scoped SSE pub-sub broker
│   │   └── sns_service.py          # AWS SNS fan-out publisher
│   ├── static/                     # Dashboard CSS and SSE JavaScript client
│   └── templates/                  # Login, Register, Customer, Kitchen, Rider, Admin UIs
├── infra/
│   ├── cloudformation/
│   │   └── cloudbite-stack.yaml    # Full AWS IaC stack (DDB, SNS, IAM, ALB, ASG)
│   ├── dynamodb/
│   │   └── create_tables.py        # Idempotent DynamoDB table & GSI creation script
│   ├── ec2/
│   │   ├── cloudbite.service       # Hardened systemd service for Gunicorn + Gevent
│   │   ├── nginx-cloudbite.conf    # Nginx config with SSE buffering disabled
│   │   └── user_data.sh            # Amazon Linux 2023 EC2 bootstrap script
│   ├── iam/
│   │   ├── cloudbite-app-iam-policy.json
│   │   └── ec2-instance-role-trust-policy.json
│   └── sns/
│       └── setup_sns.py            # Idempotent SNS topic & filter-policy setup
├── tests/
│   ├── test_dynamo_repository.py
│   └── test_order_lifecycle_and_rbac.py
├── .env.example
├── requirements.txt
└── wsgi.py
```

---

## Local Development & Testing (No AWS Account Required)

Run locally using the thread-safe in-memory backend (`FLASK_ENV=development`):

```bash
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Run the automated test suite
pytest -v

# Start local development server with seeded demo accounts
FLASK_ENV=development flask --app wsgi run --port 5000
```

Demo accounts in `development` mode (password `CloudBite123!`):
- `customer@cloudbite.dev` (Customer)
- `kitchen@cloudbite.dev` (Restaurant Kitchen)
- `rider1@cloudbite.dev` / `rider2@cloudbite.dev` (Delivery Riders)
- `admin@cloudbite.dev` (Operations Admin)

---

## AWS Production Deployment

1. **Provision Infrastructure via CloudFormation**:
   Deploy `infra/cloudformation/cloudbite-stack.yaml` (creates DynamoDB tables, SNS topics, IAM Role & Instance Profile, ALB, and EC2 Auto Scaling Group), or run `infra/dynamodb/create_tables.py` and `infra/sns/setup_sns.py` individually.
2. **Store Flask Session Secret in SSM Parameter Store**:
   ```bash
   aws ssm put-parameter \
     --name "/cloudbite/prod/secret_key" \
     --type "SecureString" \
     --value "$(openssl rand -hex 32)"
   ```
3. **EC2 Hosting**:
   Deploy the repo to `/opt/cloudbite` and use `infra/ec2/user_data.sh`, `infra/ec2/cloudbite.service`, and `infra/ec2/nginx-cloudbite.conf`. The application automatically authenticates to DynamoDB and SNS using the attached EC2 IAM Instance Profile.

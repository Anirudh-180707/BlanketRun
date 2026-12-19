# BlanketRun ❄️
### Intelligent Winter Relief Distribution Network

**No resource wasted. No need overlooked.**

BlanketRun is an intelligent winter-relief distribution platform designed to connect shelters, administrators, and volunteers through a transparent, priority-driven resource allocation system.

It aims to make winter-relief distribution more efficient, equitable, and accountable by identifying urgent needs, evaluating resource shortages, prioritising underserved shelters, and tracking deliveries from allocation to completion.

Developed for **Winter Hacks 2026**.

---

## 🌐 Live Application

| Component | Link |
|---|---|
| Live Frontend | https://blanketrun-frontend.onrender.com |
| Backend API | https://blanketrun.onrender.com |
| API Documentation | https://blanketrun.onrender.com/docs |
| GitHub Repository | https://github.com/Anirudh-180707/BlanketRun |

**Hosting architecture:**
- Frontend and backend are hosted on Render.
- Amazon DynamoDB is used for volunteer claim locking and delivery lifecycle synchronization.
- SQLite manages application data, inventory, allocation proposals, and delivery records.

---

## 📸 Application Screenshots

The following screenshots demonstrate the BlanketRun application and its major features.

### 1. Main Dashboard
The dashboard provides an overview of the winter-relief distribution network, including inventory, shelter requests, allocation activity and delivery statistics.

![BlanketRun Main Dashboard](docs/screenshots/dashboard.png)

### 2. Admin Control Center
The administration interface allows administrators to manage inventory, review allocation proposals and oversee distribution activities.

![BlanketRun Admin Control Center](docs/screenshots/admin-control.png)

### 3. Admin Requests and Proposals
Shelter requests and allocation proposals can be reviewed through the administration workflow.

![BlanketRun Admin Requests](docs/screenshots/admin-requests.png)

### 4. Volunteer Workspace
Volunteers can view their assigned profile, available tasks, ongoing deliveries and completed contributions.

![BlanketRun Volunteer Workspace](docs/screenshots/volunteer-workspace.png)

### 5. Delivery Assignments
The delivery assignment interface displays shelter destinations, allocated resources, quantities and delivery statuses.

![BlanketRun Delivery Assignments](docs/screenshots/delivery-assignments.png)

### 6. Volunteer Contribution
The contribution section displays volunteer delivery activity and completed resource distributions.

![BlanketRun Volunteer Contribution](docs/screenshots/volunteer-contribution.png)

### 7. Allocation History
The allocation history provides a record of previous allocation runs, distributed quantities and shelter-wise allocation details.

![BlanketRun Allocation History](docs/screenshots/allocation-history.png)

---

## 🌨️ The Problem

Winter-relief operations often face several challenges:

- Unequal distribution of essential resources.
- Urgent shelter requests getting overlooked.
- Limited visibility into available inventory.
- Duplicate volunteer claims for the same delivery.
- Lack of transparency in allocation decisions.
- Difficulty tracking whether allocated resources reach their destinations.

BlanketRun addresses these challenges through an integrated allocation, approval, and delivery-management workflow.

---

## 💡 Our Solution

BlanketRun introduces an intelligent resource distribution workflow powered by the **Winter Need Priority Engine (WNPE)**.

The platform evaluates shelter requests using multiple factors, generates explainable allocation proposals, and requires administrator approval before inventory is deducted.

Approved allocations are converted into volunteer delivery tasks. Volunteers claim tasks through a DynamoDB-backed conditional locking mechanism, and delivery statuses are synchronized with AWS DynamoDB.

### Core Features

| Feature | Description |
|---|---|
| WNPE | Intelligent prioritisation of winter-relief requests. |
| FairShare | Prioritises shelters with lower historical allocation per affected person. |
| Resource Intelligence | Evaluates shortages against available inventory. |
| Admin Approval | Requires human review before allocation is committed. |
| Transaction-Safe Allocation | Protects inventory from duplicate or excessive allocation. |
| DynamoDB ClaimLock | Prevents multiple volunteers from claiming the same delivery. |
| Volunteer Workspace | Allows volunteers to claim and manage delivery tasks. |
| Delivery Lifecycle | Tracks CLAIMED, IN_TRANSIT and DELIVERED states. |
| Impact Summary | Displays completed deliveries and distributed resource quantities. |

---

## 🧠 Winter Need Priority Engine (WNPE)

WNPE is the core decision-support component of BlanketRun.

It calculates a priority score for each shelter request using five factors:

| Factor | Weight |
|---|---:|
| Urgency | 30% |
| Resource Shortage | 25% |
| Number of Affected People | 20% |
| Fairness | 15% |
| Distance | 10% |
| **Total** | **100%** |

The priority formula is:

\[
P = 0.30U + 0.25S + 0.20N + 0.15F + 0.10D
\]

Where:

- \(U\): Urgency score
- \(S\): Resource shortage score
- \(N\): Number of affected people score
- \(F\): Fairness score
- \(D\): Distance score

Each factor is normalised to a score between 0 and 100.

### FairShare Algorithm

FairShare evaluates historical resource distribution across shelters.

It calculates an allocation-per-person proxy:

\[
R_i = \frac{\text{Previous Allocations}_i}
{\max(1,\text{Affected People}_i)}
\]

The fairness score is calculated independently for each resource type:

\[
F_i = 100 \times
\frac{R_{\max}-R_i}{R_{\max}-R_{\min}}
\]

A lower historical allocation per affected person results in a higher fairness score.

When historical rates are equal, all shelters receive a neutral fairness score of 100.

**Why FairShare matters:** It helps prevent the same shelters from continuously receiving priority while others remain underserved.

*Note: The current implementation uses historical allocation totals divided by the current affected-person count as a fairness proxy. It is not a complete historical equity measurement.*

---

## 🔄 How BlanketRun Works

1. **Shelter Registration:** Shelters submit resource requests with urgency, required quantities, available stock, and affected-person information.
2. **Inventory Management:** Administrators maintain available resource quantities.
3. **Priority Calculation:** WNPE evaluates requests using urgency, shortage, affected people, fairness, and distance.
4. **Allocation Proposal:** The engine generates a resource-aware allocation proposal.
5. **Administrator Review:** Administrators inspect and approve or reject the proposal.
6. **Inventory Update:** Approved allocations are committed transactionally.
7. **Volunteer Synchronisation:** Approved allocations become delivery tasks.
8. **Delivery Claim:** Volunteers claim available tasks through DynamoDB ClaimLock.
9. **Delivery Tracking:** Volunteers update delivery statuses from CLAIMED to IN_TRANSIT and then DELIVERED.
10. **Impact Monitoring:** The dashboard displays completed tasks and delivered resource quantities.

---

## 🏗️ System Architecture

```mermaid
flowchart TD
    A[React Frontend] --> B[FastAPI Backend]

    B --> C[WNPE Priority Engine]
    B --> D[Admin Approval Workflow]
    B --> E[Volunteer Delivery API]

    C --> F[FairShare Algorithm]

    D --> G[(SQLite Database)]
    E --> H[(Amazon DynamoDB)]

    G --> I[Inventory and Allocation History]
    H --> J[DynamoDB ClaimLock]

    I --> K[Delivery Task Synchronisation]
    J --> L[Conditional Delivery Claims]

    K --> M[Volunteer Delivery Tracking]
    L --> M

    M --> N[Impact Dashboard]
```

### Technology Stack

**Frontend**
- React
- JavaScript
- CSS
- Vite

**Backend**
- Python
- FastAPI
- Pydantic
- SQLite

**AWS and Database**
- Amazon DynamoDB
- AWS Identity and Access Management (IAM)
- Boto3
- SQLite

**Hosting**
- Render (frontend and backend hosting)

**Development and Testing**
- Git and GitHub
- Pytest
- Node.js and npm
- DynamoDB Local for local integration testing

---

## ☁️ AWS Integration

BlanketRun integrates with **Amazon DynamoDB** to provide reliable volunteer claim locking and delivery lifecycle tracking.

The deployed backend connects to the AWS DynamoDB table:

`BlanketRun-DeliveryClaims`

**AWS Region:** `ap-south-1` (Asia Pacific – Mumbai)

### 1. DynamoDB ClaimLock

When a volunteer claims a delivery, the backend attempts a conditional DynamoDB write:

```python
ConditionExpression="attribute_not_exists(delivery_id)"
```

This ensures that a claim can only be created when no existing claim record exists for that delivery.

If another volunteer attempts to claim the same delivery, the conditional write fails and the API returns:

`HTTP 409 Conflict`

This prevents two volunteers from successfully claiming the same delivery.

### 2. Delivery Lifecycle Synchronization

DynamoDB also tracks delivery status transitions.

```mermaid
stateDiagram-v2
    [*] --> CLAIMED
    CLAIMED --> IN_TRANSIT
    IN_TRANSIT --> DELIVERED
    DELIVERED --> [*]
```

The DynamoDB delivery record stores information such as:

- Delivery ID
- Volunteer ID and name
- Claim status
- Claim timestamp
- Pickup timestamp
- Delivery timestamp
- Delivery notes

Status updates use conditional DynamoDB operations to ensure that only valid transitions are accepted.

### 3. IAM Permissions

The backend uses an IAM programmatic identity with permissions scoped to the BlanketRun delivery-claims table.

Credentials are configured through backend environment variables and are not committed to the GitHub repository.

### 4. AWS Integration Verification

The following operations have been tested against the deployed AWS DynamoDB table:

| Verification | Result |
|---|---|
| Successful volunteer claim | Passed |
| Conditional DynamoDB claim locking | Passed |
| Duplicate claim rejection | HTTP 409 |
| CLAIMED to IN_TRANSIT transition | Passed |
| IN_TRANSIT to DELIVERED transition | Passed |
| Volunteer and delivery details recorded | Passed |
| Delivery status visible in AWS DynamoDB | Passed |

**Important:** Render hosts the application, while AWS DynamoDB provides the cloud-based claim coordination and delivery lifecycle storage. The entire application is not hosted on AWS.

### Claim Workflow

```mermaid
flowchart TD
    A[Volunteer requests delivery claim] --> B[Check delivery availability]
    B --> C[DynamoDB conditional write]
    C --> D{Claim successful?}
    D -->|Yes| E[Update delivery assignment]
    D -->|No| F[Return HTTP 409 Conflict]
    E --> G[Delivery marked CLAIMED]
```

*Implementation note: SQLite and DynamoDB do not share a distributed transaction. A failure between their operations can require reconciliation. Production deployment would benefit from a dedicated recovery mechanism.*

---

## 📁 Project Structure

```text
BlanketRun/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── volunteer_api.py
│   │   ├── services/
│   │   │   ├── database.py
│   │   │   ├── wnpe_engine.py
│   │   │   └── dynamodb_claim_lock.py
│   │   └── tests/
│   │       ├── test_wnpe.py
│   │       ├── test_allocation_api.py
│   │       ├── test_allocation_concurrency.py
│   │       ├── test_admin_approval.py
│   │       └── test_dynamodb_claim_lock_integration.py
│   └── requirements.txt
│
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   ├── main.jsx
│   │   └── style.css
│   ├── index.html
│   └── package.json
│
├── docs/
│   ├── WNPE_DESIGN.md
│   └── screenshots/
│       ├── dashboard.png
│       ├── admin-control.png
│       ├── admin-requests.png
│       ├── allocation-history.png
│       ├── delivery-assignments.png
│       ├── volunteer-contribution.png
│       └── volunteer-workspace.png
│
├── aws/
│   └── dynamodb-local/
│       └── (local emulator files; not committed)
│
├── .gitignore
└── README.md
```

---

## ⚙️ Getting Started

### Prerequisites

Install the following:

- Python 3.13+
- Node.js and npm
- Java Runtime (for DynamoDB Local)
- Git

### 1. Clone the Repository

```powershell
git clone https://github.com/Anirudh-180707/BlanketRun.git
cd BlanketRun
```

### 2. Set Up the Backend

From the project root:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r backend\requirements.txt

$env:PYTHONPATH = "$PWD\backend"
```

### 3. Configure DynamoDB Local for Development

For local development and integration testing, BlanketRun supports DynamoDB Local.

Download the official DynamoDB Local package:

https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/DynamoDBLocal.html

Extract it into:

```text
BlanketRun/aws/dynamodb-local/
```

Start DynamoDB Local in a separate PowerShell window:

```powershell
cd aws\dynamodb-local

java "-Djava.library.path=./DynamoDBLocal_lib" -jar DynamoDBLocal.jar -sharedDb -port 8001
```

Keep this terminal running.

The local DynamoDB table is named:

```text
BlanketRun-DeliveryClaims
```

Create the table from the project root, with the virtual environment activated:

```powershell
python -c "import boto3; d=boto3.client('dynamodb',endpoint_url='http://localhost:8001',region_name='ap-south-1',aws_access_key_id='local',aws_secret_access_key='local'); d.create_table(TableName='BlanketRun-DeliveryClaims',KeySchema=[{'AttributeName':'delivery_id','KeyType':'HASH'}],AttributeDefinitions=[{'AttributeName':'delivery_id','AttributeType':'S'}],BillingMode='PAY_PER_REQUEST'); d.get_waiter('table_exists').wait(TableName='BlanketRun-DeliveryClaims'); print('DynamoDB table ready')"
```

### 4. Start the Backend

From the project root:

```powershell
$env:PYTHONPATH = "$PWD\backend"

python -m uvicorn app.volunteer_api:app --reload --port 8000
```

Backend API:

```text
http://127.0.0.1:8000
```

Interactive API documentation:

```text
http://127.0.0.1:8000/docs
```

### 5. Start the Frontend

Open another PowerShell window:

```powershell
cd frontend

npm install
npm run dev
```

Open the local URL printed by Vite in your browser.

### 6. Configure AWS DynamoDB for Deployment

For the deployed backend, configure the following environment variables in the hosting platform:

```text
BLANKETRUN_CLAIM_LOCK_MODE=dynamodb
BLANKETRUN_CLAIMS_TABLE=BlanketRun-DeliveryClaims
AWS_DEFAULT_REGION=ap-south-1
AWS_ACCESS_KEY_ID=<your-iam-access-key>
AWS_SECRET_ACCESS_KEY=<your-iam-secret-key>
```

Never commit actual AWS credentials, access keys, or secret keys to GitHub.

The deployed backend uses the standard AWS credential configuration and connects to the actual AWS DynamoDB table.

---

## 🧪 Testing

BlanketRun includes automated tests for:

- Priority calculation.
- Fairness scoring.
- Allocation logic.
- Administrator approval workflow.
- Inventory transaction safety.
- Concurrent allocation handling.
- DynamoDB ClaimLock integration.

Run the backend tests from the project root:

```powershell
.\.venv\Scripts\Activate.ps1

$env:PYTHONPATH = "$PWD\backend"

python -m pytest .\backend\app\tests -v
```

### Verified Development Results

| Verification | Result |
|---|---|
| Backend automated tests | 32 passed |
| DynamoDB ClaimLock integration test | Passed |
| Frontend production build | Passed |
| Duplicate volunteer claim | HTTP 409 |
| Successful volunteer claim | HTTP 200 |
| AWS delivery lifecycle synchronization | Passed |

Build the frontend for production:

```powershell
cd frontend

npm run build
```

---

## 📊 Prototype Demonstration

The deployed demonstration was tested using synthetic shelter requests and delivery records.

### Demonstration Scenario

Three shelters submitted blanket requirements:

| Shelter | Urgency | Required | Available | Shortage |
|---|---:|---:|---:|---:|
| NORTH-01 | 5 | 60 | 10 | 50 |
| CENTRAL-02 | 4 | 50 | 15 | 35 |
| SOUTH-03 | 3 | 40 | 28 | 12 |

**Available inventory:** 100 blankets

### WNPE Allocation Results

| Shelter | Priority Score | Allocated |
|---|---:|---:|
| NORTH-01 | 99.50 | 50 |
| CENTRAL-02 | 73.24 | 35 |
| SOUTH-03 | 42.50 | 12 |
| **Total** | | **97** |

**Remaining inventory:** 3 blankets

The allocation proposal was reviewed and approved through the administrator workflow before delivery tasks were generated.

### Delivery Demonstration

- Three delivery tasks were generated from the approved allocation.
- A volunteer successfully claimed a delivery using DynamoDB ClaimLock.
- Delivery status was synchronized through CLAIMED, IN_TRANSIT and DELIVERED.
- A second volunteer's attempt to claim an already claimed delivery was rejected with HTTP 409.
- Volunteer information, timestamps and delivery notes were verified in the AWS DynamoDB console.

These are software demonstration records using synthetic shelter data. They do not represent verified real-world relief deliveries or beneficiary outcomes.

---

## 🔮 Future Enhancements

- Secure volunteer and administrator authentication.
- Role-based access control.
- Real-time notifications for urgent shelter requests.
- Geospatial route optimisation.
- More complete historical fairness tracking.
- Automated reconciliation for distributed claim operations.
- Donor contribution and collection-centre management.
- Verified beneficiary and impact reporting.
- Monitoring of actual delivery outcomes.
- Enhanced cloud monitoring and operational resilience.

---

## 🔒 Security and Deployment Notes

BlanketRun is currently a working hackathon prototype.

- The frontend and backend are hosted on Render.
- Amazon DynamoDB is used for deployed volunteer claim locking and delivery lifecycle synchronization.
- SQLite stores application data and delivery records.
- The Render backend's SQLite filesystem is ephemeral and may reset after restarts or redeployments.
- Volunteer identifiers are currently supplied by API clients and are not authenticated identities.
- Administrator approval endpoints do not yet implement production-grade authentication.
- Cross-database coordination requires additional recovery and reconciliation mechanisms before production use.
- AWS credentials are configured through environment variables and must never be committed to the repository.
- Demonstration records are synthetic and should not be interpreted as actual relief distribution.

Do not use the current prototype to manage real-world relief operations without the necessary security, deployment, validation, and operational safeguards.

---

## 👨‍💻 Project

**BlanketRun – Intelligent Winter Relief Distribution Network**

Developed for **Winter Hacks 2026**.

**Developer:** Anirudh L.

**GitHub Repository:**
https://github.com/Anirudh-180707/BlanketRun

**Live Application:**
https://blanketrun-frontend.onrender.com

### Our Vision

A world where winter-relief resources reach the people who need them most, through fair, transparent, and accountable distribution.

**No resource wasted. No need overlooked.**

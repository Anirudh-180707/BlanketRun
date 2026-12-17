\# BlanketRun ❄️



\### Intelligent Winter Relief Distribution Network



\*\*No resource wasted. No need overlooked.\*\*



BlanketRun is an intelligent winter-relief distribution platform designed to connect donors, collection centres, shelters, administrators, and volunteers through a transparent and priority-driven resource allocation system.



It aims to make winter-relief distribution more efficient, equitable, and accountable by identifying urgent needs, evaluating resource shortages, prioritising underserved shelters, and tracking deliveries from allocation to completion.



\---



\## 🌨️ The Problem



Winter-relief operations often face several challenges:



\- Unequal distribution of essential resources.

\- Urgent shelter requests getting overlooked.

\- Limited visibility into available inventory.

\- Duplicate volunteer claims for the same delivery.

\- Lack of transparency in allocation decisions.

\- Difficulty tracking whether allocated resources reach their destinations.



BlanketRun addresses these challenges through an integrated allocation, approval, and delivery-management workflow.



\---



\## 💡 Our Solution



BlanketRun introduces an intelligent resource distribution workflow powered by the \*\*Winter Need Priority Engine (WNPE)\*\*.



The platform evaluates shelter requests using multiple factors, generates explainable allocation proposals, and requires administrator approval before inventory is deducted.



Approved allocations can then be converted into volunteer delivery tasks, claimed through a DynamoDB-backed conditional locking mechanism, and tracked through completion.



\### Core Features



| Feature | Description |

|---|---|

| WNPE | Intelligent prioritisation of winter-relief requests. |

| FairShare | Prioritises shelters with lower historical allocation per affected person. |

| Resource Intelligence | Evaluates shortages against available inventory. |

| Admin Approval | Requires human review before allocation is committed. |

| Transaction-Safe Allocation | Protects inventory from duplicate or excessive allocation. |

| DynamoDB ClaimLock | Prevents multiple volunteers from claiming the same delivery. |

| Volunteer Workspace | Allows volunteers to claim and manage delivery tasks. |

| Delivery Tracking | Tracks deliveries through claimed, in-transit, and delivered states. |

| Impact Summary | Displays completed deliveries and distributed resource quantities. |



\---



\## 🧠 Winter Need Priority Engine (WNPE)



WNPE is the core decision-support component of BlanketRun.



It calculates a priority score for each shelter request using five factors:



| Factor | Weight |

|---|---:|

| Urgency | 30% |

| Resource Shortage | 25% |

| Number of Affected People | 20% |

| Fairness | 15% |

| Distance | 10% |

| \*\*Total\*\* | \*\*100%\*\* |



The priority formula is:



\\\[

P = 0.30U + 0.25S + 0.20N + 0.15F + 0.10D

\\]



Where:



\- \\(U\\): Urgency score

\- \\(S\\): Resource shortage score

\- \\(N\\): Number of affected people score

\- \\(F\\): Fairness score

\- \\(D\\): Distance score



Each factor is normalised to a score between 0 and 100.



\### FairShare Algorithm



FairShare evaluates historical resource distribution across shelters.



It calculates an allocation-per-person proxy:



\\\[

R\_i = \\frac{\\text{Previous Allocations}\_i}

{\\max(1,\\text{Affected People}\_i)}

\\]



The fairness score is calculated independently for each resource type:



\\\[

F\_i = 100 \\times

\\frac{R\_{\\max}-R\_i}{R\_{\\max}-R\_{\\min}}

\\]



A lower historical allocation per affected person results in a higher fairness score.



When historical rates are equal, all shelters receive a neutral fairness score of 100.



\*\*Why FairShare matters:\*\* It helps prevent the same shelters from continuously receiving priority while others remain underserved.



\*Note: The current implementation uses historical allocation totals divided by the current affected-person count as a fairness proxy. It is not a complete historical equity measurement.\*



\---



\## 🔄 How BlanketRun Works



1\. \*\*Shelter Registration:\*\* Shelters submit resource requests with urgency, required quantities, available stock, and affected-person information.

2\. \*\*Inventory Management:\*\* Administrators maintain available resource quantities.

3\. \*\*Priority Calculation:\*\* WNPE evaluates requests using urgency, shortage, affected people, fairness, and distance.

4\. \*\*Allocation Proposal:\*\* The engine generates a resource-aware allocation proposal.

5\. \*\*Administrator Review:\*\* Administrators inspect and approve or reject the proposal.

6\. \*\*Inventory Update:\*\* Approved allocations are committed transactionally.

7\. \*\*Volunteer Synchronisation:\*\* Approved allocations become delivery tasks.

8\. \*\*Delivery Claim:\*\* Volunteers claim available tasks through DynamoDB ClaimLock.

9\. \*\*Delivery Tracking:\*\* Volunteers update the delivery status through pickup and completion.

10\. \*\*Impact Monitoring:\*\* The dashboard displays completed tasks and delivered resource quantities.



\---



\## 🏗️ System Architecture



```mermaid

flowchart TD

&#x20;   A\[React Frontend] --> B\[FastAPI Backend]



&#x20;   B --> C\[WNPE Priority Engine]

&#x20;   B --> D\[Admin Approval Workflow]

&#x20;   B --> E\[Volunteer Delivery API]



&#x20;   C --> F\[FairShare Algorithm]

&#x20;   D --> G\[(SQLite Database)]

&#x20;   E --> H\[(DynamoDB ClaimLock)]



&#x20;   G --> I\[Inventory and Allocation History]

&#x20;   H --> J\[Conditional Delivery Claims]



&#x20;   I --> K\[Delivery Task Synchronisation]

&#x20;   J --> L\[Volunteer Assignment]



&#x20;   K --> M\[Delivery Tracking]

&#x20;   L --> M



&#x20;   M --> N\[Impact Dashboard]

```



\### Technology Stack



\*\*Frontend\*\*

\- React

\- JavaScript

\- CSS

\- Vite



\*\*Backend\*\*

\- Python

\- FastAPI

\- Pydantic

\- SQLite



\*\*Database and Coordination\*\*

\- SQLite for application data, inventory, allocation proposals, and delivery records.

\- Amazon DynamoDB API through DynamoDB Local for conditional volunteer claim locking.

\- Boto3 for DynamoDB integration.



\*\*Development and Testing\*\*

\- Git and GitHub

\- Pytest

\- Node.js and npm

\- Java Runtime for DynamoDB Local



\---



\## 🔐 DynamoDB ClaimLock



One of BlanketRun's important engineering features is its volunteer claim-protection mechanism.



When a volunteer claims a delivery, the backend attempts a DynamoDB conditional write:



```python

ConditionExpression="attribute\_not\_exists(delivery\_id)"

```



This ensures that a claim can only be created when no existing claim record exists for that delivery.



If another volunteer attempts to claim the same delivery, the conditional write fails and the API returns an HTTP 409 Conflict.



\### Claim Workflow



```mermaid

flowchart TD

&#x20;   A\[Volunteer requests delivery claim] --> B\[Check delivery availability]

&#x20;   B --> C\[DynamoDB conditional write]

&#x20;   C --> D{Claim successful?}

&#x20;   D -->|Yes| E\[Update delivery assignment]

&#x20;   D -->|No| F\[Return HTTP 409 Conflict]

&#x20;   E --> G\[Delivery marked CLAIMED]

```



The implementation also attempts compensating lock release if the SQLite update fails after acquiring the DynamoDB lock.



\*Implementation note: SQLite and DynamoDB do not share a distributed transaction. Process failure between the two operations can leave an orphaned lock, so production deployment would require reconciliation.\*



\---



\## 📁 Project Structure



```text

BlanketRun/

│

├── backend/

│   ├── app/

│   │   ├── main.py

│   │   ├── volunteer\_api.py

│   │   │

│   │   ├── services/

│   │   │   ├── database.py

│   │   │   ├── wnpe\_engine.py

│   │   │   └── dynamodb\_claim\_lock.py

│   │   │

│   │   └── tests/

│   │       ├── test\_wnpe.py

│   │       ├── test\_allocation\_api.py

│   │       ├── test\_allocation\_concurrency.py

│   │       ├── test\_admin\_approval.py

│   │       └── test\_dynamodb\_claim\_lock\_integration.py

│   │

│   ├── data/

│   └── requirements.txt

│

├── frontend/

│   ├── src/

│   │   ├── App.jsx

│   │   ├── main.jsx

│   │   └── style.css

│   │

│   ├── index.html

│   └── package.json

│

├── docs/

│   └── WNPE\_DESIGN.md

│

├── aws/

│   └── dynamodb-local/

│       └── (local emulator files; not committed)

│

├── .gitignore

└── README.md

```



\---



\## ⚙️ Getting Started



\### Prerequisites



Install the following:



\- Python 3.13+

\- Node.js and npm

\- Java Runtime

\- Git

\- AWS DynamoDB Local



\### 1. Clone the Repository



```bash

git clone https://github.com/Anirudh-180707/BlanketRun.git

cd BlanketRun

```



\### 2. Set Up the Backend



From the project root:



```powershell

python -m venv .venv

.\\.venv\\Scripts\\Activate.ps1



pip install -r backend\\requirements.txt



$env:PYTHONPATH = "$PWD\\backend"

```



\### 3. Start DynamoDB Local



Download the official DynamoDB Local package from:



https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/DynamoDBLocal.html



Extract the package into:



```text

BlanketRun/aws/dynamodb-local/

```



Start DynamoDB Local in a separate PowerShell window:



```powershell

cd aws\\dynamodb-local



java "-Djava.library.path=./DynamoDBLocal\_lib" -jar DynamoDBLocal.jar -sharedDb -port 8001

```



Keep this terminal running.



The application uses the local DynamoDB endpoint and a table named:



```text

BlanketRun-DeliveryClaims

```



Create the table using the following command from the project root, with the virtual environment activated:



```powershell

python -c "import boto3; d=boto3.client('dynamodb',endpoint\_url='http://localhost:8001',region\_name='ap-south-1',aws\_access\_key\_id='local',aws\_secret\_access\_key='local'); d.create\_table(TableName='BlanketRun-DeliveryClaims',KeySchema=\[{'AttributeName':'delivery\_id','KeyType':'HASH'}],AttributeDefinitions=\[{'AttributeName':'delivery\_id','AttributeType':'S'}],BillingMode='PAY\_PER\_REQUEST'); d.get\_waiter('table\_exists').wait(TableName='BlanketRun-DeliveryClaims'); print('DynamoDB table ready')"

```



\### 4. Start the Backend



From the project root, with `.venv` activated:



```powershell

$env:PYTHONPATH = "$PWD\\backend"



python -m uvicorn app.volunteer\_api:app --reload --port 8000

```



Backend API:



```text

http://127.0.0.1:8000

```



Interactive API documentation:



```text

http://127.0.0.1:8000/docs

```



\### 5. Start the Frontend



Open another PowerShell window:



```powershell

cd BlanketRun\\frontend



npm install

npm run dev

```



Open the local URL printed by Vite in your browser.



\---



\## 🧪 Testing



BlanketRun includes automated tests for its priority engine, fairness scoring, allocation logic, approval workflow, transaction safety, concurrency, and DynamoDB ClaimLock.



Run the backend tests from the project root:



```powershell

.\\.venv\\Scripts\\Activate.ps1



$env:PYTHONPATH = "$PWD\\backend"



python -m pytest .\\backend\\app\\tests -v

```



\*\*Verified development results:\*\*



| Verification | Result |

|---|---|

| Backend automated tests | 32 passed |

| DynamoDB ClaimLock integration test | Passed |

| Frontend production build | Passed |

| Frontend modules transformed | 24 |

| Duplicate volunteer claim | HTTP 409 |

| Successful volunteer claim | HTTP 200 |



Build the frontend for production:



```powershell

cd frontend



npm run build

```



\---



\## 📊 Prototype Demonstration



The development prototype has been tested with synthetic shelter requests and delivery records.



A demonstration allocation distributed:



\- 65 blankets across two shelter delivery tasks.

\- Two volunteers successfully completed their assigned delivery tasks.

\- DynamoDB ClaimLock prevented a competing claim on a separate test delivery.



These are software demonstration records, not verified real-world relief deliveries or beneficiary outcomes.



\---



\## 🔮 Future Enhancements



\- Actual AWS cloud deployment using managed AWS services.

\- Secure volunteer and administrator authentication.

\- Role-based access control.

\- Real-time notifications for urgent shelter requests.

\- Geospatial route optimisation.

\- More complete historical fairness tracking.

\- Automated reconciliation for distributed claim operations.

\- Donor contribution and collection-centre management.

\- Verified beneficiary and impact reporting.

\- Monitoring of actual delivery outcomes.



\---



\## 🔒 Security and Deployment Notes



This repository currently represents a development prototype.



\- DynamoDB Local is used for local integration testing; no deployed AWS DynamoDB infrastructure is included.

\- Volunteer identifiers are currently supplied by API clients and are not authenticated identities.

\- Administrator approval endpoints do not yet implement production-grade authentication.

\- Cross-database coordination requires additional recovery and reconciliation mechanisms before production use.

\- Demonstration records are synthetic and should not be interpreted as actual relief distribution.



Do not use the current prototype to manage real-world relief operations without the necessary security, deployment, validation, and operational safeguards.



\---



\## 👥 Project



\*\*BlanketRun – Intelligent Winter Relief Distribution Network\*\*



Developed for \*\*Winter Hacks 2026\*\*.



\*\*GitHub Repository:\*\*  

https://github.com/Anirudh-180707/BlanketRun



\### Our Vision



A world where winter-relief resources reach the people who need them most, through fair, transparent, and accountable distribution.



\*\*No resource wasted. No need overlooked.\*\*


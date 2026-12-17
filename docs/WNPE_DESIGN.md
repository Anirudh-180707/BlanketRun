
# WNPE – Winter Need Priority Engine

## 1. Overview

WNPE is the core decision-making engine of BlanketRun.

Its purpose is to prioritise winter-relief requests and recommend resource allocations based on urgency, shortage severity, population affected, distribution fairness and delivery feasibility.

The engine is designed to be deterministic, explainable and testable.

## 2. Core Objectives

- Prioritise shelters with critical winter-relief requirements.
- Reduce shortages across multiple shelters.
- Avoid repeatedly favouring the same shelters.
- Consider practical delivery distance.
- Prevent allocations beyond available inventory.
- Generate explanations for every recommendation.
- Maintain a traceable allocation history.

## 3. Input Parameters

Each shelter request contains:

| Parameter | Description |
|---|---|
| shelter_id | Unique shelter identifier |
| urgency | Request urgency from 1 to 5 |
| required_quantity | Total resource requirement |
| available_quantity | Existing usable inventory |
| affected_people | Number of people requiring support |
| previous_allocations | Recent allocations received |
| distance_km | Distance from collection centre |

The engine also receives the available resource quantity.

## 4. Priority Scoring Formula

P = 0.30U + 0.25S + 0.20N + 0.15F + 0.10D

Where:

U = Urgency score
S = Shortage severity score
N = People affected score
F = Fairness score
D = Distance feasibility score

All factors are normalised between 0 and 100.

### 4.1 Urgency Score

Convert urgency levels from 1–5 into a 0–100 scale.

U = ((urgency - 1) / 4) * 100

### 4.2 Shortage Severity

Calculate the unmet resource requirement.

shortage = max(0, required_quantity - available_quantity)

S = (shortage / required_quantity) * 100

If required_quantity is zero, the request is invalid.

### 4.3 People Affected

Normalise the number of people affected against the largest eligible request in the current allocation batch.

N = (affected_people / maximum_affected_people) * 100

### 4.4 Fairness Score

Measure recent allocation support relative to current need.

F = 100 * (1 - min(1, previous_allocations / max(1, required_quantity)))

This is an initial fairness approximation. A later version will account for population served, resource type and historical fulfilment.

### 4.5 Distance Feasibility

For the initial model, use a configurable maximum delivery distance.

D = max(0, 100 * (1 - distance_km / maximum_distance_km))

Requests outside the maximum delivery distance are flagged for manual review rather than automatically rejected.

## 5. Allocation Process

1. Receive shelter requests.
2. Validate the input data.
3. Group requests by resource type.
4. Calculate each shelter's unmet requirement.
5. Calculate the five priority factors.
6. Generate a priority score.
7. Sort eligible requests by priority.
8. Allocate available resources without exceeding unmet demand.
9. Recalculate remaining inventory.
10. Generate an explanation for every allocation.
11. Record the allocation decision.

## 6. Allocation Constraints

- Never allocate more than available inventory.
- Never allocate more than the unmet requirement.
- Never allocate negative quantities.
- Never allocate a resource type that does not match the request.
- Do not silently discard requests that cannot be fulfilled.
- Preserve unallocated quantities for future requests.
- Flag conflicting or invalid records for review.

## 7. Fairness and Protection

The engine should avoid repeatedly favouring shelters that have already received substantial support.

Fairness should be evaluated using recent allocation history and current unmet need.

The engine must also avoid starving smaller shelters simply because larger shelters affect more people.

A minimum-coverage safeguard will be explored in the next iteration.

## 8. Explainability

Each allocation must contain:

- Final priority score.
- Individual factor scores.
- Recommended quantity.
- Available inventory.
- Unmet demand.
- Explanation of the decision.
- Any warnings or constraints.

## 9. Error Handling

The engine must detect:

- Missing shelter identifiers.
- Negative quantities.
- Invalid urgency levels.
- Zero or negative requirements.
- Missing resource types.
- Invalid distances.
- Insufficient inventory.

## 10. Testing Strategy

Test scenarios:

1. One critical shelter and one moderate shelter.
2. Multiple shelters competing for limited blankets.
3. Equal-priority shelters.
4. A shelter with substantial previous allocations.
5. A shelter with a large unmet requirement.
6. Insufficient total inventory.
7. Invalid shelter request.
8. Requests involving different resource types.
9. A shelter beyond the configured delivery distance.
10. Two volunteers attempting to claim the same allocation.

## 11. Future Enhancements

- Minimum-coverage allocation.
- Multi-resource optimisation.
- Dynamic fairness adjustment.
- Delivery route optimisation.
- Historical allocation analytics.
- Allocation simulation and scenario comparison.

## 12. Design Principle

WNPE is a decision-support system.

It recommends allocations using transparent rules. Human administrators retain authority to approve, modify or reject recommendations.

No allocation should be represented as a confirmed delivery until it is actually completed.


import React, { useEffect, useState } from "react";

const API = "http://127.0.0.1:8000";

const emptyRequest = {
    shelter_id: "",
    resource_type: "blankets",
    urgency: 3,
    required_quantity: 50,
    available_quantity: 0,
    affected_people: 30,
    previous_allocations: 0,
    distance_km: 10
};

async function apiRequest(endpoint, options = {}) {
    const response = await fetch(`${API}${endpoint}`, {
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...options.headers
        }
    });

    const data = await response.json();

    if (!response.ok) {
        throw new Error(
            typeof data.detail === "string"
                ? data.detail
                : JSON.stringify(data.detail || data)
        );
    }

    return data;
}

export default function App() {
    const [requests, setRequests] = useState([]);
    const [inventory, setInventory] = useState("0");
    const [inventoryInput, setInventoryInput] = useState("0");
    const [results, setResults] = useState([]);
    const [requestForm, setRequestForm] = useState(emptyRequest);

    const [loading, setLoading] = useState(false);
    const [registering, setRegistering] = useState(false);
    const [updatingInventory, setUpdatingInventory] = useState(false);
    const [refreshing, setRefreshing] = useState(false);

    const [error, setError] = useState("");
    const [success, setSuccess] = useState("");
    const [runId, setRunId] = useState(null);

    async function loadDashboard() {
        setRefreshing(true);

        try {
            const [requestData, inventoryData] = await Promise.all([
                apiRequest("/api/requests"),
                apiRequest("/api/inventory")
            ]);

            setRequests(requestData.requests || []);

            const blanketRecord = (inventoryData.inventory || []).find(
                item => item.resource_type === "blankets"
            );

            const currentQuantity = blanketRecord
                ? blanketRecord.quantity
                : 0;

            setInventory(String(currentQuantity));
            setInventoryInput(String(currentQuantity));
        } catch (err) {
            setError(err.message || "Unable to load dashboard data.");
        } finally {
            setRefreshing(false);
        }
    }

    useEffect(() => {
        loadDashboard();
    }, []);

    function updateRequestForm(event) {
        const { name, value } = event.target;

        setRequestForm(previous => ({
            ...previous,
            [name]: name === "shelter_id" || name === "resource_type"
                ? value
                : Number(value)
        }));
    }

    async function registerRequest(event) {
        event.preventDefault();

        setRegistering(true);
        setError("");
        setSuccess("");
        setResults([]);

        try {
            const payload = {
                ...requestForm,
                shelter_id: requestForm.shelter_id.trim(),
                resource_type: requestForm.resource_type.trim().toLowerCase()
            };

            if (!payload.shelter_id) {
                throw new Error("Please enter a shelter ID.");
            }

            await apiRequest("/api/requests", {
                method: "POST",
                body: JSON.stringify(payload)
            });

            setSuccess(
                `Request for ${payload.shelter_id} registered successfully.`
            );

            setRequestForm(emptyRequest);
            await loadDashboard();
        } catch (err) {
            setError(err.message || "Could not register shelter request.");
        } finally {
            setRegistering(false);
        }
    }

    async function updateInventory(event) {
        event.preventDefault();

        const quantity = Number(inventoryInput);

        if (!Number.isInteger(quantity) || quantity < 0) {
            setError("Inventory must be a non-negative whole number.");
            return;
        }

        setUpdatingInventory(true);
        setError("");
        setSuccess("");

        try {
            await apiRequest("/api/inventory/blankets", {
                method: "PUT",
                body: JSON.stringify({ quantity })
            });

            setInventory(String(quantity));
            setInventoryInput(String(quantity));
            setSuccess(`Central inventory updated to ${quantity} blankets.`);
        } catch (err) {
            setError(err.message || "Could not update inventory.");
        } finally {
            setUpdatingInventory(false);
        }
    }

    async function runAllocation() {
        setLoading(true);
        setError("");
        setSuccess("");
        setResults([]);

        try {
            const data = await apiRequest("/api/allocations/run", {
                method: "POST",
                body: JSON.stringify({
                    max_delivery_distance: 100
                })
            });

            setResults(data.allocations || []);
            setRunId(data.run_id);

            setSuccess(data.message || "Allocation completed successfully.");

            await loadDashboard();
        } catch (err) {
            setError(err.message || "Allocation failed.");
        } finally {
            setLoading(false);
        }
    }

    const totalAllocated = results.reduce(
        (sum, item) => sum + item.allocated_quantity,
        0
    );

    const fullyAllocated = results.filter(
        item => item.status === "FULLY_ALLOCATED"
    ).length;

    const totalShortage = requests.reduce(
        (sum, request) =>
            sum + Math.max(
                0,
                request.required_quantity - request.available_quantity
            ),
        0
    );

    return (
        <div className="app-shell">

            <aside className="sidebar">
                <div className="brand">
                    <div className="brand-icon">B</div>
                    <div>
                        <h2>BlanketRun</h2>
                        <span>WINTER RELIEF NETWORK</span>
                    </div>
                </div>

                <div className="nav-label">WORKSPACE</div>
                <div className="nav-item active">◈ Overview</div>
                <div className="nav-item">▦ Shelter requests</div>
                <div className="nav-item">◧ Inventory</div>
                <div className="nav-item">◎ Allocations</div>

                <div className="sidebar-bottom">
                    <span className="status-dot"></span>
                    WNPE ENGINE
                    <span className="connected">Connected</span>
                </div>
            </aside>

            <main className="main-content">

                <header className="topbar">
                    <div>
                        <span className="eyebrow">
                            DISTRIBUTION CONTROL CENTER
                        </span>
                        <h1>Winter Relief Overview</h1>
                        <p>
                            Monitor needs. Prioritise resources. Deliver impact.
                        </p>
                    </div>

                    <div className="live-status">
                        <span className="status-dot"></span>
                        SYSTEM ONLINE
                    </div>
                </header>

                <section className="welcome-panel">
                    <div>
                        <span className="eyebrow">
                            INTELLIGENT RESOURCE DISTRIBUTION
                        </span>

                        <h2>
                            No resource wasted.
                            <br />
                            No need overlooked.
                        </h2>

                        <p>
                            BlanketRun uses the Winter Need Priority Engine
                            to coordinate winter relief distribution.
                        </p>
                    </div>

                    <div className="welcome-symbol">❄</div>
                </section>

                {error && (
                    <div className="error-message">
                        {error}
                    </div>
                )}

                {success && (
                    <div className="success-message">
                        {success}
                    </div>
                )}

                <section className="stats-grid">

                    <div className="stat-card">
                        <span>REGISTERED SHELTERS</span>
                        <strong>{requests.length}</strong>
                        <small>Live database records</small>
                    </div>

                    <div className="stat-card">
                        <span>AVAILABLE BLANKETS</span>
                        <strong>{inventory}</strong>
                        <small>Central inventory</small>
                    </div>

                    <div className="stat-card">
                        <span>BLANKETS ALLOCATED</span>
                        <strong>{totalAllocated}</strong>
                        <small>Latest allocation run</small>
                    </div>

                    <div className="stat-card">
                        <span>FULLY SUPPORTED</span>
                        <strong>{fullyAllocated}</strong>
                        <small>Latest allocation run</small>
                    </div>

                </section>

                <section className="workspace-grid">

                    <div className="panel">
                        <div className="panel-heading">
                            <div>
                                <span className="eyebrow">LIVE DATABASE</span>
                                <h3>Shelter requests</h3>
                            </div>

                            <span className="count-badge">
                                {requests.length} requests
                            </span>
                        </div>

                        {requests.length === 0 ? (
                            <p>No shelter requests registered yet.</p>
                        ) : (
                            requests.map(request => (
                                <div
                                    className="request-row"
                                    key={request.id}
                                >
                                    <div className="shelter-avatar">
                                        {request.shelter_id.slice(-1)}
                                    </div>

                                    <div className="request-info">
                                        <strong>{request.shelter_id}</strong>
                                        <span>
                                            {request.affected_people} people ·
                                            {" "}Urgency {request.urgency}/5
                                        </span>
                                    </div>

                                    <div className="request-quantity">
                                        <strong>
                                            {Math.max(
                                                0,
                                                request.required_quantity -
                                                request.available_quantity
                                            )}
                                        </strong>
                                        <span>needed</span>
                                    </div>
                                </div>
                            ))
                        )}

                        <small className="demo-note">
                            {refreshing
                                ? "Refreshing database records..."
                                : `Total outstanding shortage: ${totalShortage} blankets`}
                        </small>
                    </div>

                    <div className="panel allocation-panel">
                        <span className="eyebrow">WNPE CONTROL</span>
                        <h3>Run allocation</h3>

                        <p>
                            WNPE reads registered shelter requests and
                            available inventory directly from the database.
                        </p>

                        <label htmlFor="inventoryInput">
                            Central inventory (blankets)
                        </label>

                        <form onSubmit={updateInventory}>
                            <input
                                id="inventoryInput"
                                type="number"
                                min="0"
                                step="1"
                                value={inventoryInput}
                                onChange={event =>
                                    setInventoryInput(event.target.value)
                                }
                            />

                            <button
                                type="submit"
                                disabled={updatingInventory}
                            >
                                {updatingInventory
                                    ? "Updating..."
                                    : "Update inventory"}
                            </button>
                        </form>

                        <button
                            onClick={runAllocation}
                            disabled={loading || refreshing}
                        >
                            {loading
                                ? "Calculating..."
                                : "Run WNPE allocation →"}
                        </button>

                        <small className="demo-note">
                            Synthetic demonstration data. Human review
                            required before real distribution.
                        </small>
                    </div>

                </section>

                <section className="panel">
                    <div className="panel-heading">
                        <div>
                            <span className="eyebrow">NEW INPUT</span>
                            <h3>Register shelter request</h3>
                        </div>
                    </div>

                    <form onSubmit={registerRequest}>
                        <div className="stats-grid">

                            <div>
                                <label htmlFor="shelterId">Shelter ID</label>
                                <input
                                    id="shelterId"
                                    name="shelter_id"
                                    value={requestForm.shelter_id}
                                    onChange={updateRequestForm}
                                    placeholder="SHELTER-004"
                                    required
                                />
                            </div>

                            <div>
                                <label htmlFor="resourceType">Resource type</label>
                                <input
                                    id="resourceType"
                                    name="resource_type"
                                    value={requestForm.resource_type}
                                    onChange={updateRequestForm}
                                    required
                                />
                            </div>

                            <div>
                                <label htmlFor="urgency">Urgency (1–5)</label>
                                <input
                                    id="urgency"
                                    name="urgency"
                                    type="number"
                                    min="1"
                                    max="5"
                                    value={requestForm.urgency}
                                    onChange={updateRequestForm}
                                    required
                                />
                            </div>

                            <div>
                                <label htmlFor="requiredQuantity">
                                    Required quantity
                                </label>
                                <input
                                    id="requiredQuantity"
                                    name="required_quantity"
                                    type="number"
                                    min="1"
                                    value={requestForm.required_quantity}
                                    onChange={updateRequestForm}
                                    required
                                />
                            </div>

                            <div>
                                <label htmlFor="availableQuantity">
                                    Already available
                                </label>
                                <input
                                    id="availableQuantity"
                                    name="available_quantity"
                                    type="number"
                                    min="0"
                                    value={requestForm.available_quantity}
                                    onChange={updateRequestForm}
                                    required
                                />
                            </div>

                            <div>
                                <label htmlFor="affectedPeople">
                                    People affected
                                </label>
                                <input
                                    id="affectedPeople"
                                    name="affected_people"
                                    type="number"
                                    min="1"
                                    value={requestForm.affected_people}
                                    onChange={updateRequestForm}
                                    required
                                />
                            </div>

                            <div>
                                <label htmlFor="previousAllocations">
                                    Previous allocations
                                </label>
                                <input
                                    id="previousAllocations"
                                    name="previous_allocations"
                                    type="number"
                                    min="0"
                                    value={requestForm.previous_allocations}
                                    onChange={updateRequestForm}
                                    required
                                />
                            </div>

                            <div>
                                <label htmlFor="distanceKm">
                                    Distance (km)
                                </label>
                                <input
                                    id="distanceKm"
                                    name="distance_km"
                                    type="number"
                                    min="0"
                                    step="0.1"
                                    value={requestForm.distance_km}
                                    onChange={updateRequestForm}
                                    required
                                />
                            </div>

                        </div>

                        <button
                            type="submit"
                            disabled={registering}
                        >
                            {registering
                                ? "Registering..."
                                : "Register shelter request"}
                        </button>
                    </form>
                </section>

                {results.length > 0 && (
                    <section className="panel results-panel">

                        <div className="panel-heading">
                            <div>
                                <span className="eyebrow">
                                    ENGINE OUTPUT · RUN #{runId}
                                </span>
                                <h3>Allocation results</h3>
                            </div>

                            <span className="count-badge">
                                Completed
                            </span>
                        </div>

                        <div className="table-wrapper">
                            <table>
                                <thead>
                                    <tr>
                                        <th>SHELTER</th>
                                        <th>PRIORITY</th>
                                        <th>ALLOCATED</th>
                                        <th>REMAINING NEED</th>
                                        <th>STATUS</th>
                                    </tr>
                                </thead>

                                <tbody>
                                    {results.map(item => (
                                        <tr key={item.shelter_id}>
                                            <td>{item.shelter_id}</td>

                                            <td>
                                                {item.priority_score === null
                                                    ? "Manual review"
                                                    : `${item.priority_score}/100`}
                                            </td>

                                            <td>{item.allocated_quantity}</td>
                                            <td>{item.remaining_shortage}</td>

                                            <td>
                                                <span
                                                    className={`result-status ${item.status.toLowerCase()}`}
                                                >
                                                    {item.status.replaceAll(
                                                        "_",
                                                        " "
                                                    )}
                                                </span>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>

                        <div className="explanations">
                            <h4>Decision explanations</h4>

                            {results.map(item => (
                                <p key={item.shelter_id}>
                                    <strong>{item.shelter_id}:</strong>{" "}
                                    {item.explanation}
                                </p>
                            ))}
                        </div>

                    </section>
                )}

                <div>
                    <button
                        type="button"
                        onClick={loadDashboard}
                        disabled={refreshing}
                    >
                        {refreshing ? "Refreshing..." : "Refresh dashboard"}
                    </button>
                </div>

                <footer>
                    BLANKETRUN · WINTER NEED PRIORITY ENGINE · LIVE DATABASE
                </footer>

            </main>
        </div>
    );
}


import React, { useCallback, useEffect, useState } from "react";
import "./style.css";

const API = (
    import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"
).replace(/\/$/, "");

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

function formatStatus(status = "") {
    return status.replaceAll("_", " ");
}

function StatusBadge({ status }) {
    return (
        <span className={`status-badge ${status.toLowerCase()}`}>
            {formatStatus(status)}
        </span>
    );
}

function StatCard({ label, value, detail }) {
    return (
        <div className="stat-card">
            <span>{label}</span>
            <strong>{value}</strong>
            <small>{detail}</small>
        </div>
    );
}

export default function App() {
    const [activePage, setActivePage] = useState("overview");

    // Admin state
    const [requests, setRequests] = useState([]);
    const [inventory, setInventory] = useState("0");
    const [inventoryInput, setInventoryInput] = useState("0");
    const [proposals, setProposals] = useState([]);
    const [history, setHistory] = useState([]);
    const [requestForm, setRequestForm] = useState(emptyRequest);
    const [decisionNote, setDecisionNote] = useState("");
    const [expandedProposal, setExpandedProposal] = useState(null);

    // Volunteer state
    const [deliveries, setDeliveries] = useState([]);
    const [deliverySummary, setDeliverySummary] = useState({});
    const [volunteerId, setVolunteerId] = useState("VOL-003");
    const [volunteerName, setVolunteerName] = useState("");
    const [volunteerPhone, setVolunteerPhone] = useState("");
    const [deliveryNotes, setDeliveryNotes] = useState({});
    const [deliveryFilter, setDeliveryFilter] = useState("ALL");

    // Loading state
    const [refreshing, setRefreshing] = useState(false);
    const [registering, setRegistering] = useState(false);
    const [updatingInventory, setUpdatingInventory] = useState(false);
    const [generating, setGenerating] = useState(false);
    const [decidingProposalId, setDecidingProposalId] = useState(null);
    const [claimingId, setClaimingId] = useState(null);
    const [updatingDeliveryId, setUpdatingDeliveryId] = useState(null);

    const [error, setError] = useState("");
    const [success, setSuccess] = useState("");

    const loadDashboard = useCallback(async () => {
        setRefreshing(true);
        setError("");

        try {
            const [
                requestData,
                inventoryData,
                proposalData,
                historyData
            ] = await Promise.all([
                apiRequest("/api/requests"),
                apiRequest("/api/inventory"),
                apiRequest("/api/allocations/proposals"),
                apiRequest("/api/allocations/history")
            ]);

            setRequests(requestData.requests || []);
            setProposals(proposalData.proposals || []);
            setHistory(historyData.history || []);

            const blanketRecord = (inventoryData.inventory || []).find(
                item => item.resource_type === "blankets"
            );

            const quantity = blanketRecord
                ? blanketRecord.quantity
                : 0;

            setInventory(String(quantity));
            setInventoryInput(String(quantity));
        } catch (err) {
            setError(err.message || "Unable to load admin dashboard.");
        } finally {
            setRefreshing(false);
        }
    }, []);

    const loadDeliveries = useCallback(async () => {
        try {
            const [deliveryData, summaryData] = await Promise.all([
                apiRequest("/api/deliveries"),
                apiRequest("/api/delivery-summary")
            ]);

            setDeliveries(deliveryData.deliveries || []);
            setDeliverySummary(summaryData.summary || {});
        } catch (err) {
            setError(err.message || "Unable to load delivery records.");
        }
    }, []);

    const refreshAll = useCallback(async () => {
        await Promise.all([
            loadDashboard(),
            loadDeliveries()
        ]);
    }, [loadDashboard, loadDeliveries]);

    useEffect(() => {
        refreshAll();
    }, [refreshAll]);

    // =====================================================
    // ADMIN ACTIONS
    // =====================================================

    function updateRequestForm(event) {
        const { name, value } = event.target;

        setRequestForm(previous => ({
            ...previous,
            [name]:
                name === "shelter_id" || name === "resource_type"
                    ? value
                    : Number(value)
        }));
    }

    async function registerRequest(event) {
        event.preventDefault();
        setRegistering(true);
        setError("");
        setSuccess("");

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

            setSuccess(`Request for ${payload.shelter_id} registered.`);
            setRequestForm(emptyRequest);
            await loadDashboard();
        } catch (err) {
            setError(err.message);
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

            setSuccess(`Central inventory updated to ${quantity} blankets.`);
            await loadDashboard();
        } catch (err) {
            setError(err.message);
        } finally {
            setUpdatingInventory(false);
        }
    }

    async function generateProposal() {
        setGenerating(true);
        setError("");
        setSuccess("");

        try {
            const data = await apiRequest("/api/allocations/proposals", {
                method: "POST",
                body: JSON.stringify({
                    max_delivery_distance: 100
                })
            });

            setSuccess(
                `Proposal #${data.proposal_id} generated. ` +
                `${data.proposed_quantity} units recommended.`
            );

            setExpandedProposal(data.proposal_id);
            await loadDashboard();
        } catch (err) {
            setError(err.message);
        } finally {
            setGenerating(false);
        }
    }

    async function decideProposal(proposalId, decision) {
        const confirmed = window.confirm(
            decision === "approve"
                ? `Approve proposal #${proposalId}? Inventory will be deducted.`
                : `Reject proposal #${proposalId}?`
        );

        if (!confirmed) return;

        setDecidingProposalId(proposalId);
        setError("");
        setSuccess("");

        try {
            const data = await apiRequest(
                `/api/allocations/proposals/${proposalId}/${decision}`,
                {
                    method: "POST",
                    body: JSON.stringify({
                        note: decisionNote.trim() ||
                            `Proposal ${decision}d through BlanketRun.`
                    })
                }
            );

            setSuccess(data.message);
            setDecisionNote("");
            await loadDashboard();
        } catch (err) {
            setError(err.message);
        } finally {
            setDecidingProposalId(null);
        }
    }

    // =====================================================
    // VOLUNTEER ACTIONS
    // =====================================================

    async function syncDeliveries() {
        setError("");
        setSuccess("");

        try {
            const data = await apiRequest("/api/deliveries/sync", {
                method: "POST"
            });

            setSuccess(
                `Synchronization complete. ${data.new_delivery_tasks} ` +
                `new tasks created. Total: ${data.total_delivery_tasks}.`
            );

            await loadDeliveries();
        } catch (err) {
            setError(err.message);
        }
    }

    async function claimDelivery(deliveryId) {
        if (!volunteerId.trim() || !volunteerName.trim()) {
            setError("Enter your volunteer ID and name before claiming.");
            return;
        }

        const confirmed = window.confirm(
            `Claim delivery #${deliveryId} for ${volunteerName}?`
        );

        if (!confirmed) return;

        setClaimingId(deliveryId);
        setError("");
        setSuccess("");

        try {
            const data = await apiRequest(
                `/api/deliveries/${deliveryId}/claim`,
                {
                    method: "POST",
                    body: JSON.stringify({
                        volunteer_id: volunteerId.trim(),
                        volunteer_name: volunteerName.trim(),
                        volunteer_phone: volunteerPhone.trim()
                    })
                }
            );

            setSuccess(data.message);
            await loadDeliveries();
        } catch (err) {
            setError(err.message);
        } finally {
            setClaimingId(null);
        }
    }

    async function updateDeliveryStatus(delivery, nextStatus) {
        const note = (
            deliveryNotes[delivery.id] || ""
        ).trim();

        if (!note) {
            setError("Please enter a delivery note before updating status.");
            return;
        }

        const actionText = nextStatus === "IN_TRANSIT"
            ? "confirm pickup"
            : "confirm delivery";

        if (!window.confirm(`Are you sure you want to ${actionText}?`)) {
            return;
        }

        setUpdatingDeliveryId(delivery.id);
        setError("");
        setSuccess("");

        try {
            const data = await apiRequest(
                `/api/deliveries/${delivery.id}/status`,
                {
                    method: "POST",
                    body: JSON.stringify({
                        volunteer_id: volunteerId.trim(),
                        status: nextStatus,
                        note
                    })
                }
            );

            setSuccess(data.message);

            setDeliveryNotes(previous => ({
                ...previous,
                [delivery.id]: ""
            }));

            await loadDeliveries();
        } catch (err) {
            setError(err.message);
        } finally {
            setUpdatingDeliveryId(null);
        }
    }

    // =====================================================
    // DERIVED DATA
    // =====================================================

    const totalShortage = requests
        .filter(request => request.resource_type === "blankets")
        .reduce(
            (sum, request) =>
                sum + Math.max(
                    0,
                    request.required_quantity - request.available_quantity
                ),
            0
        );

    const pendingProposals = proposals.filter(
        proposal => proposal.status === "PENDING"
    );

    const totalAllocated = history.reduce(
        (sum, item) => sum + Number(item.run.total_allocated || 0),
        0
    );

    const visibleDeliveries = deliveries.filter(delivery => {
        if (deliveryFilter === "ALL") return true;
        return delivery.status === deliveryFilter;
    });

    const assignedDeliveries = deliveries.filter(
        delivery => delivery.volunteer_id === volunteerId.trim()
    );

    // =====================================================
    // SHARED LAYOUT
    // =====================================================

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

                <button
                    className={`nav-item ${activePage === "overview" ? "active" : ""}`}
                    onClick={() => setActivePage("overview")}
                >
                    <span>◈</span> Overview
                </button>

                <button
                    className={`nav-item ${activePage === "admin" ? "active" : ""}`}
                    onClick={() => setActivePage("admin")}
                >
                    <span>▦</span> Admin control
                </button>

                <button
                    className={`nav-item ${activePage === "volunteer" ? "active" : ""}`}
                    onClick={() => setActivePage("volunteer")}
                >
                    <span>♧</span> Volunteer workspace
                </button>

                <button
                    className={`nav-item ${activePage === "history" ? "active" : ""}`}
                    onClick={() => setActivePage("history")}
                >
                    <span>◷</span> Allocation history
                </button>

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
                            WINTER RELIEF DISTRIBUTION NETWORK
                        </span>

                        <h1>
                            {activePage === "volunteer"
                                ? "Volunteer Workspace"
                                : activePage === "admin"
                                    ? "Admin Control Center"
                                    : activePage === "history"
                                        ? "Allocation History"
                                        : "Winter Relief Overview"}
                        </h1>

                        <p>
                            Monitor needs. Prioritise resources. Deliver impact.
                        </p>
                    </div>

                    <div className="topbar-actions">
                        <button
                            className="secondary-button"
                            onClick={refreshAll}
                            disabled={refreshing}
                        >
                            {refreshing ? "Refreshing..." : "↻ Refresh"}
                        </button>

                        <div className="live-status">
                            <span className="status-dot"></span>
                            SYSTEM ONLINE
                        </div>
                    </div>
                </header>

                {error && (
                    <div className="alert error-message">
                        <strong>Something went wrong</strong>
                        <span>{error}</span>
                        <button onClick={() => setError("")}>×</button>
                    </div>
                )}

                {success && (
                    <div className="alert success-message">
                        <strong>Success</strong>
                        <span>{success}</span>
                        <button onClick={() => setSuccess("")}>×</button>
                    </div>
                )}

                {/* =================================================
                    OVERVIEW PAGE
                ================================================= */}

                {activePage === "overview" && (
                    <>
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
                                    BlanketRun uses the Winter Need Priority
                                    Engine to coordinate winter relief
                                    distribution with human-reviewed
                                    allocation decisions and volunteer
                                    delivery tracking.
                                </p>

                                <button
                                    className="primary-button"
                                    onClick={() => setActivePage("volunteer")}
                                >
                                    Open volunteer workspace →
                                </button>
                            </div>

                            <div className="welcome-symbol">BR</div>
                        </section>

                        <section className="stats-grid">
                            <StatCard
                                label="REGISTERED SHELTERS"
                                value={requests.length}
                                detail="Live database records"
                            />

                            <StatCard
                                label="AVAILABLE BLANKETS"
                                value={inventory}
                                detail="Central inventory"
                            />

                            <StatCard
                                label="TOTAL ALLOCATED"
                                value={totalAllocated}
                                detail="Recorded across allocation runs"
                            />

                            <StatCard
                                label="PENDING APPROVALS"
                                value={pendingProposals.length}
                                detail="Awaiting operator decision"
                            />
                        </section>

                        <section className="stats-grid delivery-stats">
                            <StatCard
                                label="DELIVERY TASKS"
                                value={deliverySummary.TOTAL || 0}
                                detail="Generated from approved allocations"
                            />

                            <StatCard
                                label="DELIVERED"
                                value={deliverySummary.DELIVERED || 0}
                                detail="Completed delivery tasks"
                            />

                            <StatCard
                                label="IN TRANSIT"
                                value={deliverySummary.IN_TRANSIT || 0}
                                detail="Currently on the way"
                            />

                            <StatCard
                                label="BLANKETS DELIVERED"
                                value={deliverySummary.DELIVERED_QUANTITY || 0}
                                detail="Confirmed delivered quantity"
                            />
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
                                        <div className="request-row" key={request.id}>
                                            <div className="shelter-avatar">
                                                {request.shelter_id.slice(-1)}
                                            </div>

                                            <div className="request-info">
                                                <strong>{request.shelter_id}</strong>
                                                <span>
                                                    {request.resource_type} ·
                                                    {" "}{request.affected_people} people ·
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
                                    Outstanding blanket shortage: {totalShortage}
                                </small>
                            </div>

                            <div className="panel">
                                <span className="eyebrow">DELIVERY NETWORK</span>
                                <h3>Volunteer operations</h3>

                                <p className="muted">
                                    Track available tasks, volunteer assignments
                                    and completed winter relief deliveries.
                                </p>

                                <div className="delivery-mini-stats">
                                    <div>
                                        <strong>
                                            {deliverySummary.AVAILABLE || 0}
                                        </strong>
                                        <span>Available</span>
                                    </div>

                                    <div>
                                        <strong>
                                            {deliverySummary.DELIVERED || 0}
                                        </strong>
                                        <span>Delivered</span>
                                    </div>
                                </div>

                                <button
                                    className="primary-button full-button"
                                    onClick={() => setActivePage("volunteer")}
                                >
                                    Manage deliveries →
                                </button>
                            </div>
                        </section>
                    </>
                )}

                {/* =================================================
                    ADMIN PAGE
                ================================================= */}

                {activePage === "admin" && (
                    <>
                        <section className="panel">
                            <div className="panel-heading">
                                <div>
                                    <span className="eyebrow">WNPE CONTROL</span>
                                    <h3>Inventory and proposal generation</h3>
                                </div>
                            </div>

                            <form onSubmit={updateInventory} className="inventory-form">
                                <div>
                                    <label htmlFor="inventoryInput">
                                        Central inventory (blankets)
                                    </label>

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
                                </div>

                                <button
                                    className="secondary-button"
                                    type="submit"
                                    disabled={updatingInventory}
                                >
                                    {updatingInventory
                                        ? "Updating..."
                                        : "Update inventory"}
                                </button>

                                <button
                                    className="primary-button"
                                    type="button"
                                    onClick={generateProposal}
                                    disabled={generating || refreshing}
                                >
                                    {generating
                                        ? "Generating..."
                                        : "Generate WNPE proposal"}
                                </button>
                            </form>

                            <small className="demo-note">
                                Inventory remains unchanged until a proposal
                                is approved.
                            </small>
                        </section>

                        <section className="panel">
                            <div className="panel-heading">
                                <div>
                                    <span className="eyebrow">ADMIN CONTROL CENTER</span>
                                    <h3>Allocation proposals</h3>
                                </div>

                                <span className="count-badge">
                                    {pendingProposals.length} pending
                                </span>
                            </div>

                            {proposals.length === 0 ? (
                                <p>No proposals generated yet.</p>
                            ) : (
                                proposals.map(proposal => {
                                    const expanded =
                                        expandedProposal === proposal.id;

                                    return (
                                        <div className="proposal-card" key={proposal.id}>
                                            <div className="panel-heading">
                                                <div>
                                                    <span className="eyebrow">
                                                        PROPOSAL #{proposal.id}
                                                    </span>

                                                    <h3>
                                                        {proposal.proposed_quantity}
                                                        {" "}units recommended
                                                    </h3>

                                                    <small>
                                                        {proposal.total_shelters}
                                                        {" "}shelters evaluated
                                                    </small>
                                                </div>

                                                <StatusBadge status={proposal.status} />
                                            </div>

                                            <button
                                                className="secondary-button"
                                                onClick={() =>
                                                    setExpandedProposal(
                                                        expanded ? null : proposal.id
                                                    )
                                                }
                                            >
                                                {expanded
                                                    ? "Hide recommendation"
                                                    : "Review recommendation"}
                                            </button>

                                            {expanded && (
                                                <div className="proposal-details">
                                                    <div className="table-wrapper">
                                                        <table>
                                                            <thead>
                                                                <tr>
                                                                    <th>SHELTER</th>
                                                                    <th>RESOURCE</th>
                                                                    <th>PRIORITY</th>
                                                                    <th>SHORTAGE</th>
                                                                    <th>PROPOSED</th>
                                                                    <th>STATUS</th>
                                                                </tr>
                                                            </thead>

                                                            <tbody>
                                                                {(proposal.allocations || []).map(
                                                                    (item, index) => (
                                                                        <tr
                                                                            key={`${proposal.id}-${index}`}
                                                                        >
                                                                            <td>{item.shelter_id}</td>
                                                                            <td>{item.resource_type}</td>
                                                                            <td>{item.priority_score}</td>
                                                                            <td>{item.requested_shortage}</td>
                                                                            <td>{item.allocated_quantity}</td>
                                                                            <td>
                                                                                {formatStatus(item.status)}
                                                                            </td>
                                                                        </tr>
                                                                    )
                                                                )}
                                                            </tbody>
                                                        </table>
                                                    </div>

                                                    <div className="explanations">
                                                        <h4>WNPE explanations</h4>

                                                        {(proposal.allocations || []).map(
                                                            (item, index) => (
                                                                <p key={index}>
                                                                    <strong>{item.shelter_id}:</strong>
                                                                    {" "}{item.explanation}
                                                                </p>
                                                            )
                                                        )}
                                                    </div>

                                                    {proposal.status === "PENDING" && (
                                                        <div className="decision-panel">
                                                            <label
                                                                htmlFor={`note-${proposal.id}`}
                                                            >
                                                                Decision note
                                                            </label>

                                                            <textarea
                                                                id={`note-${proposal.id}`}
                                                                value={decisionNote}
                                                                onChange={event =>
                                                                    setDecisionNote(
                                                                        event.target.value
                                                                    )
                                                                }
                                                                placeholder="Reason for your decision..."
                                                                rows="3"
                                                            />

                                                            <div className="button-row">
                                                                <button
                                                                    className="primary-button"
                                                                    onClick={() =>
                                                                        decideProposal(
                                                                            proposal.id,
                                                                            "approve"
                                                                        )
                                                                    }
                                                                    disabled={
                                                                        decidingProposalId !== null
                                                                    }
                                                                >
                                                                    Approve proposal
                                                                </button>

                                                                <button
                                                                    className="danger-button"
                                                                    onClick={() =>
                                                                        decideProposal(
                                                                            proposal.id,
                                                                            "reject"
                                                                        )
                                                                    }
                                                                    disabled={
                                                                        decidingProposalId !== null
                                                                    }
                                                                >
                                                                    Reject proposal
                                                                </button>
                                                            </div>
                                                        </div>
                                                    )}

                                                    {proposal.status !== "PENDING" && (
                                                        <p className="demo-note">
                                                            Decision note:{" "}
                                                            {proposal.decision_note ||
                                                                "No note supplied."}
                                                        </p>
                                                    )}
                                                </div>
                                            )}
                                        </div>
                                    );
                                })
                            )}
                        </section>

                        <section className="panel">
                            <span className="eyebrow">NEW INPUT</span>
                            <h3>Register shelter request</h3>

                            <form onSubmit={registerRequest}>
                                <div className="form-grid">
                                    <div>
                                        <label>Shelter ID</label>
                                        <input
                                            name="shelter_id"
                                            value={requestForm.shelter_id}
                                            onChange={updateRequestForm}
                                            placeholder="SHELTER-004"
                                            required
                                        />
                                    </div>

                                    <div>
                                        <label>Resource type</label>
                                        <input
                                            name="resource_type"
                                            value={requestForm.resource_type}
                                            onChange={updateRequestForm}
                                            required
                                        />
                                    </div>

                                    <div>
                                        <label>Urgency (1–5)</label>
                                        <input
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
                                        <label>Required quantity</label>
                                        <input
                                            name="required_quantity"
                                            type="number"
                                            min="1"
                                            value={requestForm.required_quantity}
                                            onChange={updateRequestForm}
                                            required
                                        />
                                    </div>

                                    <div>
                                        <label>Already available</label>
                                        <input
                                            name="available_quantity"
                                            type="number"
                                            min="0"
                                            value={requestForm.available_quantity}
                                            onChange={updateRequestForm}
                                            required
                                        />
                                    </div>

                                    <div>
                                        <label>People affected</label>
                                        <input
                                            name="affected_people"
                                            type="number"
                                            min="1"
                                            value={requestForm.affected_people}
                                            onChange={updateRequestForm}
                                            required
                                        />
                                    </div>

                                    <div>
                                        <label>Previous allocations</label>
                                        <input
                                            name="previous_allocations"
                                            type="number"
                                            min="0"
                                            value={requestForm.previous_allocations}
                                            onChange={updateRequestForm}
                                            required
                                        />
                                    </div>

                                    <div>
                                        <label>Distance (km)</label>
                                        <input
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
                                    className="primary-button"
                                    type="submit"
                                    disabled={registering}
                                >
                                    {registering
                                        ? "Registering..."
                                        : "Register shelter request"}
                                </button>
                            </form>
                        </section>
                    </>
                )}

                {/* =================================================
                    VOLUNTEER PAGE
                ================================================= */}

                {activePage === "volunteer" && (
                    <>
                        <section className="welcome-panel volunteer-welcome">
                            <div>
                                <span className="eyebrow">
                                    COMMUNITY DELIVERY NETWORK
                                </span>

                                <h2>
                                    Every delivery
                                    <br />
                                    makes a difference.
                                </h2>

                                <p>
                                    Claim an available relief task, collect
                                    allocated resources and confirm delivery
                                    to the assigned shelter.
                                </p>
                            </div>

                            <div className="welcome-symbol">♧</div>
                        </section>

                        <section className="panel volunteer-profile">
                            <div>
                                <span className="eyebrow">VOLUNTEER IDENTITY</span>
                                <h3>Your volunteer profile</h3>
                                <p className="muted">
                                    Enter your details to claim and update tasks.
                                </p>
                            </div>

                            <div className="form-grid volunteer-form">
                                <div>
                                    <label>Volunteer ID</label>
                                    <input
                                        value={volunteerId}
                                        onChange={event =>
                                            setVolunteerId(event.target.value)
                                        }
                                        placeholder="VOL-003"
                                    />
                                </div>

                                <div>
                                    <label>Full name</label>
                                    <input
                                        value={volunteerName}
                                        onChange={event =>
                                            setVolunteerName(event.target.value)
                                        }
                                        placeholder="Your name"
                                    />
                                </div>

                                <div>
                                    <label>Phone number</label>
                                    <input
                                        value={volunteerPhone}
                                        onChange={event =>
                                            setVolunteerPhone(event.target.value)
                                        }
                                        placeholder="Your phone number"
                                    />
                                </div>
                            </div>
                        </section>

                        <section className="stats-grid">
                            <StatCard
                                label="AVAILABLE TASKS"
                                value={deliverySummary.AVAILABLE || 0}
                                detail="Ready to be claimed"
                            />

                            <StatCard
                                label="CLAIMED"
                                value={deliverySummary.CLAIMED || 0}
                                detail="Awaiting pickup"
                            />

                            <StatCard
                                label="IN TRANSIT"
                                value={deliverySummary.IN_TRANSIT || 0}
                                detail="Currently being delivered"
                            />

                            <StatCard
                                label="DELIVERED"
                                value={deliverySummary.DELIVERED || 0}
                                detail="Successfully completed"
                            />
                        </section>

                        <section className="panel">
                            <div className="panel-heading">
                                <div>
                                    <span className="eyebrow">VOLUNTEER OPERATIONS</span>
                                    <h3>Delivery assignments</h3>
                                </div>

                                <button
                                    className="secondary-button"
                                    onClick={syncDeliveries}
                                >
                                    ↻ Sync approved allocations
                                </button>
                            </div>

                            <div className="filter-row">
                                {["ALL", "AVAILABLE", "CLAIMED", "IN_TRANSIT", "DELIVERED"].map(
                                    status => (
                                        <button
                                            key={status}
                                            className={
                                                deliveryFilter === status
                                                    ? "filter-button selected"
                                                    : "filter-button"
                                            }
                                            onClick={() => setDeliveryFilter(status)}
                                        >
                                            {formatStatus(status)}
                                        </button>
                                    )
                                )}
                            </div>

                            {visibleDeliveries.length === 0 ? (
                                <div className="empty-state">
                                    <div>◇</div>
                                    <h3>No delivery tasks found</h3>
                                    <p>
                                        Try another filter or synchronize
                                        approved allocations.
                                    </p>
                                </div>
                            ) : (
                                <div className="delivery-grid">
                                    {visibleDeliveries.map(delivery => {
                                        const isAssigned =
                                            delivery.volunteer_id === volunteerId.trim();

                                        const canClaim =
                                            delivery.status === "AVAILABLE";

                                        const canPickup =
                                            delivery.status === "CLAIMED" &&
                                            isAssigned;

                                        const canComplete =
                                            delivery.status === "IN_TRANSIT" &&
                                            isAssigned;

                                        return (
                                            <article
                                                className="delivery-card"
                                                key={delivery.id}
                                            >
                                                <div className="delivery-card-top">
                                                    <span className="delivery-id">
                                                        DELIVERY #{delivery.id}
                                                    </span>

                                                    <StatusBadge
                                                        status={delivery.status}
                                                    />
                                                </div>

                                                <h3>{delivery.shelter_id}</h3>

                                                <p className="muted">
                                                    Approved resource allocation
                                                </p>

                                                <div className="delivery-quantity">
                                                    <strong>{delivery.quantity}</strong>
                                                    <span>
                                                        {delivery.resource_type}
                                                    </span>
                                                </div>

                                                <div className="delivery-details">
                                                    <div>
                                                        <span>AFFECTED PEOPLE</span>
                                                        <strong>
                                                            {delivery.affected_people}
                                                        </strong>
                                                    </div>

                                                    <div>
                                                        <span>ALLOCATION RUN</span>
                                                        <strong>
                                                            #{delivery.allocation_run_id}
                                                        </strong>
                                                    </div>
                                                </div>

                                                {delivery.volunteer_name && (
                                                    <div className="assigned-volunteer">
                                                        <span>ASSIGNED VOLUNTEER</span>
                                                        <strong>
                                                            {delivery.volunteer_name}
                                                        </strong>
                                                        <small>
                                                            {delivery.volunteer_id}
                                                        </small>
                                                    </div>
                                                )}

                                                <div className="timeline">
                                                    <div className={
                                                        delivery.claimed_at
                                                            ? "timeline-step done"
                                                            : "timeline-step"
                                                    }>
                                                        <span />
                                                        Claimed
                                                    </div>

                                                    <div className={
                                                        delivery.picked_up_at
                                                            ? "timeline-step done"
                                                            : "timeline-step"
                                                    }>
                                                        <span />
                                                        Picked up
                                                    </div>

                                                    <div className={
                                                        delivery.delivered_at
                                                            ? "timeline-step done"
                                                            : "timeline-step"
                                                    }>
                                                        <span />
                                                        Delivered
                                                    </div>
                                                </div>

                                                {delivery.delivery_note && (
                                                    <p className="delivery-note">
                                                        {delivery.delivery_note}
                                                    </p>
                                                )}

                                                {canClaim && (
                                                    <button
                                                        className="primary-button full-button"
                                                        onClick={() =>
                                                            claimDelivery(delivery.id)
                                                        }
                                                        disabled={
                                                            claimingId !== null
                                                        }
                                                    >
                                                        {claimingId === delivery.id
                                                            ? "Claiming..."
                                                            : "Claim this delivery"}
                                                    </button>
                                                )}

                                                {(canPickup || canComplete) && (
                                                    <div className="delivery-action">
                                                        <label>
                                                            Delivery update note
                                                        </label>

                                                        <textarea
                                                            rows="3"
                                                            value={
                                                                deliveryNotes[delivery.id] || ""
                                                            }
                                                            onChange={event =>
                                                                setDeliveryNotes(previous => ({
                                                                    ...previous,
                                                                    [delivery.id]: event.target.value
                                                                }))
                                                            }
                                                            placeholder={
                                                                canPickup
                                                                    ? "Describe the pickup..."
                                                                    : "Describe the completed delivery..."
                                                            }
                                                        />

                                                        <button
                                                            className="primary-button full-button"
                                                            onClick={() =>
                                                                updateDeliveryStatus(
                                                                    delivery,
                                                                    canPickup
                                                                        ? "IN_TRANSIT"
                                                                        : "DELIVERED"
                                                                )
                                                            }
                                                            disabled={
                                                                updatingDeliveryId !== null
                                                            }
                                                        >
                                                            {updatingDeliveryId === delivery.id
                                                                ? "Updating..."
                                                                : canPickup
                                                                    ? "Confirm pickup"
                                                                    : "Mark as delivered"}
                                                        </button>
                                                    </div>
                                                )}

                                                {delivery.status === "DELIVERED" && (
                                                    <div className="completed-message">
                                                        ✓ Delivery completed
                                                    </div>
                                                )}

                                                {delivery.status !== "AVAILABLE" &&
                                                    !isAssigned &&
                                                    delivery.status !== "DELIVERED" && (
                                                        <p className="muted">
                                                            Assigned to another volunteer.
                                                        </p>
                                                    )}
                                            </article>
                                        );
                                    })}
                                </div>
                            )}
                        </section>

                        <section className="panel">
                            <span className="eyebrow">MY CONTRIBUTION</span>
                            <h3>My delivery assignments</h3>

                            <p className="muted">
                                Tasks currently associated with volunteer ID:
                                {" "}<strong>{volunteerId || "Not entered"}</strong>
                            </p>

                            <div className="delivery-mini-stats">
                                <div>
                                    <strong>{assignedDeliveries.length}</strong>
                                    <span>Assigned tasks</span>
                                </div>

                                <div>
                                    <strong>
                                        {assignedDeliveries
                                            .filter(item => item.status === "DELIVERED")
                                            .length}
                                    </strong>
                                    <span>Completed tasks</span>
                                </div>

                                <div>
                                    <strong>
                                        {assignedDeliveries.reduce(
                                            (sum, item) =>
                                                sum +
                                                (item.status === "DELIVERED"
                                                    ? item.quantity
                                                    : 0),
                                            0
                                        )}
                                    </strong>
                                    <span>Delivered units</span>
                                </div>
                            </div>
                        </section>
                    </>
                )}

                {/* =================================================
                    HISTORY PAGE
                ================================================= */}

                {activePage === "history" && (
                    <section className="panel">
                        <div className="panel-heading">
                            <div>
                                <span className="eyebrow">AUDIT TRAIL</span>
                                <h3>Allocation history</h3>
                            </div>

                            <span className="count-badge">
                                {history.length} runs
                            </span>
                        </div>

                        {history.length === 0 ? (
                            <p>No allocation history available.</p>
                        ) : (
                            history.map(entry => (
                                <div className="request-row" key={entry.run.id}>
                                    <div className="shelter-avatar">
                                        {entry.run.id}
                                    </div>

                                    <div className="request-info">
                                        <strong>
                                            Allocation run #{entry.run.id}
                                        </strong>

                                        <span>
                                            {entry.run.total_shelters} shelters evaluated ·
                                            {" "}{entry.run.created_at}
                                        </span>
                                    </div>

                                    <div className="request-quantity">
                                        <strong>
                                            {entry.run.total_allocated}
                                        </strong>
                                        <span>allocated</span>
                                    </div>
                                </div>
                            ))
                        )}
                    </section>
                )}

                <footer>
                    BLANKETRUN · WINTER NEED PRIORITY ENGINE ·
                    {" "}INTELLIGENT WINTER RELIEF NETWORK
                </footer>
            </main>
        </div>
    );
}

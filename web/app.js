
(() => {
    "use strict";

    const $ = (id) => document.getElementById(id);

    let venues = [];
    let staffToken = localStorage.getItem("qs_staff_token") || "";
    let customer = null;
    let dashboardTimer = null;

    // API REQUEST FUNCTION

    async function api(path, options = {}) {
        const headers = {
            "Content-Type": "application/json",
            ...(options.headers || {})
        };

        if (options.customerKey) {
            headers.Authorization = "Bearer " + options.customerKey;
        }

        if (options.staff) {
            headers.Authorization = "Bearer " + staffToken;
        }

        const response = await fetch(path, {
            ...options,
            headers
        });

        const data = await response.json().catch(() => ({
            detail: "Unexpected server response"
        }));

        if (!response.ok) {
            throw new Error(data.detail || "Request failed");
        }

        return data;
    }

    // ESCAPE HTML

    function esc(value) {
        return String(value ?? "").replace(
            /[&<>"']/g,
            character => ({
                "&": "&amp;",
                "<": "&lt;",
                ">": "&gt;",
                '"': "&quot;",
                "'": "&#39;"
            })[character]
        );
    }

    // TOAST MESSAGE

    function toast(message) {
        $("toast").textContent = message;

        setTimeout(() => {
            $("toast").textContent = "";
        }, 4000);
    }

    // PAGE NAVIGATION

    const pageNames = {
        home: "Overview",
        join: "Join a Queue",
        mytoken: "My Token",
        staff: "Staff Desk"
    };

    function show(id) {
        document.querySelectorAll(".view").forEach(element => {
            element.classList.add("hidden");
        });

        $(id).classList.remove("hidden");

        document.querySelectorAll("[data-view]").forEach(button => {
            button.classList.toggle(
                "active",
                button.dataset.view === id
            );
        });

        $("pageTitle").textContent = pageNames[id] || "QueueSense";

        if (id === "staff" && staffToken) {
            refreshStaff();
        }
    }

    document.querySelectorAll("[data-view]").forEach(button => {
        button.addEventListener("click", () => {
            show(button.dataset.view);
        });
    });

    // LOAD DASHBOARD QUEUE STATISTICS

    async function updateDashboard() {
        let totalWaiting = 0;
        let totalServing = 0;

        for (const venue of venues) {
            try {
                const queue = await api(
                    "/queue/" + encodeURIComponent(venue.id)
                );

                totalWaiting += Number(queue.waiting || 0);
                totalServing += Number(queue.serving || 0);

                const queueElement = $("pub-" + venue.id);

                if (queueElement) {
                    queueElement.textContent =
                        `${queue.waiting} waiting · ${queue.serving} being served`;
                }

            } catch (error) {
                console.error(
                    "Dashboard update failed for " + venue.id,
                    error
                );
            }
        }

        $("venueCount").textContent = venues.length;
        $("waitingCount").textContent = totalWaiting;
        $("servingCount").textContent = totalServing;
    }

    // START AUTOMATIC DASHBOARD UPDATES

    function startDashboardUpdates() {
        if (dashboardTimer) {
            clearInterval(dashboardTimer);
        }

        dashboardTimer = setInterval(() => {
            if (!$("home").classList.contains("hidden")) {
                updateDashboard();
            }
        }, 5000);
    }

    // LOAD VENUES

    async function loadVenues() {
        venues = await api("/venues");

        $("venues").innerHTML = venues.map(venue => `
            <article class="venue-card">

                <h3>${esc(venue.name)}</h3>

                <p>
                    ${esc(venue.kind)}
                    · ${venue.counters} counters
                    · ${esc(venue.status)}
                </p>

                <div class="queue-info" id="pub-${esc(venue.id)}">
                    Loading queue information...
                </div>

                <button class="primary-button"
                    data-join="${esc(venue.id)}">
                    Join This Queue →
                </button>

            </article>
        `).join("");

        $("venueSelect").innerHTML = venues.map(venue => `
            <option value="${esc(venue.id)}">
                ${esc(venue.name)}
            </option>
        `).join("");

        $("staffVenue").innerHTML = $("venueSelect").innerHTML;

        document.querySelectorAll("[data-join]").forEach(button => {
            button.onclick = () => {
                $("venueSelect").value = button.dataset.join;
                show("join");
            };
        });

        await updateDashboard();
        startDashboardUpdates();
    }

    // JOIN QUEUE

    $("joinForm").addEventListener("submit", async event => {
        event.preventDefault();

        try {
            const result = await api("/join", {
                method: "POST",
                body: JSON.stringify({
                    venue_id: $("venueSelect").value,
                    name: $("name").value,
                    phone: $("phone").value,
                    travel_min: Number($("travel").value),
                    priority: $("priority").checked
                })
            });

            customer = {
                id: result.token_id,
                key: result.access_key
            };

            localStorage.setItem("qs_token_id", customer.id);
            localStorage.setItem("qs_token_key", customer.key);

            $("joinResult").innerHTML = `
                <article>
                    <h3>Your Token: ${esc(result.number)}</h3>

                    <p>Token ID: <code>${esc(result.token_id)}</code></p>
                    <p>Access Key: <code>${esc(result.access_key)}</code></p>

                    <p>
                        Save both details securely.
                        The access key is displayed only once.
                    </p>

                    <button id="viewNewToken" class="primary-button">
                        View Token Status →
                    </button>
                </article>
            `;

            $("viewNewToken").onclick = () => {
                show("mytoken");

                $("lookupId").value = result.token_id;
                $("lookupKey").value = result.access_key;

                loadCustomer(result.token_id, result.access_key);
            };

            await updateDashboard();

            toast("You joined the queue successfully.");

        } catch (error) {
            toast(error.message);
        }
    });

    // CUSTOMER TOKEN STATUS

    async function loadCustomer(id, key) {
        try {
            const status = await api(
                "/status/" + encodeURIComponent(id),
                { customerKey: key }
            );

            $("tokenResult").innerHTML = `
                <article>
                    <h3>
                        ${esc(status.venue_name)}
                        — Token ${esc(status.number)}
                    </h3>

                    <p>Status: <b>${esc(status.status)}</b></p>
                    <p>People Ahead: ${esc(status.people_ahead)}</p>
                    <p>Estimated Wait: ${esc(status.estimated_wait_min)} minutes</p>
                    <p>Now Serving: ${esc(status.now_serving ?? "—")}</p>
                    <p>${esc(status.notice || "")}</p>

                    <button id="confirmToken" class="primary-button">
                        Confirm Presence
                    </button>

                    <button id="cancelToken" class="secondary-button">
                        Cancel Token
                    </button>
                </article>
            `;

            $("confirmToken").onclick = async () => {
                try {
                    await api("/confirm/" + encodeURIComponent(id), {
                        method: "POST",
                        customerKey: key
                    });

                    toast("Presence confirmed.");
                    await loadCustomer(id, key);
                    await updateDashboard();

                } catch (error) {
                    toast(error.message);
                }
            };

            $("cancelToken").onclick = async () => {
                try {
                    await api("/cancel/" + encodeURIComponent(id), {
                        method: "POST",
                        customerKey: key
                    });

                    toast("Token cancelled.");
                    await loadCustomer(id, key);
                    await updateDashboard();

                } catch (error) {
                    toast(error.message);
                }
            };

        } catch (error) {
            $("tokenResult").textContent = error.message;
        }
    }

    // LOOK UP CUSTOMER TOKEN

    $("lookupForm").addEventListener("submit", event => {
        event.preventDefault();

        const id = $("lookupId").value.trim();
        const key = $("lookupKey").value.trim();

        loadCustomer(id, key);
    });

    // STAFF LOGIN

    $("staffLoginBtn").onclick = async () => {
        try {
            const result = await api("/auth/staff/login", {
                method: "POST",
                body: JSON.stringify({
                    password: $("staffPassword").value
                })
            });

            staffToken = result.access_token;

            localStorage.setItem("qs_staff_token", staffToken);

            $("staffLogin").classList.add("hidden");
            $("staffPanel").classList.remove("hidden");

            await refreshStaff();

            toast("Staff login successful.");

        } catch (error) {
            toast(error.message);
        }
    };

    // LOAD STAFF QUEUE

    async function refreshStaff() {
        if (!staffToken) return;

        try {
            const result = await api(
                "/staff/queue/" + $("staffVenue").value,
                { staff: true }
            );

            $("staffQueue").innerHTML =
                result.tokens.map(token => `
                    <article>
                        <b>
                            #${esc(token.number)}
                            ${esc(token.name)}
                        </b>

                        <p>Status: ${esc(token.status)}</p>
                        <p>Phone: ${esc(token.phone)}</p>

                        ${
                            token.status === "serving"
                            ? `
                                <button class="primary-button"
                                    data-finish="${esc(token.id)}">
                                    Finish Service
                                </button>
                            `
                            : ""
                        }
                    </article>
                `).join("") || "<p>No active customers.</p>";

            document.querySelectorAll("[data-finish]").forEach(button => {
                button.onclick = async () => {
                    try {
                        await api(
                            "/finish/" + encodeURIComponent(button.dataset.finish),
                            {
                                method: "POST",
                                staff: true
                            }
                        );

                        await refreshStaff();
                        await updateDashboard();

                        toast("Service finished.");

                    } catch (error) {
                        toast(error.message);
                    }
                };
            });

        } catch (error) {
            toast(error.message);
        }
    }

    // STAFF BUTTONS

    $("refreshStaff").onclick = refreshStaff;

    $("staffVenue").onchange = refreshStaff;

    $("callNext").onclick = async () => {
        try {
            const result = await api(
                "/call-next/" + $("staffVenue").value,
                {
                    method: "POST",
                    staff: true
                }
            );

            toast(result.message);

            await refreshStaff();
            await updateDashboard();

        } catch (error) {
            toast(error.message);
        }
    };

    // START APPLICATION

    (async function start() {
        show("home");

        try {
            await loadVenues();

            const savedId = localStorage.getItem("qs_token_id");
            const savedKey = localStorage.getItem("qs_token_key");

            if (savedId && savedKey) {
                $("lookupId").value = savedId;
                $("lookupKey").value = savedKey;
            }

        } catch (error) {
            toast(error.message);
        }

        if (staffToken) {
            $("staffLogin").classList.add("hidden");
            $("staffPanel").classList.remove("hidden");
        }
    })();

})();

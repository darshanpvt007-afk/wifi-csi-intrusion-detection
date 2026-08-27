async function loadStatus() {

    try {

        const response = await fetch("/api/status");
        const data = await response.json();

        document.getElementById("baselineStatus").textContent =
            data.baseline_set ? "SET" : "NOT SET";

        document.getElementById("totalAlerts").textContent =
            data.total_alerts;

        if (data.latest_alert) {

            const alert = data.latest_alert;

            document.getElementById("severity").textContent =
                alert.severity.toUpperCase();

            document.getElementById("distance").textContent =
                Number(alert.distance).toFixed(2);

            document.getElementById("detectionTitle").textContent =
                alert.severity === "alert"
                    ? "INTRUSION DETECTED"
                    : "CSI DEVIATION DETECTED";

            document.getElementById("detectionMessage").textContent =
                alert.message;

            const box = document.getElementById("detectionBox");

            box.className = "detection-box " + alert.severity;

            document.querySelector(".detection-icon").textContent =
                alert.severity === "alert" ? "!" : "!";
        }

    } catch (error) {

        console.error("Status error:", error);

    }
}


async function loadAlerts() {

    try {

        const response = await fetch("/api/alerts");
        const data = await response.json();

        const table = document.getElementById("alertTable");

        if (data.alerts.length === 0) {

            table.innerHTML = `
                <tr>
                    <td colspan="5">
                        No alerts recorded.
                    </td>
                </tr>
            `;

            return;
        }

        table.innerHTML = "";

        data.alerts.forEach(alert => {

            const row = document.createElement("tr");

            row.innerHTML = `
                <td>${alert.id}</td>
                <td>${alert.created_at}</td>
                <td class="severity-${alert.severity}">
                    ${alert.severity.toUpperCase()}
                </td>
                <td>${Number(alert.distance).toFixed(2)}</td>
                <td>${alert.message}</td>
            `;

            table.appendChild(row);

        });

    } catch (error) {

        console.error("Alert error:", error);

    }
}


async function uploadCSV() {

    const fileInput = document.getElementById("csvFile");
    const result = document.getElementById("uploadResult");

    if (!fileInput.files.length) {

        result.textContent = "Please select a CSV file.";
        return;

    }

    const formData = new FormData();

    formData.append(
        "file",
        fileInput.files[0]
    );

    result.textContent = "Analyzing...";

    try {

        const response = await fetch(
            "/api/upload-csv",
            {
                method: "POST",
                body: formData
            }
        );

        const data = await response.json();

        if (!response.ok) {

            result.textContent =
                data.error || "Upload failed.";

            return;
        }

        result.textContent =
            `Result: ${data.severity || "Analyzed successfully"}`;

        await loadStatus();
        await loadAlerts();

    } catch (error) {

        result.textContent =
            "Could not connect to the server.";

    }
}


function showRecalibrateMessage() {

    document.getElementById("recalibrateResult").textContent =
        "Recalibration requires a feature vector. Use the API endpoint for now.";

}


loadStatus();
loadAlerts();

setInterval(loadStatus, 5000);
setInterval(loadAlerts, 5000);
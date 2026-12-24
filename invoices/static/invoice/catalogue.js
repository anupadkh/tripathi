const catalogueDialog = document.getElementById("catalogue");
const searchInput = document.getElementById("catalogue-query");
const results = document.getElementById("catalogue-results");
const savedAllocations = JSON.parse(document.getElementById("saved-allocations").textContent);
const savedMetadata = JSON.parse(document.getElementById("saved-metadata").textContent);
const layout = document.body.dataset.layout;
const fields = {
    foam: {grade: "Grade"},
    mattress: {},
    sofa: {configuration: "Configuration", fabric: "Fabric", finish: "Finish"},
    pe_foam: {grade: "Grade", thickness_mm: "Thickness (mm)", width_mm: "Width (mm)", roll_length_m: "Roll length (m)"},
};
const sectionSelect = document.getElementById("catalogue-section");
const defaultSection = sectionSelect.value;
const clearSelection = document.getElementById("clear-catalogue");
let selectedRow;
let searchSequence = 0;

function attachStockControls(row) {
    row.appendChild(document.getElementById("stock-controls").content.cloneNode(true));
    const saved = savedAllocations[row.dataset.id] || [];
    row.dataset.section = saved.length === 1 ? saved[0].section : defaultSection;
    row.querySelector(".stock-message").textContent = row.dataset.code || "";
    const details = savedMetadata[row.dataset.id]?.details || {};
    for (const [key, label] of Object.entries(fields[layout])) {
        const input = document.createElement("input");
        input.placeholder = label;
        input.setAttribute("aria-label", label);
        input.dataset.detail = key;
        input.value = details[key] ?? "";
        if (key.endsWith("_mm") || key.endsWith("_m")) {
            input.type = "number";
            input.min = "0.0001";
            input.step = "any";
        }
        row.querySelector(".product-details").appendChild(input);
    }
    row.querySelector(".search-item").onclick = () => {
        selectedRow = row;
        sectionSelect.value = row.dataset.section;
        clearSelection.hidden = !row.dataset.code;
        searchInput.value = "";
        catalogueDialog.showModal();
        searchInput.focus();
        searchCatalogue();
    };
}

clearSelection.onclick = () => {
    selectedRow.dataset.code = "";
    delete selectedRow.dataset.rateDate;
    selectedRow.dataset.section = defaultSection;
    selectedRow.querySelector(".stock-message").textContent = "";
    catalogueDialog.close();
    updateInvoice();
};

async function lookup(params) {
    const url = new URL(document.body.dataset.catalogue, window.location.href);
    url.search = new URLSearchParams({date: document.getElementById("engdate").value, ...params});
    const response = await fetch(url);
    if (!response.ok) throw new Error("Check the bill date and try again.");
    return (await response.json()).items;
}

function applyItem(row, item) {
    const cells = row.querySelectorAll("td > span:last-child");
    const details = item.meta_json;
    const measurement = details.measurement;
    row.dataset.code = item.code;
    row.dataset.section = sectionSelect.value;
    row.dataset.rateDate = document.getElementById("engdate").value;
    cells[7].textContent = details.name;
    const dimensions = layout === "mattress"
        ? [measurement.length_in, measurement.width_in, measurement.height_in]
        : layout === "sofa" ? [measurement.width_mm, measurement.depth_mm, measurement.height_mm]
        : [measurement.length, measurement.breadth, measurement.height];
    dimensions.forEach((value, index) => {
        if (value != null) cells[index + 2].textContent = value;
    });
    if (measurement.density) cells[1].textContent = measurement.density;
    for (const input of row.querySelectorAll("[data-detail]")) {
        input.value = measurement[input.dataset.detail] ?? "";
    }
    if (item.price != null) cells[6].textContent = Number(item.price.toFixed(4));
    row.querySelector(".stock-message").textContent = item.price == null
        ? item.code + " · No rate on this date."
        : [item.code, item.effective].join(" · ");
    updateInvoice();
}

async function searchCatalogue() {
    const sequence = ++searchSequence;
    results.replaceChildren();
    try {
        const items = await lookup({q: searchInput.value});
        if (sequence !== searchSequence) return;
        if (!items.length) results.textContent = "No matching items.";
        for (const item of items) {
            const button = document.createElement("button");
            button.type = "button";
            button.textContent = ["Fetch",
                ...new Set([item.code, item.meta_json.name, item.meta_json.description]),
                item.price == null ? "No rate" : "रु " + item.price, item.effective, item.rate_note
            ].filter(Boolean).join(" · ");
            button.onclick = () => {
                applyItem(selectedRow, item);
                catalogueDialog.close();
            };
            results.appendChild(button);
        }
    } catch (error) {
        results.textContent = error.message;
    }
}

function stockDetails(row) {
    const code = row.dataset.code || "";
    const saved = savedAllocations[row.dataset.id] || [];
    const quantity = parseFloatHTML(row.cells[9].lastElementChild);
    const allocations = !code ? [] : saved.length > 1 && !row.dataset.rateDate
        ? saved : [{section: row.dataset.section, quantity}];
    const details = {};
    for (const input of row.querySelectorAll("[data-detail]")) {
        if (input.value.trim()) details[input.dataset.detail] = input.type === "number" ? Number(input.value) : input.value.trim();
    }
    return {
        warehouse_code: code,
        rate_refetched: Boolean(row.dataset.rateDate),
        meta_description: Object.keys(details).length ? {version: 1, family: layout, details} : {},
        allocations,
    };
}

function validateStockRows() {
    for (const row of document.querySelectorAll(".inventory tbody tr")) {
        if (row.dataset.rateDate && row.dataset.rateDate !== document.getElementById("engdate").value) {
            row.querySelector(".stock-message").textContent = "Date changed. Search again for the rate.";
            row.querySelector(".search-item").focus();
            return false;
        }
    }
    return true;
}

searchInput.oninput = searchCatalogue;
document.getElementById("close-catalogue").onclick = () => catalogueDialog.close();
document.querySelectorAll(".inventory tbody tr").forEach(attachStockControls);
if (!document.querySelector(".inventory tbody tr")) {
    const row = generateTableRow();
    document.querySelector(".inventory tbody").appendChild(row);
    attachStockControls(row);
}

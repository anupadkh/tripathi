document.addEventListener("DOMContentLoaded", () => {
    const preview = document.querySelector("[data-display-as]");
    if (!preview) return;
    const form = preview.form;
    const template = preview.dataset.displayAs;
    function render() {
        preview.value = template.replace(/\$([^$]+)\$/g, (_, key) => {
            const field = form.elements.namedItem(key);
            if (field) return field.value.trim();
            return form.querySelector(".field-" + key + " .readonly")?.textContent.trim() || "";
        }).trim();
    }
    form.addEventListener("input", render);
    render();
});

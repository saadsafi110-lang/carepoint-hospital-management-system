document.addEventListener("click", function (event) {
  const addButton = event.target.closest("[data-add-row]");
  if (addButton) {
    const type = addButton.dataset.addRow;
    const target = document.querySelector('[data-rows="' + type + '"]');
    if (!target) return;

    const row = document.createElement("div");
    row.className = "row g-2 mb-2";
    if (type === "prescription") {
      row.innerHTML =
        '<div class="col-md-4"><input class="form-control" name="medication[]" placeholder="Medication"></div>' +
        '<div class="col-md-3"><input class="form-control" name="dosage[]" placeholder="Dosage"></div>' +
        '<div class="col-md-5"><input class="form-control" name="instructions[]" placeholder="Instructions"></div>';
    } else if (type === "lab") {
      row.innerHTML = '<div class="col-md-8"><input class="form-control" name="lab_test[]" placeholder="Test name"></div>';
    } else if (type === "invoice") {
      row.innerHTML =
        '<div class="col-md-6"><input class="form-control" name="description[]" placeholder="Consultation / lab / other" required></div>' +
        '<div class="col-4 col-md-2"><input class="form-control" type="number" min="1" name="quantity[]" value="1" required></div>' +
        '<div class="col-8 col-md-4"><input class="form-control" type="number" min="0" step="0.01" name="unit_price[]" placeholder="Unit price" required></div>';
    } else {
      return;
    }
    target.appendChild(row);
  }

  const confirmButton = event.target.closest("[data-confirm]");
  if (confirmButton && !window.confirm(confirmButton.dataset.confirm)) {
    event.preventDefault();
  }
});

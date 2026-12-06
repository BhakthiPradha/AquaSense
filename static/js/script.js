
// Automatically set today's date
document.addEventListener("DOMContentLoaded", function () {

    const dateInput = document.getElementById("reading_date");

    if (dateInput) {
        dateInput.value = new Date().toISOString().split("T")[0];
    }

});

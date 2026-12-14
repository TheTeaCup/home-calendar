const preview = document.querySelector("#preview");
if (preview) {
  async function update() {
    if (document.hidden) return;
    try {
      const response = await fetch("/status.json");
      if (response.status === 403) return location.reload();
      if (!response.ok) throw new Error();
      const state = await response.json();
      document.querySelectorAll("[data-value]").forEach((item) => {
        item.textContent = state[item.dataset.value];
      });
    } catch {
      document.querySelector('[data-value="panel"]').textContent = "Disconnected";
    }
  }
  setInterval(update, 15000);
  setInterval(() => {
    if (!document.hidden) preview.src = "/board.png?t=" + Date.now();
  }, 60000);
  document.addEventListener("visibilitychange", update);
}

const eventForm = document.querySelector("#event-form");
if (eventForm) {
  const { start, finish, all_day: allDay } = eventForm.elements;
  const endLabel = document.querySelector("#finish-label");
  let clock = start.value.slice(11);
  function checkTimes() {
    finish.setCustomValidity(
      !allDay.checked && finish.value && finish.value <= start.value
        ? "Choose an end time after the start."
        : "",
    );
  }
  function suggestEnd() {
    if (!start.value || allDay.checked) return;
    const end = new Date(start.value + "Z");
    end.setUTCHours(end.getUTCHours() + 1);
    finish.value = end.toISOString().slice(0, 16);
    checkTimes();
  }
  function toggleDay() {
    const day = start.value.slice(0, 10);
    if (start.type === "datetime-local" && start.value) clock = start.value.slice(11);
    start.type = allDay.checked ? "date" : "datetime-local";
    if (day) start.value = allDay.checked ? day : day + "T" + clock;
    document.querySelector("#start-label").textContent = allDay.checked ? "Date" : "Starts";
    endLabel.hidden = finish.disabled = allDay.checked;
    suggestEnd();
  }
  start.addEventListener("change", suggestEnd);
  finish.addEventListener("input", checkTimes);
  allDay.addEventListener("change", toggleDay);
  if (allDay.checked) toggleDay();
}
